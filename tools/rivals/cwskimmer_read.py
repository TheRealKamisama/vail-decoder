#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read CW Skimmer 2.1 Raw Text labels from the native bitmap font.

No transcription, case metadata, or reference is used to recognize the pixels.
Every column must match, including inter-character spaces. Ambiguous or partial
labels inside the panel are errors. Count vertically cut off edge labels
separately. Run this on the same Windows machine as cwskimmer_play.py.
"""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
from functools import lru_cache
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

GDI = ct.WinDLL("gdi32")
for func in (GDI.CreateCompatibleDC, GDI.CreateDIBSection, GDI.SelectObject, GDI.CreateFontW):
    func.restype = wt.HANDLE
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 /?.,=+-*()@'!;:\"$&»<>#_%[]"
HEIGHT = 12


def columns(ink):
    return np.packbits(ink.T, axis=1).tobytes()


@lru_cache
def alphabet():
    """Render isolated characters locally; do not distribute a bitmap font."""
    dc = wt.HDC(GDI.CreateCompatibleDC(None))
    data = ct.c_void_p()
    header = (ct.c_int * 11)(40, 32, -16, 1 + (32 << 16))
    bitmap = wt.HBITMAP(GDI.CreateDIBSection(dc, header, 0, ct.byref(data), None, 0))
    font = wt.HFONT(GDI.CreateFontW(-11, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, "MS Sans Serif"))
    old_bitmap = wt.HGDIOBJ(GDI.SelectObject(dc, bitmap))
    old_font = wt.HGDIOBJ(GDI.SelectObject(dc, font))
    glyphs = {}
    try:
        for character in ALPHABET:
            size = wt.SIZE()
            GDI.GetTextExtentPoint32W(dc, character, 1, ct.byref(size))
            if not data or size.cy != 13 or not 0 < size.cx <= 32:
                raise ValueError("expected 96 DPI MS Sans Serif bitmap font")
            GDI.TextOutW(dc, 0, 0, character, 1)
            GDI.GdiFlush()
            pixels = np.frombuffer(ct.string_at(data, 32 * 16 * 4), np.uint8).reshape(16, 32, 4)
            key = columns(pixels[:HEIGHT, :size.cx, 1] == 0)
            if key in glyphs:
                raise ValueError(f"indistinguishable symbols {glyphs[key]} and {character}")
            glyphs[key] = character
    finally:
        GDI.SelectObject(dc, old_font)
        GDI.SelectObject(dc, old_bitmap)
        GDI.DeleteObject(font)
        GDI.DeleteObject(bitmap)
        GDI.DeleteDC(dc)
    return glyphs


def recognize(mask):
    """The font is proportional. Keep at most two exact parses per column."""
    ink = columns(mask)
    glyphs = alphabet()
    widths = sorted({len(key) for key in glyphs})
    paths = {0: [""]}
    for pos in range(0, len(ink), 2):
        if pos not in paths:
            continue
        for width in widths:
            end = pos + width
            if end > len(ink):
                break
            ch = glyphs.get(ink[pos:end])
            if ch:
                options = paths.setdefault(end, [])
                options.extend(t + ch for t in paths[pos][:2 - len(options)])
    choices = paths.get(len(ink), [])
    if len(choices) != 1:
        raise ValueError(f"{len(choices)} exact parses at width {mask.shape[1]}, matched through {max(paths) // 2}")
    return choices[0].strip()


def labels(path, edge):
    with Image.open(path) as image:
        a = np.array(image)
    if a.shape != (224, 1004, 3) or not np.isin(a[:, -1, 0], [192, 240]).any():
        raise ValueError("wrong band-map layout")
    yellow = (a[:, :, 0] == 238) & (a[:, :, 1] == 238) & (a[:, :, 2] == 192)
    occupied = yellow.any(axis=1)
    lines = []
    y = 0
    while y < len(a):
        if not occupied[y]:
            y += 1
            continue
        if y == 0:
            # A row centered above the visible map can leave just its bottom
            # few scan lines. Count the fragment, never guess its letters.
            gaps = np.flatnonzero(~occupied)
            if not len(gaps):
                raise ValueError("full band map, cannot locate first label")
            clipped = int(gaps[0]) % HEIGHT
            if clipped:
                edge.append("top")
                y += clipped
                continue
        if y + HEIGHT > len(a):
            edge.append("bottom")
            break
        x = np.flatnonzero(yellow[y])
        start, stop = int(x[0]), int(x[-1]) + 1
        if start not in (27, 43) or stop >= a.shape[1] - 1:
            raise ValueError(f"clipped label at {start},{y}..{stop}")
        stripe = a[y:y + HEIGHT, start:stop]
        ink = np.all(stripe == 0, axis=2)
        if not (ink | yellow[y:y + HEIGHT, start:stop]).all():
            raise ValueError(f"partial label at {start},{y}..{stop}")
        text = recognize(ink)
        if text:
            lines.append((y + HEIGHT // 2, text))
        y += HEIGHT
    return lines


def transcribe(folder, record):
    if abs(record["seconds"] - record["duration"] - 1 - record.get("tail", 4)) > 1.2:
        raise ValueError("playback duration mismatch")
    for name, playing in (("start", True), ("end", False)):
        with Image.open(folder / (name + ".png")) as image:
            if image.size != (304, 136) or (image.getpixel((154, 117))[0] == 0) != playing:
                raise ValueError("unexpected recorder state at " + name)
            progress = np.count_nonzero(np.asarray(image)[84, 16:284, 1] == 128)
            if (playing and progress > 5) or (not playing and progress < 264):
                raise ValueError("unexpected progress bar at " + name)
    with Image.open(folder / "reset.png") as image:
        reset = np.asarray(image)
        if reset.shape != (224, 1004, 3) or not (reset[:112] == 192).all() or not (reset[112:] == 240).all():
            raise ValueError("not reset")
    edge = []
    lines = labels(folder / "last.png", edge)
    if edge and not lines:
        raise ValueError("only partial labels visible")
    return [text for _, text in lines], edge


def audit_frames(folder, record):
    """Keep earlier label lists separate so they cannot affect the final readout."""
    frames = []
    for number, seconds in enumerate(record["frames"], start=1):
        edge = []
        lines = labels(folder / f"band{number:03d}.png", edge)
        frames.append(dict(at=seconds, labels=[text for _, text in lines], edge=edge))
    return frames


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("captures", type=Path)
    p.add_argument("manifest", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    rows = []
    for n, line in enumerate(args.manifest.read_text(encoding="utf8").splitlines()):
        if not line.strip():
            continue
        item = json.loads(line)
        folder = args.captures / args.manifest.stem / f"{n:05d}"
        record = json.loads((folder / "done.json").read_text())
        wav = args.manifest.parent / item["wav"]
        if hashlib.sha256(wav.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"{folder}: input changed")
        try:
            texts, edge = transcribe(folder, record)
            frames = audit_frames(folder, record)
        except ValueError as exc:
            raise ValueError(f"{folder}: {exc}") from exc
        rows.append(dict(id=item["id"], sha256=record["sha256"], playback=record["playback"],
                         exe=record["exe"], skimmer=texts, edge=edge, frames=frames,
                         static=record.get("static", False), tail_seconds=record.get("tail", 4),
                         duration=record["duration"], seconds=record["seconds"],
                         peak=record["peak"], attempt=record["attempt"]))
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf8")
    tmp.replace(args.output)
    print(len(rows), "recordings")


if __name__ == "__main__":
    main()
