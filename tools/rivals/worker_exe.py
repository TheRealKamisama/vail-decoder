# SPDX-License-Identifier: GPL-3.0-or-later
"""worker_exe.py NAME RIVALS_DIR: transcribes the WAVs named on stdin with a decoder that is a program of its own
(tools/rivals/adapters.py). A skimmer that prints every signal it finds gives the list of their texts, and versus.py scores
the one nearest the reference, so that it never loses for its choice of signal. A recording on which the program fails gets
an error instead of a text: a crash is not silence."""
import json
import os
import re
import subprocess
import sys
import tempfile
from math import gcd

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

BUILT = "_build"


class Failed(Exception):
    """a program that did not do its work: its name, its exit code and what it said"""


def call(args, data=None, env=None):
    p = subprocess.run(args, input=data, capture_output=True, timeout=600, env={**os.environ, **(env or {})})
    if p.returncode:
        raise Failed(os.path.basename(args[0]), p.returncode, p.stderr.decode("utf-8", "replace").strip()[-500:])
    return p.stdout.decode("utf-8", "replace")


def pcm(wav, rate, kind):
    """the file's samples at another rate, as raw bytes"""
    sr, x = wavfile.read(wav)
    x = x.astype(np.float64) / 32768
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != rate:
        g = gcd(sr, rate)
        x = resample_poly(x, rate // g, sr // g)
    return (x.astype("<f4") if kind == "f32" else np.clip(np.rint(x * 32767), -32768, 32767).astype("<i2")).tobytes()


def sherlock(root, wav):
    out = call([f"{root}/{BUILT}/SherlockMorse/release/cwtool", "decode", wav])
    return re.findall(r"^\s+[\d.]+ Hz: (.*)$", out.split("Spots:")[0], re.M)


def morse_rs(root, wav):
    """as its command is used without options: the text of one signal"""
    return call([f"{root}/{BUILT}/morse-rs/release/morse", "decode", wav])


def morse_rs_all(root, wav):
    """the text of every signal it finds"""
    out = json.loads(call([f"{root}/{BUILT}/morse-rs/release/morse", "decode", "--channels", "all", "--json", wav]))
    return [c["result"]["text"] for c in out if c["result"]["text"].strip()]


def modern_cw(root, wav):
    m = f"{root}/dl/modern-cw"
    out = call([f"{root}/{BUILT}/modern-cw-decoder/release/cw-cli", "decode", "--mode", "multi", "--decoder", "neural", "--model",
                f"{m}/cw-v1-s-v7", "--context", "--lm", f"{m}/lm-v1.json", wav])
    return re.findall(r"^\[\d+\] [\d.]+ Hz: (.*)$", out, re.M)


def modern_cw_classic(root, wav):
    out = call([f"{root}/{BUILT}/modern-cw-decoder/release/cw-cli", "decode", "--mode", "multi", wav])
    return re.findall(r"^\[\d+\] [\d.]+ Hz: (.*)$", out, re.M)


def cw4i(root, wav):
    out = call([f"{root}/{BUILT}/cw4i/release/examples/wav", wav])
    return re.findall(r"^\d+: (.*)$", out, re.M)


def ggmorse(root, wav):
    m = re.search(r"Decoding:\s*(.*?)\s*\[\+\] Done", call([f"{root}/{BUILT}/c/ggmorse-from-file", wav]), re.S)
    if not m:
        raise Failed("ggmorse-from-file", 0, "it did not come to its end")
    return m.group(1)


def multimon(root, wav):
    out = call([f"{root}/{BUILT}/c/multimon-ng", "-q", "-t", "raw", "-a", "MORSE_CW", "-"], pcm(wav, 22050, "s16"))
    return re.sub(r"<[._]*>", "", out)


def morsedec(root, wav):
    return call([f"{root}/{BUILT}/c/morsedec"], pcm(wav, 48000, "s16"))


def x6x00(root, wav):
    return call([f"{root}/{BUILT}/c/cwdecode", "5"], pcm(wav, 4000, "f32"))


def csdr_skimmer(root, wav):
    lib = f"{root}/{BUILT}/c/csdr-inst/lib"
    out = call([f"{root}/{BUILT}/c/csdr-cwskimmer", "-r", "48000", "-n", "1"], pcm(wav, 48000, "f32"),
               {"LD_LIBRARY_PATH": f"{lib}:{lib}/x86_64-linux-gnu"})
    by = {}
    for hz, text in re.findall(r"^(\d+):-?\d+:(.*)$", out, re.M):
        by[hz] = by.get(hz, "") + text
    return [t.replace("_", "") for t in by.values()]        # it prints _ for a code it does not know


def fldigi(root, wav):
    """The receiver of fldigi's CW modem (its own code, without the window). Its user clicks on the signal and sets the speed
    about right; here the pitch is the one whose power swings most, and it is run at four speeds, of which the best counts."""
    sr, x = wavfile.read(wav)
    x = x.astype(np.float64)
    n = sr // 8
    if len(x) < 2 * n:
        x = np.pad(x, (0, 2 * n - len(x)))
    p = np.abs(np.fft.rfft(np.stack([x[i:i + n] * np.hanning(n) for i in range(0, len(x) - n + 1, n // 4)]), 4 * n, axis=1)) ** 2
    f = np.arange(p.shape[1]) * sr / (4 * n)
    band = (f >= 200) & (f <= 3500)
    hz = f[band][np.argmax((np.percentile(p, 90, axis=0) - np.percentile(p, 30, axis=0))[band])]
    raw = pcm(wav, 8000, "f32")
    return [call([f"{root}/{BUILT}/c/fldigi-cw", f"{hz:.1f}", str(wpm)], raw) for wpm in (18, 12, 26, 36)]


def fldigi_18(root, wav):
    return fldigi(root, wav)[0]


def manta(root, wav):
    """A wideband skimmer that takes I/Q: the audio as an analytic signal at 12 kHz, and what is not audio there filled with
    noise as dense as the audio's own, because a receiver's band has no holes. Its best input rate is not known."""
    sr, x = wavfile.read(wav)
    x = resample_poly(x.astype(np.float64) / 32768, 12000 // gcd(sr, 12000), sr // gcd(sr, 12000))
    n = len(x)
    f, s = np.fft.fftfreq(n, 1 / 12000), np.fft.fft(x)
    s[f < 0] = 0
    s[f > 0] *= 2
    band = np.abs(s[(f > 200) & (f < 3500)]) ** 2
    hum = np.sqrt(np.quantile(band, 0.25) / 0.2877 / 2) if len(band) else 0.0    # the lower quartile of an exponential distribution
    rng = np.random.default_rng(1)
    empty = (f < 150) | (f > 3800)
    s[empty] = hum * (rng.standard_normal(empty.sum()) + 1j * rng.standard_normal(empty.sum()))
    z = np.fft.ifft(s)
    with tempfile.NamedTemporaryFile(suffix=".wav") as t:
        wavfile.write(t.name, 12000, np.stack([z.real, z.imag], 1).astype("<f4"))
        try:
            out = call([f"{root}/{BUILT}/manta/release/manta", "decode", t.name, "--center-freq-hz", "7000000", "--json"])
        except Failed as e:
            if e.args[1] == 1 and e.args[2].startswith("error: no signal found"):    # that is how it says so; its own benchmark
                return []                                                            # counts it as no text too
            raise
    by = {}
    for e in json.loads(out)["events"]:
        if e["event"] == "CharDecoded":
            by[e["trackId"]] = by.get(e["trackId"], "") + e["glyph"]
        elif e["event"] == "WordBoundary":
            by[e["trackId"]] = by.get(e["trackId"], "") + " "
    return list(by.values())


def main():
    decode = globals()[sys.argv[1]]
    root = os.path.abspath(sys.argv[2])
    for line in sys.stdin:
        if line.strip():
            item = json.loads(line)
            try:
                answer = {"text": decode(root, item["wav"]) or ""}
            except Exception as e:
                answer = {"error": f"{type(e).__name__}: {e}"}
            print(json.dumps({"id": item["id"], **answer}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
