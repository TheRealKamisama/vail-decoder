#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Everything versus.py has kept about the test halves, as one page and as tables (docs/versus.md).

  tools/versus_page.py SETS --eng BUILD --cli BUILD [--old BUILD] [--tables]

SETS is the directory of the manifests, with the transcripts that tools/versus.py keeps beside them; BUILD holds the
vail_decode or vail-cli whose transcripts count as vail's. No decoder is run here, but for vail-cli's lines on the home sets,
which the "one text" rule needs and which are kept too. Writes docs/versus.html from tools/versus_page.html, and with --tables
prints the Markdown tables of docs/versus.md.

The recordings shown on the page are not picked by hand: of each set eight at random (a fixed seed), and those where vail has the
most errors more than the best of the others. The one at the top is the recording at -8 dB whose error rates are the nearest to
what each decoder has at -8 dB on the whole."""
import ctypes
import json
import multiprocessing
import os
import random
import subprocess
import sys
import tempfile

import versus as V

ROOT = V.ROOT
OWN = [("syn-test", "Weak and disturbed", "synthetic"), ("qso-test", "Two stations taking turns", "qso"), ("field-test", "Off the air", "field"),
       ("paired", "Off the air, made worse", "paired"), ("telegram-test", "Real telegrams", "telegrams"), ("rf", "CWformer's radio test", "rf")]
HOME = [("home/picw-test", "picw's own", "picw"), ("home/morsedecode-test", "morsedecode's own", "morsedecode"),
        ("home/morseformer-test", "morseformer's own", "morseformer"), ("home/morse_rs-test", "morse_rs's own", "morse_rs"),
        ("home/cwformer-test", "cwformer's own", "cwformer"), ("home/cwformer_exact-test", "cwformer's, mended", "cwformer, exact")]
RIVALS = ["cwformer", "deepcw", "picw", "morse_rs", "morsedecode", "modern_cw", "modern_cw_classic", "morsedesk", "morsedec", "sherlock",
          "morseformer", "cw_decoder", "ggmorse", "deepfist", "fldigi", "fldigi_18", "x6x00", "cw4i", "manta", "csdr_skimmer", "multimon"]
NAMES = {"morsedec": "libmorsedec", "modern_cw_classic": "modern_cw, classic", "fldigi_18": "fldigi at 18 WPM", "old": "old vail"}
COND = {"hand": "hand keying", "fist": "an uneven hand", "qsb": "fading", "rx": "a receiver's filter", "qrm": "another station beside it", "qrn": "static crashes",
        "drift": "drifting pitch", "short": "a short call"}
SAMPLES = (800, 400, 300, 240, 200, 150, 120, 110, 100, 60)

LEV_C = """#include <stdlib.h>
int lev(const unsigned *a, int n, const unsigned *b, int m, int loose) {
    int *p = malloc(sizeof(int) * (m + 1)), *c = malloc(sizeof(int) * (m + 1)), *t, r;
    for (int j = 0; j <= m; j++) p[j] = loose ? 0 : j;
    for (int i = 1; i <= n; i++) {
        c[0] = i;
        for (int j = 1; j <= m; j++) {
            int v = p[j - 1] + (a[i - 1] != b[j - 1]);
            if (p[j] + 1 < v) v = p[j] + 1;
            if (c[j - 1] + 1 < v) v = c[j - 1] + 1;
            c[j] = v;
        }
        t = p; p = c; c = t;
    }
    r = p[m];
    if (loose) for (int j = 0; j < m; j++) if (p[j] < r) r = p[j];
    free(p); free(c);
    return r;
}
"""


def quick_lev():
    """versus.py's two edit distances in C, a hundred times as fast; without a compiler they stay as they are"""
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "lev.c"), "w") as f:
        f.write(LEV_C)
    try:
        subprocess.run([os.environ.get("CC", "cc").split()[0], "-O2", "-shared", "-fPIC", "-o", d + "/lev.so", d + "/lev.c"], check=True)
    except (OSError, subprocess.CalledProcessError):
        return
    lib, slow, rng = ctypes.CDLL(d + "/lev.so"), (V.lev, V.lev_free), random.Random(5)

    def call(loose):
        return lambda a, b: lib.lev(a.encode("utf-32-le"), len(a), b.encode("utf-32-le"), len(b), loose)
    for _ in range(300):
        a, b = ("".join(rng.choice("ABC \u0001") for _ in range(rng.randrange(30))) for _ in "ab")
        assert (slow[0](a, b), slow[1](a, b)) == (call(0)(a, b), call(1)(a, b))
    V.lev, V.lev_free = call(0), call(1)


