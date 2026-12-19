#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check that two builds decode identically: tools/same.py --builds A,B [options]

  --seeds N       eval.py grid with N seeds (default 4: 464 cases)
  --weak-every K  every Kth case of the weak-signal grid over all its conditions (default 6: 420 of 2520; 0: none)
  --wav F,G       more WAV files (any rate), e.g. real recordings
  --jobs N        parallel jobs (default: all cores)
  --show N        print the first N differences in full (default 3)

Every case is decoded by every build three ways: vail_decode (current channel), -a -c (every channel's text and its
Morse evidence) and -m -q (the host text under delete-and-append, and each character's confidence), and the outputs are
compared byte for byte with those of the first build. Audio is synthesised once into A/same/; each build's outputs are
kept in BUILD/same/out/ and reused while they are newer than its vail_decode."""
import os
import subprocess
import sys
import zlib
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval as evalgrid  # noqa: E402
import weak as weakgrid  # noqa: E402

FLAGS = {"cur": [], "all": ["-a", "-c"], "host": ["-m", "-q"]}


def eval_cases(seeds):
    out = []
    for c in evalgrid.with_seeds(evalgrid.cases(False), seeds):
        args = ["-t", c["text"], "-w", str(c["wpm"]), "-f", str(c["pitch"]), "-j", str(c["jitter"]),
                "-r", str(zlib.crc32(c["name"].encode()) % 100000)]
        if c["snr"] is not None:
            args += ["-n", str(c["snr"])]
        if c["fade"]:
            args += ["-F", "0.3", "-D", str(c["fade"])]
        out.append(("eval_" + c["name"], args + c.get("extra", [])))
    return out


def weak_cases(every):
    if every <= 0:
        return []
    out = []
    grid = weakgrid.make_cases([20, 25, 30], [-4, -6, -8, -10, -12, -14], list(weakgrid.CONDITIONS), 2,
                               len(weakgrid.TEXTS))
    for c in grid[::every]:
        opts = list(weakgrid.CONDITIONS[c["cond"]])
        for k, o in enumerate(opts):
            if o == "-S":
                hz, rest = opts[k + 1].split(":", 1)
                opts[k + 1] = f"{c['pitch'] + int(hz)}:{rest}"
        out.append(("weak_" + c["name"], ["-t", c["text"], "-w", str(c["wpm"]), "-f", str(c["pitch"]),
                                          "-n", str(c["snr"]), "-r", str(c["seed"])] + opts))
    return out


def gen(args):
    name, cw, cwgen, wavdir = args
    wav = os.path.join(wavdir, name + ".wav")
    if not os.path.exists(wav):
        subprocess.run([cwgen, "-o", wav + ".tmp"] + cw, check=True)
        os.replace(wav + ".tmp", wav)
    return wav


def decode(args):
    build, name, wav, flag = args
    outdir = os.path.join(build, "same", "out")
    path = os.path.join(outdir, f"{name}.{flag}.txt")
    exe = os.path.join(build, "vail_decode")
    if os.path.exists(path) and os.path.getmtime(path) > os.path.getmtime(exe):
        with open(path, encoding="latin-1") as f:
            return f.read()
    got = subprocess.run([exe] + FLAGS[flag] + [wav], check=True, capture_output=True).stdout.decode("latin-1")
    with open(path + ".tmp", "w", encoding="latin-1") as f:
        f.write(got)
    os.replace(path + ".tmp", path)
    return got


def main():
    argv = sys.argv[1:]

    def opt(name, default):
        return argv[argv.index(name) + 1] if name in argv else default
    builds = [os.path.abspath(b) for b in opt("--builds", "").split(",") if b]
    if len(builds) < 2:
        sys.exit("usage: same.py --builds A,B [--seeds N] [--weak-every K] [--wav F,G] [--jobs N] [--show N]")
    seeds = int(opt("--seeds", "4"))
    every = int(opt("--weak-every", "6"))
    wavs = [w for w in opt("--wav", "").split(",") if w]
    jobs = int(opt("--jobs", str(os.cpu_count() or 4)))
    show = int(opt("--show", "3"))

    wavdir = os.path.join(builds[0], "same")
    os.makedirs(wavdir, exist_ok=True)
    for b in builds:
        os.makedirs(os.path.join(b, "same", "out"), exist_ok=True)
    synth = eval_cases(seeds) + weak_cases(every)
    with Pool(jobs) as pool:
        files = pool.map(gen, [(n, cw, os.path.join(builds[0], "cwgen"), wavdir) for n, cw in synth], chunksize=4)
        cases = [(n, f) for (n, _), f in zip(synth, files)]
        cases += [("wav_" + os.path.splitext(os.path.basename(w))[0], os.path.abspath(w)) for w in wavs]
        todo = [(b, n, f, flag) for b in builds for n, f in cases for flag in FLAGS]
        outs = dict(zip([(b, n, flag) for b, n, _, flag in todo], pool.map(decode, todo, chunksize=2)))
    bad = 0
    for b in builds[1:]:
        diffs = [(n, flag) for n, _ in cases for flag in FLAGS if outs[(b, n, flag)] != outs[(builds[0], n, flag)]]
        print(f"{os.path.relpath(b)} vs {os.path.relpath(builds[0])}: {len(cases)} cases x {len(FLAGS)} outputs, "
              f"{len(diffs)} differ")
        for n, flag in diffs[:show]:
            print(f"--- {n} ({' '.join(FLAGS[flag]) or 'default'})")
            print("  " + outs[(builds[0], n, flag)].rstrip("\n").replace("\n", "\n  "))
            print("+++")
            print("  " + outs[(b, n, flag)].rstrip("\n").replace("\n", "\n  "))
        if len(diffs) > show:
            print("  ... and " + ", ".join(f"{n}.{flag}" for n, flag in diffs[show:show + 20]))
        bad += len(diffs)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
