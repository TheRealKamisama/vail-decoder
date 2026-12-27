#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Play manifest WAVs through a local copy of Afreet CW Skimmer 2.1 on Windows.

Each worker owns one private desktop, profile, and recorder. Skimmer receives
only the numbered playback WAV. Save lossless band-map images for offline
transcription. See docs/cw-skimmer.md for the protocol.
"""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import wave

import numpy as np
from PIL import Image
import psutil
from scipy.signal import butter, resample_poly, sosfilt

USER = ct.WinDLL("user32", use_last_error=True)
GDI = ct.WinDLL("gdi32")
KERNEL = ct.WinDLL("kernel32", use_last_error=True)
ENUM = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
for func in (USER.CreateDesktopW, USER.GetWindowDC, GDI.CreateCompatibleDC,
             GDI.CreateDIBSection, GDI.SelectObject):
    func.restype = wt.HANDLE

DEFAULT_EXE = Path(os.environ["ProgramFiles(x86)"]) / "Afreet/CwSkimmer/CwSkimmer.exe"
RATE = 6000
LEAD = 1
TAIL = 4
LONG_TAIL = 15
BAND_SIZE = (1004, 224)


def static_pads(source, tail=TAIL):
    """Generate background at cwgen's 8 kHz rate, independent of playback order."""
    seed = int.from_bytes(hashlib.sha256(source.read_bytes()).digest()[:16], "little")
    rng = np.random.Generator(np.random.PCG64(seed))
    warmup = 2000
    x = rng.normal(0, 3276.7, warmup + 8000 * (LEAD + tail))
    if source.stem.startswith("rx_"):
        # cwgen's receiver has a fourth-order high pass followed by a fourth-order low pass.
        for hz, kind in ((350, "highpass"), (1100, "lowpass")):
            x = sosfilt(butter(4, hz, kind, fs=8000, output="sos"), x)
    noise = np.rint(x[warmup:]).clip(-32768, 32767).astype("<i2")
    return noise[:8000 * LEAD], noise[8000 * LEAD:]


def pcm24(signal, peak):
    pcm = np.rint(signal * (8388607 / peak)).clip(-8388608, 8388607).astype("<i4")
    return pcm.view("u1").reshape(-1, 4)[:, :3].tobytes()


def convert(source, target, static=False, tail=TAIL):
    with wave.open(str(source)) as wav:
        if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            raise ValueError(f"expected mono PCM16 in {source}")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), "<i2")
        rate = wav.getframerate()
        if len(samples) != wav.getnframes() or not len(samples):
            raise ValueError(f"truncated or empty file {source}")
    signal = resample_poly(samples.astype(np.float64) / 32768, RATE, rate)
    peak = max(1., np.max(np.abs(signal)))
    before, after = bytes(3 * RATE * LEAD), bytes(3 * RATE * tail)
    if static:
        if rate != 8000:
            raise ValueError("static padding requires 8 kHz synthetic input")
        lead, end = static_pads(source, tail)
        # Resample pieces independently so the original clip and the first four
        # seconds of the tail are byte-identical across corresponding runs.
        before = pcm24(resample_poly(lead / 32768., RATE, rate), peak)
        after = pcm24(resample_poly(end[:TAIL * rate] / 32768., RATE, rate), peak)
        if tail > TAIL:
            after += pcm24(resample_poly(end[TAIL * rate:] / 32768., RATE, rate), peak)
    with wave.open(str(target), "wb") as out:
        out.setparams((1, 3, RATE, 0, "NONE", ""))
        out.writeframesraw(before)
        out.writeframesraw(pcm24(signal, peak))
        out.writeframes(after)
    return len(signal) / RATE, float(peak)


