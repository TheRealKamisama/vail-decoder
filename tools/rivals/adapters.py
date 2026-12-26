# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs other CW decoders for tools/versus.py, each in a container without network access.

A worker (worker.py, worker.mjs or a program that takes a WAV) reads JSON Lines {id, wav} on stdin and writes {id, text}, or
{id, error} for a file on which the decoder failed. Every file gets a fresh decoder with the settings its authors ship for recordings, and no pitch, speed or text. The rivals'
sources and models are not part of this repository; docs/versus.md says where each comes from."""
import ast
import json
import os
import subprocess
import tempfile
import zlib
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
for _n in ("sherlock", "morse_rs", "morse_rs_all", "modern_cw", "modern_cw_classic", "cw4i", "ggmorse", "multimon", "morsedec", "x6x00", "csdr_skimmer", "manta", "fldigi", "fldigi_18"):
    DECODERS[_n] = (EXE, ["python3", "%H/worker_exe.py", _n, "%R"], 6)

# the programs, sources and models that each consists of, in the directory with the rivals
FILES = {
    "morsedecode": ["MorseDecode/morse_decode/core"],
    "deepcw": ["deepcw-engine/examples/python", "deepcw-engine/model.onnx", "deepcw-engine/model.onnx.json"],
    "cwformer": ["dl/cwformer-v5/x"],
    "morseformer": ["morseformer", "dl/morseformer"],
    "deepfist": ["DeepFist/deepfist", "dl/deepfist/model.pt"],
    "morsedesk": ["morsedesk/morsedesk"],
    "cw_decoder": ["cw-decoder"],
    "picw": ["pi-cw"],
    "sherlock": ["_build/SherlockMorse/release/cwtool"],
    "morse_rs": ["_build/morse-rs/release/morse"],
    "morse_rs_all": ["_build/morse-rs/release/morse"],
    "modern_cw": ["_build/modern-cw-decoder/release/cw-cli", "dl/modern-cw"],
    "modern_cw_classic": ["_build/modern-cw-decoder/release/cw-cli"],
    "cw4i": ["_build/cw4i/release/examples/wav"],
    "ggmorse": ["_build/c/ggmorse-from-file"],
    "multimon": ["_build/c/multimon-ng"],
    "morsedec": ["_build/c/morsedec"],
    "x6x00": ["_build/c/cwdecode"],
    "csdr_skimmer": ["_build/c/csdr-cwskimmer", "_build/c/csdr-inst/lib"],
    "manta": ["_build/manta/release/manta"],
    "fldigi": ["_build/c/fldigi-cw"],
    "fldigi_18": ["_build/c/fldigi-cw"],
}


def checksum(name, rivals):
    """of a decoder: how it is run here and the files it consists of, but not the libraries of the container. Empty if they are not
    there, or there is no such decoder"""
    paths = [os.path.join(rivals, f) for f in FILES.get(name, [])]
    if not paths or not all(map(os.path.exists, paths)):
        return ""
    image, command, _ = DECODERS[name]
    with open(next(c for c in command if c.startswith("%H")).replace("%H", HERE), encoding="utf-8") as f:
        code = f.read()
    if command[1].endswith(".py"):                             # of a worker for several, its own function and what they share
        code = "".join(ast.get_source_segment(code, n) for n in ast.parse(code).body
                       if getattr(n, "name", None) not in DECODERS or name.startswith(n.name))
    crc = zlib.crc32(repr((image, command, code)).encode())
    for path in paths:
        found = [path] if os.path.isfile(path) else [os.path.join(d, f) for d, _, names in os.walk(path) for f in names]
        for f in sorted(os.path.relpath(f, rivals) for f in found):
            if not any(part.startswith(".") or part == "__pycache__" for part in f.split(os.sep)):
                with open(os.path.join(rivals, f), "rb") as b:
                    crc = zlib.crc32(b.read(), zlib.crc32(f.encode(), crc))
    return "%08x" % crc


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
