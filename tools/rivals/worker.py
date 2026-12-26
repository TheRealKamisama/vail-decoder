# SPDX-License-Identifier: GPL-3.0-or-later
"""worker.py NAME RIVALS_DIR: transcribes the WAVs named on stdin with a Python decoder (tools/rivals/adapters.py). A recording
on which the decoder fails gets an error instead of a text."""
import contextlib
import io
import json
import os
import sys
from pathlib import Path


def deepcw(root):
    """examples/python/decode_morse.py of deepcw-engine, whose main() does the same for one file"""
    sys.path.insert(0, f"{root}/deepcw-engine/examples/python")
    import decode_morse as m
    import numpy as np
    import onnxruntime as ort
    base = Path(root) / "deepcw-engine"
    meta = m.load_metadata(base / "model.onnx.json")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(base / "model.onnx"), opts, providers=["CPUExecutionProvider"])
    rate = int(meta["sample_rate"])

    def decode(wav):
        d = m.Decoder.__new__(m.Decoder)
        d.metadata, d.session, d.stitcher, d.transcript = meta, session, m.PosteriorStitcher(meta), ""
        source, audio = m.read_wav_mono(Path(wav))
        audio = m.resample_linear(audio, source, rate)
        short = int(meta["fft_length"]) - len(audio)
        if short > 0:                                          # less than one of its windows, where it gives up: silence follows
            audio = np.pad(audio, (0, short))
        end = int(m.MIN_PENDING_SECONDS * rate)
        while end < len(audio):
            d.step(audio, end)
            end += int(m.STEP_SECONDS * rate)
        d.finalize(audio)
        return d.transcript
    return decode


def cwformer(root):
    base = f"{root}/dl/cwformer-v5/x"
    sys.path.insert(0, base)
    from neural_decoder import greedy_receiver as g
    g.THREADS = 1
    model = g.acoustic_model(Path(base) / "cwformer-field-greedy.pt")

    def decode(wav):
        sink = io.StringIO()
        g.receive_file(model, wav, sink)
        return sink.getvalue()
    return decode


def morseformer(root):
    """scripts/decode_audio.py with the "prose" preset, the one for files. It has to be told the pitch: tone() below, which is
    ours, gives it the bin between 400 and 1000 Hz whose power swings most. Some of picw's test files are keyed outside that
    (docs/versus.md, Where a program had to be adapted)"""
    sys.path.insert(0, f"{root}/morseformer")
    import torch
    torch.set_num_threads(1)
    from scripts import decode_audio as s
    ck = f"{root}/dl/morseformer/rnnt_phase11b.pt"
    real = torch.load
    saved = real(ck, map_location="cpu", weights_only=False)
    torch.load = lambda *a, **k: saved
    lm = s._load_ngram_lm(Path(f"{root}/dl/morseformer/lm_amateur_3gram.pkl"))
    s._load_ngram_lm = lambda path: lm
    import numpy as np

    def tone(wav):
        x = s._load_audio(Path(wav), 8000)
        n = 1024
        if len(x) < n:
            x = np.pad(x, (0, n - len(x)))
        w = np.hanning(n)
        p = np.abs(np.fft.rfft(np.stack([x[i:i + n] * w for i in range(0, len(x) - n + 1, n // 4)]), axis=1)) ** 2
        f = np.arange(p.shape[1]) * 8000 / n
        band = (f >= 400) & (f <= 1000)
        contrast = np.percentile(p, 90, axis=0) - np.percentile(p, 30, axis=0)
        return float(f[band][np.argmax(contrast[band])])

    def decode(wav):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            s.main([wav, "--ckpt", ck, "--confidence-threshold", "0.6", "--digit-threshold", "0.90", "--post-segment",
                    "--freq", f"{tone(wav):.1f}", "--device", "cpu"])
        for line in out.getvalue().splitlines():
            if line.startswith("RNN-T: "):
                import ast
                return ast.literal_eval(line[7:])
        raise RuntimeError("it printed no text line")
    return decode


def deepfist(root):
    sys.path.insert(0, f"{root}/DeepFist")
    import torch
    torch.set_num_threads(1)
    from deepfist.inference import load_model, read_wav, transcribe
    model = load_model(f"{root}/dl/deepfist/model.pt", "cpu")
    # its default drops commas and full stops and prints BT as a new line; keep them, since they are scored
    return lambda wav: transcribe(model, *read_wav(wav), strip_punct=False, bt="eq")


def morsedesk(root):
    sys.path.insert(0, f"{root}/morsedesk")
    from morsedesk.api import Decoder
    d = Decoder(profile="en", engine="onnx")
    return lambda wav: d.decode_file(wav).text


def picw(root):
    sys.path.insert(0, f"{root}/pi-cw")
    import decode as m
    return lambda wav: m.decode(m.audio(wav))["text"]


def cw_decoder(root):
    """the "auto" way of its file mode, the default: both of its decoders, and the more plausible text"""
    sys.path.insert(0, f"{root}/cw-decoder")
    from cwdec import pipeline
    return lambda wav: pipeline.decode_file(wav, backend="auto").get("text")


def main():
    decode = globals()[sys.argv[1]](os.path.abspath(sys.argv[2]))
    for line in sys.stdin:
        if line.strip():
            item = json.loads(line)
            try:
                answer = {"text": decode(item["wav"]) or ""}
            except Exception as e:
                answer = {"error": f"{type(e).__name__}: {e}"}
            print(json.dumps({"id": item["id"], **answer}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