def stored(sets, name, key):
    path = f"{sets}/{name}.jsonl.d/{key}.jsonl"
    return {r["id"]: r["text"] for r in map(json.loads, open(path, encoding="utf-8"))} if os.path.exists(path) else {}


def usable(items, texts):
    """the files a decoder has read: all, or one of versus.py's samples, which are the same for every decoder"""
    if all(i["id"] in texts for i in items):
        return items
    for n in SAMPLES:
        pick = sorted(random.Random(1).sample(items, min(n, len(items))), key=lambda i: i["id"])
        if all(i["id"] in texts for i in pick):
            return pick
    return None


CODE = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- "
                "...- .-- -..- -.-- --.. ----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----.".split()))


def lines_of(args):
    exe, wav = args
    out = subprocess.run([exe, "--json", "-t", "1", "-a", wav], capture_output=True).stdout.decode("utf-8", "replace")
    return [json.loads(x) for x in out.splitlines()]


def one_text(sets, name, items, cli):
    """the loudest Morse at each moment: of the lines with a score of 1 or more (of all, if there are none) the loudest first,
    without those of which more than 30 % is covered by the ones before"""
    path = f"{sets}/{name}.jsonl.d/{V.key_of(cli + ':a')}-lines.json"
    if not os.path.exists(path):
        with multiprocessing.Pool(4) as pool:
            got = pool.map(lines_of, [(os.path.join(cli, "vail-cli"), i["wav"]) for i in items], chunksize=4)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({i["id"]: g for i, g in zip(items, got)}, f)
    texts = {}
    for k, lines in json.load(open(path, encoding="utf-8")).items():
        for r in lines:
            units = sum(4 if c == " " else 2 + sum(4 if e == "-" else 2 for e in CODE.get(c, "-..-.")) for c in r["text"].upper())
            r["end"] = r["time"] + units * 1.2 / max(5, r["wpm"])
        out = []
        for r in sorted([r for r in lines if r["score"] >= 1] or lines, key=lambda r: -r["snr"]):
            if sum(max(0, min(r["end"], q["end"]) - max(r["time"], q["time"])) for q in out) <= 0.3 * (r["end"] - r["time"]):
                out.append(r)
        texts[k] = " ".join(r["text"] for r in sorted(out, key=lambda r: r["time"]))
    return texts


def nearest(item, got):
    """the text that was scored, in keyed symbols, and its edits"""
    best = None
    for h in (got or [""]) if isinstance(got, list) else [got]:
        r = V.score([item], {item["id"]: h})[0]
        if best is None or r < best[0]:
            best = (r, V.norm(h))
    return best[1], best[0][0]


