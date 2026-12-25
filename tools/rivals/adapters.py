# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs other CW decoders for tools/versus.py, each in a container without network access.

A worker (worker.py, worker.mjs or a program that takes a WAV) reads JSON Lines {id, wav} on stdin and writes {id, text}.
Every file gets a fresh decoder with the settings its authors ship for recordings, and no pitch, speed or text. The rivals'
sources and models are not part of this repository; docs/versus.md says where each comes from."""
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PY, NODE, EXE = "cw-rivals", "node:24-slim", "cw-rivals-exe"

# name: (image, command, workers); %R is the directory with the rivals, %H this one
DECODERS = {
    "morsedecode": (NODE, ["node", "%H/worker.mjs", "%R/MorseDecode/morse_decode/core/decoder.mjs"], 6),
    "deepcw": (PY, ["python", "%H/worker.py", "deepcw", "%R"], 6),
    "cwformer": (PY, ["python", "%H/worker.py", "cwformer", "%R"], 4),
    "morseformer": (PY, ["python", "%H/worker.py", "morseformer", "%R"], 4),
    "deepfist": (PY, ["python", "%H/worker.py", "deepfist", "%R"], 4),
    "morsedesk": (PY, ["python", "%H/worker.py", "morsedesk", "%R"], 4),
    "cw_decoder": (PY, ["python", "%H/worker.py", "cw_decoder", "%R"], 4),
    "picw": (PY, ["python", "%H/worker.py", "picw", "%R"], 4),
}
for _n in ("sherlock", "morse_rs", "modern_cw", "modern_cw_classic", "cw4i", "ggmorse", "multimon", "morsedec", "x6x00", "csdr_skimmer", "manta", "fldigi", "fldigi_18"):
    DECODERS[_n] = (EXE, ["python3", "%H/worker_exe.py", _n, "%R"], 6)


def shard(name, items, rivals):
    image, command, _ = DECODERS[name]
    command = [c.replace("%H", HERE).replace("%R", rivals) for c in command]
    mounts = {HERE, rivals} | {os.path.dirname(i["wav"]) for i in items}
    mounts = [m for m in mounts if not any(m != o and m.startswith(o + os.sep) for o in mounts)]
    args = ["docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--tmpfs", "/tmp", "--cap-drop", "ALL", "--cpu-shares", "128",
            "--cpuset-cpus", ",".join(map(str, sorted(os.sched_getaffinity(0)))),
            "-e", "OMP_NUM_THREADS=1", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
            "--user", f"{os.getuid()}:{os.getgid()}"]
    for m in mounts:
        args += ["-v", f"{m}:{m}:ro"]
    feed = "".join(json.dumps({"id": i["id"], "wav": i["wav"]}) + "\n" for i in items)
    with tempfile.TemporaryFile() as err:
        p = subprocess.run(args + [image] + command, input=feed.encode(), stdout=subprocess.PIPE, stderr=err)
        err.seek(0)
        if p.returncode:
            raise SystemExit(f"{name}: exit {p.returncode}\n" + err.read().decode("utf-8", "replace")[-3000:])
    out = []
    for line in p.stdout.decode("utf-8", "replace").splitlines():
        if line.startswith("{"):
            out.append(json.loads(line))
    if len(out) != len(items):
        raise SystemExit(f"{name}: {len(out)} transcripts for {len(items)} files")
    return out


def run(name, items, rivals, jobs):
    if name not in DECODERS:
        raise SystemExit(f"no adapter for {name}; have {', '.join(DECODERS)}")
    n = max(1, min(DECODERS[name][2], jobs, len(items)))
    items = sorted(items, key=lambda i: os.path.getsize(i["wav"]))   # so that the shards take about as long
    with ThreadPoolExecutor(n) as pool:
        parts = pool.map(lambda k: shard(name, items[k::n], rivals), range(n))
        return [r for part in parts for r in part]
