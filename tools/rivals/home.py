#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test sets for tools/versus.py made by the rivals' own generators: each on its home ground (docs/versus.md).

  tools/rivals/home.py RIVALS OUT [--only NAME,..]      writes OUT/NAME-dev.jsonl and OUT/NAME-test.jsonl with their audio

RIVALS holds the rivals' sources. Their code runs in containers without network access, and writes to OUT alone. The seeds of
the test halves are those their authors report with, where they name any; how much of it is made, and where it differs from what
they make, is in home_make.py."""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY, NODE, RUST = "cw-rivals", "node:24-slim", "cw-rivals-exe"


def container(image, command, rivals, out):
    subprocess.run(["docker", "run", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp", "--cap-drop", "ALL",
                    "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp", "--user", f"{os.getuid()}:{os.getgid()}",
                    "-v", f"{HERE}:{HERE}:ro", "-v", f"{rivals}:{rivals}:ro", "-v", f"{out}:{out}", image] + command, check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("rivals")
    p.add_argument("out")
    p.add_argument("--only", default="picw,cwformer,cwformer_exact,morseformer,morsedecode,morse_rs")
    a = p.parse_args()
    rivals, out = os.path.realpath(a.rivals), os.path.realpath(a.out)
    os.makedirs(out, exist_ok=True)
    for name in a.only.split(","):
        if name == "morsedecode":
            container(NODE, ["node", f"{HERE}/home.mjs", f"{rivals}/MorseDecode", out], rivals, out)
        elif name == "morse_rs":
            container(RUST, ["python3", "-I", f"{HERE}/home_make.py", name, rivals, out], rivals, out)
        else:
            container(PY, ["python", f"{HERE}/home_make.py", name, rivals, out], rivals, out)
        for part in ("dev", "test"):
            f = os.path.join(out, f"{name}-{part}.jsonl")
            print(f, sum(1 for _ in open(f)), "files")


if __name__ == "__main__":
    sys.exit(main())
