#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the saved transcripts of the 576 synthetic cases with tools/versus.py.

With --decode, make fresh Vail transcripts from the original files and from
the recorder input. Without it, rescore the portable JSONL on any platform.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import versus as V
from versus_sets import CONDITIONS, SNRS


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def keyed(path):
    rows = {}
    for line in path.read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        key = row["id"]
        if key in rows:
            raise ValueError(f"duplicate id {key}")
        rows[key] = row
    expected = {f"{condition}_{snr}_{n}" for condition in CONDITIONS for snr in SNRS
                for n in range(16 if condition == "short" else 7)}
    if rows.keys() != expected:
        raise ValueError(f"{path}: {len(expected - rows.keys())} missing, {len(rows.keys() - expected)} extra")
    return rows


def vail(exe, path):
    return subprocess.check_output([str(exe), str(path)]).decode("utf8").strip()


def record_samples(source):
    """Round the recorder PCM24 to PCM16 for vail_decode. Keep all padding."""
    import numpy as np
    with wave.open(str(source)) as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 3 or wav.getframerate() != 6000:
            raise ValueError("expected mono 6 kHz PCM24")
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), np.uint8).reshape(-1, 3).astype(np.int32)
        values = pcm @ [1, 256, 65536]
        values[values >= 8388608] -= 16777216
        return np.rint(values / 256).clip(-32768, 32767)