def wait_for(probe, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = probe()
        if result:
            return result
        time.sleep(.06)
    raise TimeoutError("waiting for " + probe.__name__)


def windows(parent=None, pid=None, kind=None):
    handles = []

    @ENUM
    def include(handle, _):
        owner = wt.DWORD()
        USER.GetWindowThreadProcessId(handle, ct.byref(owner))
        if pid is not None and owner.value != pid:
            return True
        name = ct.create_unicode_buffer(100)
        USER.GetClassNameW(handle, name, len(name))
        if (kind is None or name.value == kind) and USER.IsWindowVisible(handle):
            handles.append(handle)
        return True

    if parent is None:
        USER.EnumWindows(include, 0)
    else:
        USER.EnumChildWindows(parent, include, 0)
    return handles


def size(handle):
    rect = wt.RECT()
    if not USER.GetWindowRect(handle, ct.byref(rect)):
        raise ct.WinError(ct.get_last_error())
    return rect.right - rect.left, rect.bottom - rect.top


def capture(handle):
    """Print directly to a DIB. Composited desktop pixels lose the bitmap font."""
    width, height = size(handle)
    dc = wt.HDC(USER.GetWindowDC(handle))
    mem = wt.HDC(GDI.CreateCompatibleDC(dc))
    data = ct.c_void_p()
    header = (ct.c_int * 11)(40, width, -height, 1 + (32 << 16))
    bitmap = wt.HBITMAP(GDI.CreateDIBSection(mem, header, 0, ct.byref(data), None, 0))
    previous = wt.HGDIOBJ(GDI.SelectObject(mem, bitmap))
    try:
        if not data or not USER.PrintWindow(handle, mem, 0):
            raise RuntimeError("PrintWindow failed")
        GDI.GdiFlush()
        return Image.frombytes("RGB", (width, height), ct.string_at(data, width * height * 4), "raw", "BGRX")
    finally:
        GDI.SelectObject(mem, previous)
        GDI.DeleteObject(bitmap)
        GDI.DeleteDC(mem)
        USER.ReleaseDC(handle, dc)


def desktop():
    name = "VailPlayback" + str(os.getpid())
    handle = USER.CreateDesktopW(name, None, None, 0, 0x1ff, None)
    if not handle or not USER.SetThreadDesktop(wt.HANDLE(handle)):
        raise ct.WinError(ct.get_last_error())
    return name


class Startup(ct.Structure):
    _fields_ = [("cb", wt.DWORD), ("reserved", wt.LPWSTR), ("desktop", wt.LPWSTR),
                ("title", wt.LPWSTR), ("options", wt.DWORD * 8), ("reserved2", wt.LPVOID),
                ("handles", wt.HANDLE * 3)]


class ProcessInfo(ct.Structure):
    _fields_ = [("process", wt.HANDLE), ("thread", wt.HANDLE), ("pid", wt.DWORD), ("tid", wt.DWORD)]


def start(exe, folder, desk):
    profile = folder / "skimmer.ini"
    profile.write_text(f"""[Windows]
Width=1483
Height=366
Left=0
Top=0
[Audio]
Mute=1
Volume=0
[BandMap]
Width=1010
Filter=3
Blind=0
[Recorder]
Visible=1
Loop=0
WavDir={folder}
[Telnet]
TelnetSrvEnabled=0
[Radio]
SdrType=1
[sdrSSB]
RigNo=0
""", encoding="mbcs")
    si = Startup()
    si.cb = ct.sizeof(si)
    si.desktop = desk
    pi = ProcessInfo()
    command = ct.create_unicode_buffer(subprocess.list2cmdline([str(exe), "ini=" + str(profile)]))
    if not KERNEL.CreateProcessW(str(exe), command, None, None, False, 0, None, None,
                                 ct.byref(si), ct.byref(pi)):
        raise ct.WinError(ct.get_last_error())
    KERNEL.CloseHandle(wt.HANDLE(pi.process))
    KERNEL.CloseHandle(wt.HANDLE(pi.thread))
    return psutil.Process(pi.pid)


def controls(process):
    def main_window():
        for child in [process] + process.children():
            forms = windows(pid=child.pid, kind="TMainForm")
            if forms:
                return child.pid, forms[0]

    pid, main = wait_for(main_window, 35)
    recorder = wait_for(lambda: windows(pid=pid, kind="TTapeRecDialog"), 15)[0]
    toolbar = wait_for(lambda: windows(recorder, pid, "TToolBar"))[0]
    frame = wait_for(lambda: windows(main, pid, "TBandFrame"))[0]
    band = wait_for(lambda: [p for p in windows(frame, pid, "TPanel") if size(p) == BAND_SIZE])[0]
    if size(toolbar) != (288, 22) or size(recorder) != (304, 136):
        raise RuntimeError("unsupported Recorder layout")
    return pid, recorder, toolbar, band


def open_wav(pid, toolbar, target):
    # Recorder's Open button, in toolbar client coordinates, at 96 logical DPI.
    point = 53 + (11 << 16)
    USER.PostMessageW(toolbar, 0x201, 1, point)
    USER.PostMessageW(toolbar, 0x202, 0, point)
    dialog = wait_for(lambda: windows(pid=pid, kind="#32770"))[0]
    edit = wait_for(lambda: windows(dialog, pid, "Edit"))[0]
    if not USER.SendMessageW(edit, 0x0c, 0, ct.c_wchar_p(str(target))):
        raise RuntimeError("could not set file name")
    USER.PostMessageW(dialog, 0x111, 1, USER.GetDlgItem(dialog, 1))
    wait_for(lambda: not USER.IsWindowVisible(dialog))


def progress(image):
    # First unobstructed scan line through the Recorder's progress bar.
    line = np.asarray(image)[84, 16:284, 1]
    return int(np.count_nonzero(line == 128))


def snapshot(band):
    # PrintWindow can race a repaint. Check the panel background, never the text.
    for delay in (0, .04, .08):
        if delay:
            time.sleep(delay)
        image = capture(band)
        if image.size == BAND_SIZE and np.isin(np.asarray(image)[5::20, -1, 0], [192, 240]).any():
            return image
    raise RuntimeError("unexpected band map")


def run_one(handles, source, folder, sample, index, static, tail):
    pid, recorder, toolbar, band = handles
    wav = folder / f"clip{index:05d}.wav"
    duration, peak = convert(source, wav, static, tail)
    sample.mkdir(exist_ok=True, parents=True)
    try:
        open_wav(pid, toolbar, wav)
        opened = time.monotonic()

        def playing():
            view = capture(recorder)
            return view if view.getpixel((154, 117))[0] == 0 and progress(view) < 250 else None

        initial = wait_for(playing, 14)
        start = time.monotonic()
        initial.save(sample / "start.png")
        first = snapshot(band)
        first.save(sample / "reset.png")
        if progress(initial) > 5:
            raise RuntimeError("recorder already advanced at start")
        if (np.asarray(first)[:, 27:, 0] == 238).any():
            raise RuntimeError("stale text at start")
        # Audit frames are separate from the final Raw Text readout.
        clip_end = LEAD + duration
        if static:
            times = list(np.arange(1., clip_end - .1, 1.))
            offsets = (0., 1., 2.3, 4., 8., 12.) if tail > TAIL else (0., 1., 2.3)
            times.extend(clip_end + offset for offset in offsets)
        else:
            times = list(np.arange(10., clip_end, 10.)) + [clip_end + 2.3]
        frames = []
        for tick in times:
            time.sleep(max(0., start + tick - time.monotonic()))
            view = snapshot(band)
            frames.append(round(time.monotonic() - start, 3))
            view.save(sample / f"band{len(frames):03d}.png")
        end = wait_for(lambda: ended(recorder), 15)
        seconds = time.monotonic() - start
        end.save(sample / "end.png")
        if abs(seconds - LEAD - duration - tail) > 1.2:
            raise RuntimeError("playback duration mismatch")
        snapshot(band).save(sample / "last.png")
        return dict(seconds=round(seconds, 3), opening=round(start - opened, 3), duration=duration, peak=peak, frames=frames,
                    static=static, tail=tail,
                    sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    playback=hashlib.sha256(wav.read_bytes()).hexdigest())
    finally:
        try:
            wav.unlink(missing_ok=True)
        except PermissionError:
            print("recorder still owns", wav.name, flush=True)


def ended(recorder):
    view = capture(recorder)
    if progress(view) >= 264 and view.getpixel((154, 117))[0] != 0:
        return view


def close(process):
    if not process.is_running():
        return
    for child in process.children() + [process]:
        for name in ("#32770", "TMainForm"):
            for handle in windows(pid=child.pid, kind=name):
                USER.PostMessageW(handle, 0x10, 0, 0)
    try:
        process.wait(8)
    except psutil.TimeoutExpired:
        for child in process.children():
            if child.name().lower() == "cwskimmer.exe":
                child.terminate()
        process.terminate()


def pending(args):
    """Validate prior checkpoints before opening the recorder for this shard."""
    for index in range(args.shard, len(args.inputs), args.jobs):
        row = args.inputs[index]
        sample = args.out / row["set"] / f"{row['n']:05d}"
        target = sample / "done.json"
        if not target.exists():
            yield index, row["path"], sample
            continue
        prev = json.loads(target.read_text())
        if (prev.get("static", False), prev.get("tail", TAIL)) != (args.static, args.tail):
            raise ValueError(f"changed padding on {sample}, use a different capture directory")
        if prev["exe"] != args.binary or prev["sha256"] != hashlib.sha256(row["path"].read_bytes()).hexdigest():
            raise ValueError(f"changed input {sample}")


def worker(args):
    todo = list(pending(args))
    if not todo:
        return
    desk = desktop()
    folder = args.out.resolve() / f"worker{args.shard}"
    folder.mkdir(parents=True, exist_ok=True)
    process = start(args.exe, folder, desk)
    try:
        handles = controls(process)
        failures = 0
        for index, path, sample in todo:
            if (args.out / "stop").exists():
                break
            for attempt in range(3):
                try:
                    result = run_one(handles, path, folder, sample, index, args.static, args.tail)
                    break
                except (RuntimeError, TimeoutError, OSError) as exc:
                    print("failed", sample, exc, flush=True)
                    if (args.out / "stop").exists():
                        raise
                    close(process)
                    time.sleep(2 + args.shard)
                    process = start(args.exe, folder, desk)
                    handles = controls(process)
            else:
                failures += 1
                if failures >= 4:
                    raise RuntimeError("repeated recorder failures")
                continue
            result["exe"] = args.binary
            result["attempt"] = attempt + 1
            tmp = sample / "record.tmp"
            tmp.write_text(json.dumps(result))
            tmp.replace(sample / "done.json")
            print(args.shard, sample, result["seconds"], flush=True)
        if failures:
            raise RuntimeError(f"{failures} incomplete recordings")
    finally:
        close(process)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("manifest", type=Path, nargs="+")
    p.add_argument("--exe", default=DEFAULT_EXE, type=Path)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--static", action="store_true", help="replace the two silent margins with seeded background noise")
    p.add_argument("--tail", type=int, choices=(TAIL, LONG_TAIL), default=TAIL, help="seconds of trailing audio")
    p.add_argument("--seed", type=int, help="shuffle each manifest independently before playback")
    p.add_argument("--shard", type=int)
    args = p.parse_args()
    if args.tail != TAIL and not args.static:
        p.error("long-tail check requires --static")
    if args.jobs < 1 or (args.shard is not None and not 0 <= args.shard < args.jobs):
        p.error("invalid worker count or index")
    if len({path.stem for path in args.manifest}) != len(args.manifest):
        p.error("manifest names must be unique")
    args.binary = hashlib.sha256(args.exe.read_bytes()).hexdigest()
    args.inputs = []
    for path in args.manifest:
        inputs = []
        for i, line in enumerate(path.read_text(encoding="utf8").splitlines()):
            if line.strip():
                source = (path.parent / json.loads(line)["wav"]).resolve()
                inputs.append({"set": path.stem, "n": i, "path": source})
        if args.seed is not None:
            random.Random(args.seed).shuffle(inputs)
        args.inputs.extend(inputs)
    if args.shard is not None:
        worker(args)
        return
    processes = []
    for shard in range(args.jobs):
        processes.append(subprocess.Popen([sys.executable, "-u", *sys.argv, "--shard", str(shard)]))
        time.sleep(2)
    codes = [proc.wait() for proc in processes]
    if any(codes):
        raise SystemExit(f"failed worker(s): {codes}")


if __name__ == "__main__":
    main()