def measure(args):
    """one set: what every decoder has on it, and vail against each"""
    (name, title, short), sets, eng, cli, old = args
    items, home = V.load(f"{sets}/{name}.jsonl"), name.startswith("home/")
    texts = {"vail": stored(sets, name, V.key_of(cli + ":a" if home else eng))}
    if home:
        texts["vail_one"] = one_text(sets, name, items, cli)
    if old:
        texts["old"] = stored(sets, name, V.key_of(old))
    texts.update((r, stored(sets, name, r)) for r in RIVALS)
    base = {v: V.score(items, texts[v]) for v in ("vail", "vail_one") if v in texts}
    at, dec = {i["id"]: n for n, i in enumerate(items)}, {}
    tuned = {}
    for d, t in texts.items():
        have = usable(items, t) if t else None
        if not have:
            continue
        rows = V.score(have, t)
        e = {"cer": V.cer(rows), "sp": V.cer(rows, 2), "ok": 100 * sum(r[0] == 0 for r in rows) / len(rows), "edits": sum(r[0] for r in rows), "n": len(have)}
        if len(have) < len(items):
            e["part"] = 1
        if not d.startswith("vail"):
            for v, keys in (("vail", ("d", "lo", "hi", "mine")), ("vail_one", ("d1", "lo1", "hi1", "mine1"))):
                if v in base:
                    mine = [base[v][at[i["id"]]] for i in have]
                    e.update(zip(keys, V.against(have, mine, rows) + (V.cer(mine),)))
                    if v == "vail":
                        e["w"], e["l"] = sum(a[0] < b[0] for a, b in zip(mine, rows)), sum(a[0] > b[0] for a, b in zip(mine, rows))
        for key in ("snr", "cond") if name == "syn-test" else ():
            e[key] = {str(v): V.cer([r for i, r in zip(have, rows) if i[key] == v]) for v in dict.fromkeys(i[key] for i in items)}
        dec[d] = e
    if name.endswith("-test"):                                     # what has only read the half that vail was tuned on
        dev = V.load(f"{sets}/{name[:-5]}-dev.jsonl")
        for d in RIVALS:
            t = {} if d in dec else stored(sets, name[:-5] + "-dev", d)
            have = usable(dev, t) if t else None
            if have:
                rows = V.score(have, t)
                tuned[d] = {"cer": V.cer(rows), "sp": V.cer(rows, 2), "ok": 100 * sum(r[0] == 0 for r in rows) / len(rows)}
    entry = {"id": name.split("/")[-1].replace("-test", "") + ("_home" if home else ""), "title": title, "short": short, "home": int(home),
             "files": len(items), "symbols": sum(r[1] for r in base["vail"]), "dec": dec, "dev": tuned}
    print(f"{name}: {len(dec)} decoders", file=sys.stderr, flush=True)
    return entry, (items, texts, base["vail"])


def false_text(sets, eng, cli, old):
    items, out = V.load(f"{sets}/nomorse.jsonl"), {}
    for d, key in [("vail-cli", V.key_of(cli)), ("vail_decode", V.key_of(eng))] + ([("old vail_decode", V.key_of(old))] if old else []) + [(r, r) for r in RIVALS]:
        texts = stored(sets, "nomorse", key)
        if texts:
            said = [max((len(V.norm(x, False)) for x in (t if isinstance(t, list) else [t])), default=0) for t in (texts.get(i["id"], "") for i in items)]
            out[d] = [sum(said), sum(n > 0 for n in said)]
    return {"files": len(items), "minutes": sum(i["seconds"] for i in items) / 60, "dec": out}


def examples(results, kept):
    rng, out = random.Random(1838), []
    for s, (name, (items, texts, mine)) in zip(results, kept.items()):
        decs = [d for d in texts if d in s["dec"]]
        full = [d for d in decs if not d.startswith(("vail", "old")) and "part" not in s["dec"][d]]
        best = [min(r[0] for r in rows) for rows in zip(*(V.score(items, texts[d]) for d in full))]
        pick = {n: "random" for n in rng.sample(range(len(items)), min(8, len(items)))}
        for n in sorted(range(len(items)), key=lambda n: best[n] - mine[n][0])[:4]:
            if mine[n][0] > best[n]:
                pick.setdefault(n, "worst")
        for n, why in sorted(pick.items(), key=lambda p: (p[1], p[0])):
            i, got = items[n], {}
            for d in decs:
                if i["id"] in texts[d]:
                    got[d] = nearest(i, texts[d][i["id"]])
            out.append({"set": s["id"], "id": i["id"], "why": why, "ref": V.norm(i["text"]), "loose": int(bool(i.get("free"))), "got": got,
                        "about": " · ".join(str(x) for x in (COND.get(i.get("cond"), i.get("cond")), "%s dB" % i["snr"] if name == "syn-test" else i.get("snr") and i["snr"] + " dB",
                                                              i.get("wpm") and "%s WPM" % i["wpm"]) if x)})
    # the recording at the top of the page
    items, texts, _ = kept["syn-test"]
    table = results[0]["dec"]
    decs = [d for d in table if "part" not in table[d] and d in texts]
    at8 = [i for i in items if i["snr"] == -8 and 28 <= len(V.norm(i["text"])) <= 46]

    def far(i):
        return sum(abs(100 * r[0] / r[1] - table[d]["snr"]["-8"]) for d in decs for r in V.score([i], texts[d]))
    top = min(at8, key=far)
    return out, {"id": top["id"], "ref": V.norm(top["text"]), "about": f"{COND.get(top['cond'], top['cond'])}, {top['wpm']:.0f} WPM", "got": {d: nearest(top, texts[d][top["id"]]) for d in decs}}