def with_noise(samples, digest, lead, tail):
    """The same margins filled with white noise at the median level of the clip's own spectrum. digest: the seed."""
    import numpy as np
    n, window = 4096, np.hanning(4096)
    power = np.abs(np.fft.rfft(samples[:len(samples) // n * n].reshape(-1, n) * window, axis=1)) ** 2
    level = np.sqrt(np.median(power) / np.log(2) / np.sum(window ** 2))
    draw = np.random.default_rng(int(digest[:8], 16))
    return np.concatenate([draw.normal(0, level, lead), samples, draw.normal(0, level, tail)])


def run_samples(exe, target, rate, samples):
    import numpy as np
    with wave.open(str(target), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        out.writeframes(np.rint(samples).clip(-32768, 32767).astype("<i2").tobytes())
    return vail(exe, target)


def baseline(manifest, exe, output):
    import numpy as np
    from scipy.signal import resample_poly
    from cwskimmer_play import convert, LEAD, TAIL
    fingerprint = checksum(exe)
    with TemporaryDirectory() as directory:
        recorder = Path(directory) / "recorder.wav"
        control = Path(directory) / "control.wav"
        rows = []
        for key, item in keyed(manifest).items():
            path = manifest.parent / item["wav"]
            convert(path, recorder)
            playback = record_samples(recorder)
            with wave.open(str(path)) as source:
                if source.getframerate() != 8000:
                    raise ValueError(f"expected 8 kHz source {path}")
                samples = np.frombuffer(source.readframes(source.getnframes()), "<i2")
            lead, tail = 8000 * LEAD, 8000 * TAIL
            digest = checksum(path)
            rows.append(dict(id=key, sha256=digest, playback=checksum(recorder), vail_exe=fingerprint,
                             vail=vail(exe, path), control=run_samples(exe, control, 6000, playback),
                             pad=run_samples(exe, control, 8000, np.pad(samples, (lead, tail))),
                             noise=run_samples(exe, control, 8000, with_noise(samples, digest, lead, tail)),
                             lead=run_samples(exe, control, 8000, np.pad(samples, (lead, 0))),
                             tail=run_samples(exe, control, 8000, np.pad(samples, (0, tail))),
                             roundtrip=run_samples(exe, control, 8000, resample_poly(playback, 4, 3))))
    save(rows, output)


def save(rows, output):
    tmp = output.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows), encoding="utf8")
    tmp.replace(output)


def combine(manifest, baseline_path, readout_path, output):
    refs, vail_rows, skimmer_rows = map(keyed, (manifest, baseline_path, readout_path))
    rows = []
    for key, item in refs.items():
        v = vail_rows[key]
        s = skimmer_rows[key]
        if v["sha256"] != s["sha256"] or v["playback"] != s["playback"]:
            raise ValueError(f"audio mismatch on {key}")
        if checksum(manifest.parent / item["wav"]) != v["sha256"]:
            raise ValueError(f"source changed on {key}")
        rows.append(dict(id=key, cond=item["cond"], snr=item["snr"], text=item["text"],
                         sha256=v["sha256"], playback=v["playback"], vail=v["vail"], control=v["control"],
                         pad=v["pad"], noise=v["noise"], lead=v["lead"], tail=v["tail"], roundtrip=v["roundtrip"],
                         skimmer=s["skimmer"], edge=s["edge"], frames=s["frames"],
                         duration=s["duration"], seconds=s["seconds"], peak=s["peak"], attempt=s["attempt"]))
    for items, key in ((vail_rows, "vail_exe"), (skimmer_rows, "exe")):
        hashes = {r[key] for r in items.values()}
        if len(hashes) != 1:
            raise ValueError("mixed executable versions")
        print(key, hashes.pop())
    for row in rows:
        validate(row)
    save(rows, output)


def validate(item):
    key = item["id"]
    if key.rsplit("_", 1)[0] != f"{item['cond']}_{item['snr']}":
        raise ValueError(f"inconsistent condition or SNR on {key}")
    for field in ("vail", "control", "pad", "noise", "lead", "tail", "roundtrip", "text"):
        if not isinstance(item[field], str):
            raise ValueError(f"invalid {field} on {key}")
    if abs(item["seconds"] - item["duration"] - 5) > 1.2:
        raise ValueError(f"playback duration mismatch on {key}")
    if not item["frames"] or item["frames"][-1]["at"] >= item["seconds"]:
        raise ValueError(f"missing or mistimed audit frames on {key}")
    if item["edge"] and not item["skimmer"]:
        raise ValueError(f"only partial labels on {key}")
    for texts in [item["skimmer"]] + [frame["labels"] for frame in item["frames"]]:
        if not isinstance(texts, list) or not all(isinstance(t, str) and t.strip() for t in texts):
            raise ValueError(f"invalid Skimmer transcript on {key}")


def audit(items):
    previous = {i["id"]: i["frames"][-1]["labels"] for i in items}
    vanished = [i["id"] for i in items if not i["skimmer"] and any(f["labels"] for f in i["frames"])]
    print("Playback attempt within successful run", sorted(Counter(i["attempt"] for i in items).items()))
    print("Scaled to prevent clipping", sum(i["peak"] > 1 for i in items))
    print("Labels per clip", sorted(Counter(len(i["skimmer"]) for i in items).items()))
    print("Clips with an edge fragment at the end", [i["id"] for i in items if i["edge"]])
    print("Blank at the end with text earlier", vanished)
    print("Different from last audit frame", sum(previous[i["id"]] != i["skimmer"] for i in items),
          "last audit frame CER", round(V.cer(V.score(items, previous)), 4))
    print("Vail empty with both margins by SNR", sorted(Counter(i["snr"] for i in items if not i["pad"]).items()))


def check_earlier_labels(items, final):
    """Post-hoc sensitivity check. Allow the reference to pick the frame as well as the station."""
    candidates = {}
    for item in items:
        earlier = [label for frame in item["frames"] for label in frame["labels"]]
        candidates[item["id"]] = item["skimmer"] + earlier
    best = V.score(items, candidates)
    print("Best single label across all frames", sum(r[0] for r in best), "edits, CER", round(V.cer(best), 4),
          "fewer edits on", sum(a[0] < b[0] for a, b in zip(best, final)), "files")


def report(path):
    items = list(keyed(path).values())
    for item in items:
        validate(item)
    audit(items)
    scores = {name: V.score(items, {i["id"]: i[name] for i in items})
              for name in ("vail", "control", "skimmer", "lead", "tail", "pad", "noise", "roundtrip")}
    check_earlier_labels(items, scores["skimmer"])
    for name, rows in scores.items():
        print(name, "edits, symbols, edits with spaces, symbols with spaces", *map(sum, zip(*rows)),
              "perfect", sum(r[0] == 0 for r in rows), "empty", sum(not i[name] for i in items),
              "CER", round(V.cer(rows), 4), "CER+sp", round(V.cer(rows, 2), 4))
    for name in ("vail", "control"):
        a, b = scores[name], scores["skimmer"]
        fewer = sum(r[0] < s[0] for r, s in zip(a, b))
        equal = sum(r[0] == s[0] for r, s in zip(a, b))
        print(name, "fewer / equal / more edits", fewer, equal, len(items) - fewer - equal)
        print("Skimmer minus", name, "in points, 95% bootstrap interval", *[round(n, 4) for n in V.against(items, a, b)])
    for key, groups in (("cond", CONDITIONS), ("snr", SNRS)):
        print(f"| {key} | files | symbols | Vail | pad | control | CW Skimmer | blank |")
        for group in groups:
            indices = [n for n, i in enumerate(items) if i[key] == group]
            rates = [V.cer([scores[name][j] for j in indices]) for name in ("vail", "pad", "control", "skimmer")]
            symbols = sum(scores["vail"][j][1] for j in indices)
            blank = sum(not items[j]["skimmer"] for j in indices)
            print(f"| {group} | {len(indices)} | {symbols} |", " | ".join(f"{r:.2f}" for r in rates), f"| {blank} |")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--manifest", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--decode", type=Path, metavar="VAIL_DECODE")
    mode.add_argument("--combine", nargs=2, type=Path, metavar=("VAIL", "SKIMMER"))
    args = p.parse_args()
    if (args.decode or args.combine) and not args.manifest:
        p.error("--manifest is needed to make transcripts")
    if args.decode:
        baseline(args.manifest, args.decode.resolve(), args.output)
        return
    if args.combine:
        combine(args.manifest, *args.combine, args.output)
    report(args.output)


if __name__ == "__main__":
    main()
