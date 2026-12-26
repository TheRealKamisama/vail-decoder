# SPDX-License-Identifier: GPL-3.0-or-later
"""The part of home.py that runs in a container: home_make.py NAME RIVALS OUT. The generators are as their authors have them. Two of
the test halves are not all that the authors make with them: picw's is the first 42 of its 150 ordinary recordings and the first
18 of its 100 fast ones; morseformer's has the author's first seed for all seven strengths, where the author has one for each, so
that the same 40 texts and hands come back at every strength."""
import json
import os
import subprocess
import sys
import wave

name, rivals, out = sys.argv[1:4]


def save(part, rows):
    """rows: (condition, text, samples from -1 to 1 or a WAV file, rate[, what else is known of it])"""
    d = os.path.join(out, f"{name}-{part}")
    os.makedirs(d, exist_ok=True)
    with open(f"{d}.jsonl", "w") as f:
        for i, (cond, text, x, rate, *more) in enumerate(rows):
            path = os.path.join(d, f"{i:04d}.wav")
            if isinstance(x, str):
                with open(x, "rb") as src, open(path, "wb") as dst:
                    dst.write(src.read())
            else:
                import numpy as np
                x = np.asarray(x, dtype=np.float64)
                m = np.max(np.abs(x))
                if m > 0.98:                              # a WAV holds no more
                    x = x * 0.98 / m
                with wave.open(path, "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
                    w.writeframes((x * 32767).round().astype("<i2").tobytes())
            f.write(json.dumps({"id": f"{cond}_{i}", "wav": os.path.relpath(path, out), "text": text, "cond": cond, **(more[0] if more else {})}) + "\n")


def picw():
    sys.path.insert(0, rivals + "/pi-cw")
    from stress import RATE, cases, fast_cases
    for part, n, s1, s2 in (("dev", 1, 5, 6), ("test", 3, 731442, 731443)):
        rows = [(c, t, x, RATE) for c, t, x in cases(n=14 * n, seed=s1)]
        rows += [(c, t, x, RATE) for c, t, x in fast_cases(n=6 * n, seed=s2)]
        save(part, rows)


def cwformer(exact=False):
    """exact: with the phase of its tones summed in double precision. In single precision, as its generator has it, the steps
    from sample to sample come out rounded, ever more coarsely as the sum grows, so that after about half a minute a station's
    pitch jumps to a multiple of 20 Hz, then of 40 and of 80 Hz, in the middle of a letter. No transmitter does that. The two
    sets are the same otherwise."""
    import numpy as np
    sys.path.insert(0, rivals + "/CWformer")
    os.chdir(rivals + "/CWformer")                        # it looks for its noise and words here
    from config import create_default_config
    import morse_generator
    if exact:
        with open(morse_generator.__file__) as f:
            code = f.read()
        for old, new in (("np.cumsum(np.float32(2 * math.pi / sample_rate) * freq)", "np.cumsum(2 * math.pi / sample_rate * freq.astype(np.float64))"),
                         ("np.cumsum(np.float32(2 * math.pi * interferer_freq / sample_rate) * np.ones(n, dtype=np.float32))",
                          "np.cumsum(2 * math.pi * interferer_freq / sample_rate * np.ones(n))")):
            assert code.count(old) == 1, old
            code = code.replace(old, new)
        exec(compile(code, morse_generator.__file__, "exec"), morse_generator.__dict__)
    generate_sample = morse_generator.generate_sample
    for part, n, seed in (("dev", 80, 1), ("test", 200, 12345)):
        cfg = create_default_config("full")
        cfg.morse.min_chars, cfg.morse.max_chars = 40, 150   # as in its own sweep
        rng, rows = np.random.default_rng(seed), []
        for _ in range(n):
            audio, text, meta = generate_sample(cfg.morse, rng=rng)
            snr = meta.get("snr_db", 99.0)
            rows.append(("snr<0" if snr < 0 else "snr<10" if snr < 10 else "snr<20" if snr < 20 else "snr20+", text, audio, cfg.morse.sample_rate,
                         {"meta": json.loads(json.dumps(meta, default=lambda v: v.item() if hasattr(v, "item") else str(v)))}))
        save(part, rows)


def morseformer():
    sys.path.insert(0, rivals + "/morseformer")
    from eval.datasets import generate_noisy
    for part, n, seed in (("dev", 12, 1), ("test", 40, 42)):
        rows = []
        for snr in (20.0, 10.0, 5.0, 0.0, -5.0, -10.0, -15.0):
            rows += [(f"{snr:+.0f}dB", s.text, s.audio, s.sample_rate) for s in generate_noisy(n, snr, seed=seed)]
        save(part, rows)


def morse_rs():
    build = rivals + "/_build/morse-rs/release/morse-synth"
    for part, sets in (("dev", (("m1", 77), ("m4", 77))), ("test", (("m1", None), ("m4", None)))):
        rows = []
        for m, seed in sets:
            matrix = json.load(open(f"{rivals}/morse-rs/datasets/{m}-matrix.json"))
            if seed is not None:
                matrix["seed"] = seed
            matrix["corpus"] = f"{rivals}/morse-rs/datasets/" + matrix["corpus"]
            matrix.pop("video_fps", None)                 # sound only
            os.makedirs("/tmp/m", exist_ok=True)
            with open("/tmp/m/matrix.json", "w") as f:
                json.dump(matrix, f)
            subprocess.run([build, "--matrix", "/tmp/m/matrix.json", "--out", f"/tmp/m/{part}-{m}"], check=True)
            for root, _, files in sorted(os.walk(f"/tmp/m/{part}-{m}")):
                for f in sorted(files):
                    if f.endswith(".wav"):
                        truth = json.load(open(os.path.join(root, f[:-4] + ".truth.json")))
                        rows.append((f"{m}-" + f.split("-")[1], truth["text"], os.path.join(root, f), 0))
        save(part, rows)


{"picw": picw, "cwformer": cwformer, "cwformer_exact": lambda: cwformer(True), "morseformer": morseformer, "morse_rs": morse_rs}[name]()