def tables(results, false):
    def cell(e, best):
        return "–" if e is None else ("**%.2f**" if best else "%.2f") % e["cer"] + ("\\*" if "part" in e else "")
    for home in (0, 1):
        sets = [s for s in results if s["home"] == home]
        rows = [("**vail**" + (", nearest text" if home else ""), "vail")] + ([("**vail**, one text", "vail_one")] if home else []) + [(NAMES.get(d, d), d) for d in ["old"] + RIVALS]
        low = [min(round(e["cer"], 2) for e in s["dec"].values()) for s in sets]
        print("| | " + " | ".join(s["short"] for s in sets) + " |\n| --- |" + " ---: |" * len(sets))
        for label, d in rows:
            es = [s["dec"].get(d) for s in sets]
            if any(es):
                print(f"| {label} | " + " | ".join(cell(e, e and round(e["cer"], 2) == m) for e, m in zip(es, low)) + " |")
        print()
    print("| Decoder | " + " | ".join(s["short"] for s in results) + " |\n| --- |" + " ---: |" * len(results))
    for d in RIVALS:
        es = [s["dec"].get(d) for s in results]
        print(f"| {NAMES.get(d, d)} | " + " | ".join("–" if e is None else "%d : %d" % (e["w"], e["l"]) for e in es) + " |")
    print("\n| | Symbols | A minute | Recordings |\n| --- | ---: | ---: | ---: |")
    for d, (n, files) in sorted(false["dec"].items(), key=lambda x: x[1]):
        print("| %s | %d | %.1f | %d |" % (NAMES.get(d, d), n, n / false["minutes"], files))


def about():
    """the table "The decoders" of docs/versus.md: name, source, what it says of itself"""
    text = open(os.path.join(ROOT, "docs", "versus.md"), encoding="utf-8").read().split("## The decoders", 1)[1].split("\nNot run", 1)[0]
    return [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("| ")][2:]


def short(x):
    """numbers as short as they are shown"""
    if isinstance(x, float):
        return round(x, 3)
    if isinstance(x, dict):
        return {k: short(v) for k, v in x.items()}
    return [short(v) for v in x] if isinstance(x, (list, tuple)) else x


def main():
    argv = sys.argv[1:]

    def opt(name):
        return argv[argv.index(name) + 1].rstrip("/") if name in argv else None
    if not argv or not opt("--eng") or not opt("--cli"):
        sys.exit(__doc__)
    sets, eng, cli, old = argv[0].rstrip("/"), opt("--eng"), opt("--cli"), opt("--old")
    quick_lev()
    for name, _, _ in HOME:                                        # what is not kept yet, before the workers start
        one_text(sets, name, V.load(f"{sets}/{name}.jsonl"), cli)
    with multiprocessing.get_context("fork").Pool(4) as pool:      # forked, so that the workers have the quick distances too
        got = pool.map(measure, [(s, sets, eng, cli, old) for s in OWN + HOME], chunksize=1)
    results, kept = [g[0] for g in got], {s[0]: g[1] for s, g in zip(OWN + HOME, got)}
    false = false_text(sets, eng, cli, old)
    if "--tables" in argv:
        tables(results, false)
    shown, top = examples(results, kept)
    data = json.dumps(short({"sets": results, "false": false, "examples": shown, "top": top, "names": NAMES, "about": about(), "rivals": RIVALS}), ensure_ascii=True,
                      separators=(",", ":")).replace("<", "\\u003c")
    page = open(os.path.join(ROOT, "tools", "versus_page.html"), encoding="utf-8").read()
    with open(os.path.join(ROOT, "docs", "versus.html"), "w", encoding="utf-8") as f:
        f.write(page.replace("/*DATA*/null", data, 1))
    print(f"docs/versus.html: {len(page) + len(data)} bytes, {len(shown)} recordings", file=sys.stderr)


if __name__ == "__main__":
    main()
