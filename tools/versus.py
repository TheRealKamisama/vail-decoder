#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Head to head: vail and other CW decoders on identical audio, scored the same way (docs/versus.md).

  tools/versus.py SET [--dec A,B,...] [--rivals DIR] [--sample N] [--jobs N] [--redo A,B] [--show N] [--by KEY] [--test]

SET is a manifest: JSON Lines with id, wav (absolute, or relative to the manifest), text, and any other keys, which --by
groups the results by. tools/versus_sets.py and tools/rivals/home.py write manifests. A decoder is a vail build directory (it
holds vail_decode, or vail-cli, which hears the whole audio band and not only one instance's part of it) or the name of an
adapter in tools/rivals/, which runs in a container without network access. Every decoder starts fresh on
each file, gets no pitch, speed or text, and is given the whole file. One that prints several signals is scored on the text
nearest the reference. Of a vail build it is the text of the signal chosen in the end; DIR:m scores what the screen of a host
shows (vail_decode -m), and DIR:a, as for others that print several, the channel nearest the reference. Of vail-cli it is the
nearest of one, two or three stations or all, their lines in the order of time; DIR:a also counts what it hides as not Morse. Transcripts are kept
beside the manifest, in SET.d/NAME.jsonl, and are used again until --redo names the decoder; a build's are kept by the
checksum of its vail_decode.

Of a set whose texts are all empty, recordings without Morse, it is counted what each decoder prints: the symbols, how many a
minute (from the key seconds), and in how many of the recordings; of several texts it is the longest.

A manifest's line with the key free is compared with the stretch of the text nearest to it: what comes before and after is not
counted, because its reference is not all that was sent.

CER is edits over reference characters, summed over the files, in keyed symbols: letters, digits and punctuation, a prosign
counting as one, spaces left out. CER+sp also counts spaces between words. Case, runs of spaces and the notation of
prosigns are not scored. "Files" is the share of files copied without an error in the letters.

--test sets the first decoder against each of the others: by how much the other's CER is higher, with the interval that holds
95 % of 4000 resamplings of the recordings (the key cap: clips of one recording are not independent; without it, files), and
in how many files each has fewer errors than the other."""
import json
import os
import random
import re
import subprocess
import sys
import zlib
from itertools import combinations
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RIVALS = os.path.join(ROOT, "tools", "rivals")

# one private character per prosign, so that each is one symbol; the notations decoders use for them
PROSIGNS = {"BT": "=", "AR": "+", "SK": "\u0001", "VA": "\u0001", "KN": "\u0002", "AS": "\u0003", "CQ": "CQ", "BK": "BK",
            "DX": "DX", "SN": "\u0004", "VE": "\u0004", "HH": "\u0005", "KA": "\u0006", "CT": "\u0006", "SOS": "SOS"}


def norm(text, spaces=True):
    """text in keyed symbols"""
    def pro(m):
        name = m.group(1).upper()
        return PROSIGNS.get(name, name)
    text = re.sub(r"<([A-Za-z]{2,3})>|\[([A-Za-z]{2,3})\]", lambda m: pro(m) if m.group(1) else
                  PROSIGNS.get(m.group(2).upper(), m.group(2)), text)
    text = re.sub(r"([a-z]{2})", lambda m: PROSIGNS.get(m.group(1).upper(), m.group(1)), text) if not text.islower() else text
    text = text.upper().replace("(", "\u0002").replace("&", "\u0003")
    text = re.sub(r"\s+", " ", text).strip()
    return text if spaces else text.replace(" ", "")


def lev(a, b):
    if not a or not b:
        return len(a) + len(b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            c = prev[j - 1] + (ca != cb)
            if prev[j] < c:
                c = prev[j] + 1
            if cur[j - 1] < c:
                c = cur[j - 1] + 1
            cur.append(c)
        prev = cur
    return prev[-1]


def lev_free(a, b):
    """edits between a and the nearest stretch of b"""
    prev = [0] * (len(b) + 1)
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j - 1] + (ca != cb), prev[j] + 1, cur[j - 1] + 1))
        prev = cur
    return min(prev)


def run_vail(args):
    build, item = args
    build, _, mode = build.partition(":")
    out = subprocess.run([os.path.join(build, "vail_decode")] + ["-" + m for m in mode] + [item["wav"]], capture_output=True)
    text = out.stdout.decode("utf-8", "replace").strip()
    if mode == "a":                                            # every channel's
        text = [line.split(":", 1)[1].strip() for line in text.splitlines() if ":" in line]
    elif mode == "m":                                          # what the screen of a host shows in the end
        text = text.replace(">", " ")
    return {"id": item["id"], "text": text}


def run_cli(args):
    """vail-cli's lines, in the order of time: all of them, and those of each station alone and with one or two others, because
    a sender may move and others answer. A station is what keeps to a frequency; of more than 8 those with the most text count"""
    dec, item = args
    build, _, mode = dec.partition(":")
    out = subprocess.run([os.path.join(build, "vail-cli"), "--json", "-t", "1"] + ["-" + m for m in mode] + [item["wav"]], capture_output=True)
    if out.returncode:
        raise SystemExit(f"{dec}: {item['wav']}: {out.stderr.decode('utf-8', 'replace')[-500:]}")
    stations, lines = [], sorted((json.loads(x) for x in out.stdout.decode("utf-8", "replace").splitlines()), key=lambda r: r["time"])
    for r in lines:
        near = [s for s in stations if abs(s[0] - r["frequency"]) <= 25]
        if near:
            min(near, key=lambda s: abs(s[0] - r["frequency"]))[1].append(r)
        else:
            stations.append([r["frequency"], [r]])
    stations = sorted((s[1] for s in stations), key=lambda s: -sum(len(r["text"]) for r in s))[:8]
    sets = [c for n in (1, 2, 3) for c in combinations(stations, n)] + [(lines,)]
    texts = [" ".join(r["text"] for r in sorted((r for s in c for r in s), key=lambda r: r["time"])) for c in sets]
    return {"id": item["id"], "text": sorted(set(texts))}


def key_of(dec):
    build, _, mode = dec.partition(":")
    for name in ("vail_decode", "vail-cli"):
        exe = os.path.join(build, name)
        if os.path.exists(exe):
            return "%s-%08x%s" % (name.replace("_decode", ""), zlib.crc32(open(exe, "rb").read()), mode and "-" + mode)
    return dec


def transcripts(dec, items, store, jobs, redo, rivals):
    """{id: text} of every item, decoding those not stored"""
    path = os.path.join(store, key_of(dec) + ".jsonl")
    have = {}
    if os.path.exists(path) and not redo:
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            have[r["id"]] = r["text"]
    todo = [i for i in items if i["id"] not in have]
    if todo:
        if os.path.isdir(dec.partition(":")[0]):
            with Pool(jobs) as pool:
                run = run_vail if os.path.exists(os.path.join(dec.partition(":")[0], "vail_decode")) else run_cli
                new = pool.map(run, [(dec, i) for i in todo], chunksize=max(1, min(8, len(todo) // (8 * jobs))))
        else:
            sys.path.insert(0, RIVALS)
            import adapters
            new = adapters.run(dec, todo, rivals, jobs)
        for r in new:
            have[r["id"]] = r["text"]
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            for k, t in have.items():
                f.write(json.dumps({"id": k, "text": t}, ensure_ascii=False) + "\n")
        os.replace(path + ".tmp", path)
    return have


def load(manifest):
    base = os.path.dirname(os.path.abspath(manifest))
    items = [json.loads(line) for line in open(manifest, encoding="utf-8") if line.strip()]
    for i in items:
        i["wav"] = os.path.normpath(os.path.join(base, i["wav"]))
    return items


def score(items, texts):
    """per item: edits and reference length without spaces, and with them; of a list of texts, the nearest"""
    out = []
    for i in items:
        got = texts.get(i["id"], "")
        r, rows, dist = norm(i["text"]), [], lev_free if i.get("free") else lev
        rn = r.replace(" ", "")
        for h in (got or [""]) if isinstance(got, list) else [got]:
            h = norm(h)
            hn = h.replace(" ", "")
            e = dist(rn, hn)
            rows.append((e, len(rn), e if r == rn and h == hn else dist(r, h), len(r)))
        out.append(min(rows))
    return out


def cer(rows, k=0):
    n = sum(r[k + 1] for r in rows)
    return 100.0 * sum(r[k] for r in rows) / n if n else 0.0


def against(items, a, b, times=4000):
    """how much higher b's CER is than a's: the difference, and the interval that holds 95 % of the resampled ones"""
    groups = {}
    for i, x, y in zip(items, a, b):
        g = groups.setdefault(i.get("cap") or i["id"], [0, 0])
        g[0] += y[0] - x[0]
        g[1] += x[1]
    groups, rng, diffs = list(groups.values()), random.Random(1), []
    for _ in range(times):
        pick = rng.choices(groups, k=len(groups))
        diffs.append(100.0 * sum(g[0] for g in pick) / max(1, sum(g[1] for g in pick)))
    diffs.sort()
    return cer(b) - cer(a), diffs[int(0.025 * times)], diffs[int(0.975 * times)]


def false_text(items, names, texts):
    """the table for recordings without Morse"""
    minutes = sum(i.get("seconds", 0) for i in items) / 60
    print(f"{'':22s}{'symbols':>8s}{'a minute':>10s}{'files':>8s}")
    table = []
    for d, got in texts.items():
        said = []
        for i in items:
            t = got.get(i["id"], "")
            said.append(max((len(norm(x, False)) for x in t), default=0) if isinstance(t, list) else len(norm(t, False)))
        table.append((sum(said), sum(n > 0 for n in said), names[d]))
    for n, files, name in sorted(table):
        print(f"{name:22s}{n:8d}{n / minutes if minutes else 0:10.1f}{files:8d}")


def main():
    argv = sys.argv[1:]

    def opt(name, default):
        return argv[argv.index(name) + 1] if name in argv else default
    if not argv or argv[0].startswith("-"):
        sys.exit(__doc__)
    manifest = argv[0]
    decs = opt("--dec", os.path.join(ROOT, "build")).split(",")
    rivals = os.path.abspath(opt("--rivals", os.environ.get("VAIL_RIVALS", os.path.join(os.path.dirname(ROOT), "rivals"))))
    jobs = int(opt("--jobs", str(len(os.sched_getaffinity(0)))))
    redo = opt("--redo", "").split(",")
    show = int(opt("--show", "0"))
    by = opt("--by", "")
    items = load(manifest)
    if "--sample" in argv:
        n = int(opt("--sample", "0"))
        items = sorted(random.Random(1).sample(items, min(n, len(items))), key=lambda i: i["id"])
    store = manifest + ".d"
    os.makedirs(store, exist_ok=True)
    names = {d: (os.path.relpath(os.path.abspath(d), ROOT) if os.path.isdir(d) else d) for d in decs}
    if not any(i["text"].strip() for i in items):
        print(f"{os.path.basename(manifest)}: {len(items)} files, no Morse")
        return false_text(items, names, {d: transcripts(d, items, store, jobs, d in redo, rivals) for d in decs})
    rows = {}
    for d in decs:
        texts = transcripts(d, items, store, jobs, d in redo, rivals)
        rows[d] = score(items, texts)
        if show:
            worst = sorted(zip(items, rows[d]), key=lambda x: -x[1][0])[:show]
            for i, r in worst:
                print(f"{names[d]:16s} {r[0]:3d}/{r[1]:<3d} {i['id']}\n     ref {norm(i['text'])!r}\n     got "
                      f"{[norm(t) for t in texts[i['id']]] if isinstance(texts.get(i['id']), list) else norm(texts.get(i['id'], ''))!r}")
    total = sum(r[1] for r in rows[decs[0]])
    print(f"{os.path.basename(manifest)}: {len(items)} files, {total} symbols")
    print(f"{'':22s}{'CER':>8s}{'CER+sp':>8s}{'files':>8s}{'edits':>8s}")
    for d in sorted(decs, key=lambda d: cer(rows[d])):
        ok = 100.0 * sum(r[0] == 0 for r in rows[d]) / len(items)
        print(f"{names[d]:22s}{cer(rows[d]):7.2f}%{cer(rows[d], 2):7.2f}%{ok:7.1f}%{sum(r[0] for r in rows[d]):8d}")
    if "--test" in argv and len(decs) > 1:
        print(f"\nagainst {names[decs[0]]}: CER higher by (95 % of resampled recordings), files worse / better")
        for d in sorted(decs[1:], key=lambda d: cer(rows[d])):
            diff, lo, hi = against(items, rows[decs[0]], rows[d])
            worse = sum(y[0] > x[0] for x, y in zip(rows[decs[0]], rows[d]))
            better = sum(y[0] < x[0] for x, y in zip(rows[decs[0]], rows[d]))
            print(f"{names[d]:22s}{diff:+7.2f} ({lo:+.2f} .. {hi:+.2f}){worse:7d} /{better:4d}")
    if by:
        for key in by.split(","):
            vals = []
            for i in items:
                if i.get(key) not in vals:
                    vals.append(i.get(key))
            vals.sort(key=lambda v: (v is None, isinstance(v, str), v))
            print(f"\nCER by {key}")
            print(f"{'':22s}" + "".join(f"{str(v)[:9]:>10s}" for v in vals))
            print(f"{'symbols':22s}" + "".join(
                f"{sum(r[1] for i, r in zip(items, rows[decs[0]]) if i.get(key) == v):10d}" for v in vals))
            for d in decs:
                print(f"{names[d]:22s}" + "".join(
                    f"{cer([r for i, r in zip(items, rows[d]) if i.get(key) == v]):9.1f}%" for v in vals))


if __name__ == "__main__":
    main()
