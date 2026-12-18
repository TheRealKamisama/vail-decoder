#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cut one signal out of an I/Q recording, as 8 kHz audio for vail_decode or as complex baseband for analysis.

    python3 tools/iqextract.py REC.wav --freq 21011072 -o sig.wav             # signal at a 700 Hz pitch, 8 kHz WAV
    python3 tools/iqextract.py REC.wav --freq 21011072 --start 60 --end 120 --bw 300 -o sig.wav
    python3 tools/iqextract.py REC.wav --offset -27328 --rate 2000 --pitch 0 --npy bb.npy   # complex, signal at 0 Hz

--freq is the RF frequency in Hz (the recording's centre must be known), --offset the frequency from the centre. The
audio is what a receiver in upper sideband would give with its dial at freq - pitch: the band from freq - pitch up to
freq - pitch + rate / 2, or only freq +- bw / 2 with --bw (raised-cosine edges, 20 Hz wide). Filtering is done in the
frequency domain over overlapping blocks of about 4 s, so a long recording takes seconds.
"""
import argparse
import math
import os
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iqwav import open_iq  # noqa: E402


def extract(rec, offset_hz, rate_out, pitch, bw=None, start_s=0.0, end_s=None, complex_out=False):
    fs = rec.rate
    if (fs * 1.0 / rate_out) != int(fs / rate_out) and fs % rate_out:
        # any ratio works below: the block length is chosen so both sides are whole numbers of samples
        pass
    g = math.gcd(int(fs), int(rate_out))
    unit_in, unit_out = int(fs) // g, int(rate_out) // g             # L = m * unit_in maps to Lo = m * unit_out
    m = max(1, int(round((1 << 19) / unit_in)))
    L, Lo = m * unit_in, m * unit_out
    ov = L // 8                                                       # discarded at each side of a block
    ovo = ov * Lo // L
    ov = ovo * L // Lo                                                # keep both overlaps whole and in step
    hop, hopo = L - 2 * ov, Lo - 2 * ovo
    s0 = int(round(start_s * fs))
    s1 = rec.frames if end_s is None else min(rec.frames, int(round(end_s * fs)))
    shift = offset_hz - pitch                                         # mixed down by this, the signal sits at +pitch
    f = np.fft.fftfreq(L, 1.0 / fs)
    if bw:
        lo, hi = pitch - bw / 2.0, pitch + bw / 2.0
    else:
        lo, hi = (-rate_out / 2.0 + 10.0, rate_out / 2.0 - 10.0) if complex_out else (10.0, rate_out / 2.0 - 10.0)
    edge = 20.0
    mask = np.clip(np.minimum(f - (lo - edge / 2), (hi + edge / 2) - f) / edge, 0.0, 1.0)
    mask = 0.5 - 0.5 * np.cos(np.pi * mask)
    keep = np.nonzero(mask > 0)[0]
    fo = np.fft.fftfreq(Lo, 1.0 / rate_out)
    dest = np.round(f[keep] * Lo / rate_out).astype(np.int64) % Lo
    if np.any(np.abs(f[keep]) >= rate_out / 2.0):
        raise ValueError('pass band does not fit the output rate')
    out = []
    pos = s0 - ov
    while pos + ov < s1:
        a, b = max(pos, 0), min(pos + L, rec.frames)
        z = np.zeros(L, np.complex64)
        if b > a:
            z[a - pos:b - pos] = rec.read(a, b - a)
        n = np.arange(pos, pos + L, dtype=np.float64)
        z = z * np.exp(-2j * np.pi * shift * n / fs).astype(np.complex64)
        Z = np.fft.fft(z)
        Y = np.zeros(Lo, np.complex128)
        Y[dest] = Z[keep] * mask[keep]
        y = np.fft.ifft(Y) * (Lo / L)
        y = y[ovo:ovo + hopo]
        want = min(hopo, int(round((s1 - (pos + ov)) * rate_out / fs)))
        out.append(y[:want])
        pos += hop
    y = np.concatenate(out) if out else np.zeros(0, np.complex128)
    del fo
    return y if complex_out else y.real


def write_wav(path, y, rate, peak_dbfs=-6.0):
    ref = np.percentile(np.abs(y), 99.99) if len(y) else 1.0
    gain = (10 ** (peak_dbfs / 20.0)) / ref if ref > 0 else 1.0
    s = np.clip(np.round(y * gain * 32767.0), -32768, 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(s.tobytes())
    return gain


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rec')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--freq', type=float, help='RF frequency of the signal, Hz')
    g.add_argument('--offset', type=float, help='frequency of the signal from the centre, Hz')
    ap.add_argument('--start', type=float, default=0.0, help='seconds')
    ap.add_argument('--end', type=float, default=None, help='seconds')
    ap.add_argument('--pitch', type=float, default=700.0, help='where the signal lands, Hz (default 700)')
    ap.add_argument('--bw', type=float, default=None, help='pass only freq +- bw/2 (default: the whole audio band)')
    ap.add_argument('--rate', type=int, default=8000, help='output sample rate (default 8000)')
    ap.add_argument('-o', '--out', help='16-bit mono WAV, peak at -6 dBFS')
    ap.add_argument('--npy', help='complex64 baseband instead (signal at +pitch)')
    a = ap.parse_args()
    rec = open_iq(a.rec)
    if a.freq is not None:
        if not rec.center:
            ap.error('the recording has no known centre frequency: use --offset')
        off = a.freq - rec.center
    else:
        off = a.offset
    if abs(off) >= rec.rate / 2:
        ap.error('%.0f Hz from the centre is outside the recording (+-%.0f Hz)' % (off, rec.rate / 2))
    if not a.out and not a.npy:
        ap.error('give -o or --npy')
    y = extract(rec, off, a.rate, a.pitch, a.bw, a.start, a.end, complex_out=bool(a.npy))
    if a.npy:
        np.save(a.npy, y.astype(np.complex64))
        print('%s: %d samples at %d Hz, complex' % (a.npy, len(y), a.rate))
    if a.out:
        gain = write_wav(a.out, y.real if np.iscomplexobj(y) else y, a.rate)
        print('%s: %.1f s at %d Hz, gain %.1f dB' % (a.out, len(y) / a.rate, a.rate, 20 * math.log10(gain)))


if __name__ == '__main__':
    main()
