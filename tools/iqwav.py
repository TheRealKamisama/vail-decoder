# SPDX-License-Identifier: GPL-3.0-or-later
"""Read I/Q recordings: 2-channel WAV or RF64 (I left, Q right), 8/16/24/32-bit integer or 32-bit float.

    from iqwav import open_iq
    rec = open_iq(path)
    rec.rate, rec.center, rec.frames      # samples per second, centre frequency in Hz (0 if unknown), length
    z = rec.read(start, count)            # complex64, full scale 1.0

The centre frequency comes from SDR Console's `auxi` chunk (RadioCenterFreq), an HDSDR/SDR# style `auxi` chunk
(SYSTEMTIME start, stop, then the centre frequency as a 32-bit integer at offset 32), or failing that from the file name:
"... 14.040MHz.wav", "..._14040000Hz...", "..._14040kHz...". The file is memory-mapped, so a long recording costs
nothing until it is read.
"""
import os
import re
import struct

import numpy as np


class IQRecording:
    def __init__(self, path, mm, rate, center, bits, is_float, meta):
        self.path, self._mm, self.rate, self.center = path, mm, rate, center
        self.bits, self.is_float, self.meta = bits, is_float, meta
        self.frames = mm.shape[0]

    @property
    def seconds(self):
        return self.frames / self.rate

    def read(self, start=0, count=None):
        """complex64 samples [start, start + count), full scale 1.0."""
        start = max(0, int(start))
        end = self.frames if count is None else min(self.frames, start + int(count))
        raw = self._mm[start:end]
        if self.bits == 24:
            b = np.asarray(raw, dtype=np.uint8).reshape(-1, 2, 3)
            v = (b[..., 0].astype(np.int32) | (b[..., 1].astype(np.int32) << 8) | (b[..., 2].astype(np.int32) << 16))
            v = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float32) / float(1 << 23)
            return (v[:, 0] + 1j * v[:, 1]).astype(np.complex64)
        x = np.asarray(raw, dtype=np.float32)
        if not self.is_float:
            if self.bits == 8:
                x = (x - 128.0) / 128.0
            else:
                x = x / float(1 << (self.bits - 1))
        return (x[:, 0] + 1j * x[:, 1]).astype(np.complex64)


def _center_from_name(path):
    name = os.path.basename(path)
    m = re.search(r'(\d+(?:\.\d+)?)\s*MHz', name, re.I)
    if m:
        return float(m.group(1)) * 1e6
    m = re.search(r'(\d+(?:\.\d+)?)\s*kHz', name, re.I)
    if m:
        return float(m.group(1)) * 1e3
    m = re.search(r'_(\d{4,11})\s*Hz', name, re.I)
    if m:
        return float(m.group(1))
    return 0.0


def open_iq(path):
    size = os.path.getsize(path)
    meta = {}
    center = 0.0
    with open(path, 'rb') as f:
        riff, _, wave = struct.unpack('<4sI4s', f.read(12))
        if riff not in (b'RIFF', b'RF64', b'BW64') or wave != b'WAVE':
            raise ValueError('%s: not a WAV or RF64 file' % path)
        ds64_data = None
        fmt = None
        off = 12
        while off + 8 <= size:
            f.seek(off)
            cid, csz = struct.unpack('<4sI', f.read(8))
            if cid == b'ds64':
                body = f.read(min(csz, 64))
                _, ds64_data, _ = struct.unpack('<QQQ', body[:24])
            elif cid == b'fmt ':
                body = f.read(min(csz, 40))
                tag, ch, rate, _, align, bits = struct.unpack('<HHIIHH', body[:16])
                if tag == 0xFFFE and len(body) >= 26:          # WAVE_FORMAT_EXTENSIBLE: the sub-format's tag
                    tag = struct.unpack('<H', body[24:26])[0]
                fmt = (tag, ch, rate, align, bits)
            elif cid == b'auxi':
                body = f.read(min(csz, 1 << 16))
                if body[1:2] == b'\x00' and body[:1] == b'<':    # SDR Console: UTF-16 XML
                    txt = body.decode('utf-16-le', 'replace')
                    meta.update(re.findall(r'(\w+)="([^"]*)"', txt))
                    if meta.get('RadioCenterFreq'):
                        center = float(meta['RadioCenterFreq'])
                elif len(body) >= 36:                           # HDSDR / SDR#: two SYSTEMTIMEs, then centre Hz
                    c = struct.unpack('<I', body[32:36])[0]
                    if c > 0:
                        center = float(c)
            elif cid == b'data':
                if fmt is None:
                    raise ValueError('%s: data before fmt' % path)
                n = ds64_data if (csz == 0xFFFFFFFF and ds64_data is not None) else csz
                n = min(n, size - off - 8)
                tag, ch, rate, align, bits = fmt
                if ch != 2:
                    raise ValueError('%s: %d channels; I/Q needs 2' % (path, ch))
                is_float = tag == 3
                if is_float and bits != 32:
                    raise ValueError('%s: %d-bit float not supported' % (path, bits))
                frames = n // align
                if bits == 8:
                    dt = np.uint8
                elif bits == 16:
                    dt = np.dtype('<i2')
                elif bits == 24:
                    dt = np.uint8
                elif bits == 32:
                    dt = np.dtype('<f4') if is_float else np.dtype('<i4')
                else:
                    raise ValueError('%s: %d-bit samples not supported' % (path, bits))
                shape = (frames, 6) if bits == 24 else (frames, 2)
                mm = np.memmap(path, dtype=dt, mode='r', offset=off + 8, shape=shape)
                if not center:
                    center = _center_from_name(path)
                return IQRecording(path, mm, rate, center, bits, is_float, meta)
            off += 8 + csz + (csz & 1)
    raise ValueError('%s: no data chunk' % path)


if __name__ == '__main__':
    import sys
    for p in sys.argv[1:]:
        r = open_iq(p)
        print('%s: %d Hz, %d-bit%s, centre %.0f Hz, %.1f s' % (p, r.rate, r.bits, ' float' if r.is_float else '',
                                                              r.center, r.seconds))
