#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Everything versus.py has kept about the test halves, as one page and as tables (docs/versus.md).

  tools/versus_page.py SETS --eng BUILD --cli BUILD [--old BUILD] [--more RUN] [--tables]
  tools/versus_page.py --again            # a new template or new runs of CW Skimmer: the rest of the data stays as it is in the page

SETS is the directory of the manifests, with the transcripts that tools/versus.py keeps beside them; BUILD holds the
vail_decode or vail-cli whose transcripts count as vail's. RUN is a second run of the same files: its answers count where SETS has
none, as JSON Lines {set, decoder, id, result: {text}} in RUN/incoming/*.jsonl.gz, of vail-cli with its lines instead of a text
(cli, and cli_all with --all), and RUN/*/channels.json has the scores of morse_rs with all its channels, whose texts it did not
keep. No decoder is run here, but for vail-cli's lines on the home sets, which are kept too. Writes docs/versus.html from
tools/versus_page.html, and with --tables prints the Markdown tables of docs/versus.md and of the README.

vail is scored in two ways. In the first, "vail picks", it gives one text and nobody helps it: on its own sets the text of the signal
that vail_decode chose, on the home sets one_text() below. In the second, "you pick", the text nearest the reference counts, as when
somebody reads the list of a skimmer and picks the station: on the home sets the nearest of vail-cli's; on its own sets there is only
the text of the first. In the data they are called vail_one and vail.

CW Skimmer has a section of its own, because it read a changed copy of one set only: skimmer() scores its two runs from the
transcripts in docs/ (docs/cw-skimmer.md, docs/cw-skimmer-static.md).

The recordings shown on the page are not picked by hand: of each set eight at random (a fixed seed), and those where vail has the
most errors more than the best of the others. The one at the top is the recording at -8 dB whose error rates are the nearest to
what each decoder has at -8 dB on the whole."""
import ctypes
import glob
import gzip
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
RIVALS = ["cwformer", "deepcw", "picw", "morse_rs", "morse_rs_all", "morsedecode", "modern_cw", "modern_cw_classic", "morsedesk", "morsedec", "sherlock",
          "morseformer", "cw_decoder", "ggmorse", "deepfist", "fldigi", "fldigi_18", "x6x00", "cw4i", "manta", "csdr_skimmer", "multimon"]
NAMES = {"morsedec": "libmorsedec", "modern_cw_classic": "modern_cw, classic", "fldigi_18": "fldigi at 18 WPM", "old": "old vail",
         "morse_rs_all": "morse_rs, all channels"}
COND = {"hand": "hand keying", "fist": "an uneven hand", "qsb": "fading", "rx": "a receiver's filter", "qrm": "another station beside it", "qrn": "static crashes",
        "drift": "drifting pitch", "short": "a short call"}
SAMPLES = (800, 400, 300, 240, 200, 150, 120, 110, 100, 60)
EXACT = "cwformer_exact_home"                  # the set that is there twice, and counts once
# vail as one program on every set, for the tables alone: vail picks, you pick, what it is
ALONE = [("engine", None, "`vail_decode`"), ("all_one", "all", "`vail-cli --all`"), ("cli_one", "cli", "`vail-cli` with its normal filter")]
APART = [d for one, near, _ in ALONE for d in (one, near) if d]
KIND = {"noise": "noise", "qrm": "another station"}                              # what was added to a clip of paired, if not this: speed or timing
MORE, COUNTS = {}, {}                          # of the second run: {(set, decoder): {id: text}}, {set: {id: score}} of morse_rs_all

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


def second_run(folder):
    for path in sorted(glob.glob(f"{folder}/incoming/*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for r in map(json.loads, f):
                if "text" in r["result"] or "lines" in r["result"]:
                    MORE.setdefault((r["set"], r["decoder"]), {})[r["id"]] = r["result"].get("text", r["result"].get("lines"))
    for name in {s for s, d in MORE if d == "fldigi"}:             # of its four texts the first is that at 18 WPM
        MORE[name, "fldigi_18"] = {k: t[0] for k, t in MORE[name, "fldigi"].items()}
    for path in glob.glob(f"{folder}/*/channels.json"):
        with open(path, encoding="utf-8") as f:
            for r in json.load(f):
                COUNTS.setdefault(r["name"], {})[r["id"]] = tuple(r["stats"]["morse_rs"])


def stored(sets, name, key, items, dec=None):
    """{id: text}: what is kept in SETS, and for the rest the second run's answers"""
    lines, more = V.records(f"{sets}/{name}.jsonl.d/{key}.jsonl"), MORE.get((name, dec), {})
    out = {i["id"]: lines[i["id"]]["text"] for i in items if V.fits(lines.get(i["id"]), i)}
    out.update((i["id"], more[i["id"]]) for i in items if i["id"] in more and i["id"] not in out)
    return out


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


def one_text(lines):
    """the loudest Morse at each moment: of vail-cli's lines with a score of 1 or more (of all, if there are none) the loudest first,
    without those of which more than 30 % is covered by the ones before"""
    ends, out = {}, []
    for n, r in enumerate(lines):
        units = sum(4 if c == " " else 2 + sum(4 if e == "-" else 2 for e in CODE.get(c, "-..-.")) for c in r["text"].upper())
        ends[n] = r["time"] + units * 1.2 / max(5, r["wpm"])
    for n in sorted([n for n, r in enumerate(lines) if r["score"] >= 1] or ends, key=lambda n: -lines[n]["snr"]):
        start, end = lines[n]["time"], ends[n]
        if sum(max(0, min(end, ends[m]) - max(start, lines[m]["time"])) for m in out) <= 0.3 * (end - start):
            out.append(n)
    return " ".join(lines[n]["text"] for n in sorted(out, key=lambda n: lines[n]["time"]))


def lines_of(sets, name, items, cli):
    """{id: vail-cli's lines with --all}"""
    store, old = f"{sets}/{name}.jsonl.d", {}
    path = f"{store}/{V.key_of(cli + ':a')}-lines.json"            # how they were kept before 27 December 2026
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = {k: {"id": k, "text": lines} for k, lines in json.load(f).items()}
    return V.transcripts(cli + ":a", items, store, run=V.run_lines, name="-lines", have=old)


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
    texts = {"vail": stored(sets, name, V.key_of(cli + ":a" if home else eng), items)}
    if home:
        texts["vail_one"] = {k: one_text(lines) for k, lines in lines_of(sets, name, items, cli).items()}
    texts["engine"] = stored(sets, name, V.key_of(eng), items)
    for d, lines in (("all", MORE.get((name, "cli_all"), {})), ("cli", MORE.get((name, "cli"), {}))):
        texts[d], texts[d + "_one"] = ({k: f(x) for k, x in lines.items()} for f in (V.joined, one_text))
    texts["old"] = stored(sets, name, V.key_of(old), items, "old") if old else {}
    texts.update((r, stored(sets, name, r, items, r)) for r in RIVALS)
    scored = {}
    for d, t in texts.items():
        have = usable(items, t) if t else None
        if have:
            scored[d] = have, V.score(have, t)
    if "morse_rs_all" not in scored and all(i["id"] in COUNTS.get(name, {}) for i in items):
        scored["morse_rs_all"] = items, [COUNTS[name][i["id"]] for i in items]
    base = {v: scored[v][1] for v in ("vail", "vail_one") if v in scored}
    at, dec, tuned, alone = {i["id"]: n for n, i in enumerate(items)}, {}, {}, None
    if name in ("field-test", "paired"):                           # what has nothing to do with the half that vail was tuned on
        dev = V.load(f"{sets}/field-dev.jsonl")
        ids, groups = {i["id"] for i in dev}, {i["group"] for i in dev}
        alone = {i["id"] for i in items if i["parent"] not in ids} if name == "paired" else {i["id"] for i in items if i["group"] not in groups}
    if name == "paired":
        items = [{**i, "kind": KIND.get(i["cond"].split("-")[0], "speed or timing")} for i in items]
        scored = {d: ([items[at[i["id"]]] for i in have], rows) for d, (have, rows) in scored.items()}
    for d, (have, rows) in scored.items():
        assert sum(r[1] for r in rows) == sum(base["vail"][at[i["id"]]][1] for i in have), (name, d)
        e = {"cer": V.cer(rows), "sp": V.cer(rows, 2), "ok": 100 * sum(r[0] == 0 for r in rows) / len(rows), "edits": sum(r[0] for r in rows), "n": len(have)}
        if len(have) < len(items):
            e["part"] = 1
        if alone:
            e["alone"] = V.cer([r for i, r in zip(have, rows) if i["id"] in alone])
        for v, one in (("vail", ""), ("vail_one", "1")):           # d, lo and hi: how much more it has than vail; w: files where vail is better, l: worse
            if d in RIVALS and v in base:
                mine = [base[v][at[i["id"]]] for i in have]
                w, l = sum(a[0] < b[0] for a, b in zip(mine, rows)), sum(a[0] > b[0] for a, b in zip(mine, rows))
                e.update(zip((k + one for k in ("d", "lo", "hi", "mine", "w", "l")), V.against(have, mine, rows) + (V.cer(mine), w, l)))
        for key in ("snr", "cond") if name == "syn-test" else ("kind",) if name == "paired" else ():
            e[key] = {str(v): V.cer([r for i, r in zip(have, rows) if i[key] == v]) for v in dict.fromkeys(i[key] for i in items)}
        dec[d] = e
    if name.endswith("-test"):                                     # what has only read the half that vail was tuned on
        dev = V.load(f"{sets}/{name[:-5]}-dev.jsonl")
        for d in RIVALS:
            t = {} if d in dec else stored(sets, name[:-5] + "-dev", d, dev)
            have = usable(dev, t) if t else None
            if have:
                rows = V.score(have, t)
                tuned[d] = {"cer": V.cer(rows), "sp": V.cer(rows, 2), "ok": 100 * sum(r[0] == 0 for r in rows) / len(rows)}
    entry = {"id": name.split("/")[-1].replace("-test", "") + ("_home" if home else ""), "title": title, "short": short, "home": int(home),
             "files": len(items), "symbols": sum(r[1] for r in base["vail"]), "dec": dec, "dev": tuned, "alone": alone and len(alone)}
    print(f"{name}: {len(dec)} decoders", file=sys.stderr, flush=True)
    for d in APART:
        texts.pop(d, None)
    return entry, (items, texts, base.get("vail_one", base["vail"]))


def false_text(sets, eng, cli, old):
    items, out = V.load(f"{sets}/nomorse.jsonl"), {}
    for d, key in [("vail-cli", V.key_of(cli)), ("vail_decode", V.key_of(eng))] + ([("old vail_decode", V.key_of(old))] if old else []) + [(r, r) for r in RIVALS]:
        texts = stored(sets, "nomorse", key, items, d)
        if texts:
            said = [max((len(V.norm(x, False)) for x in (t if isinstance(t, list) else [t])), default=0) for t in (texts.get(i["id"], "") for i in items)]
            out[d] = [sum(said), sum(n > 0 for n in said)]
    return {"files": len(items), "minutes": sum(i["seconds"] for i in items) / 60, "dec": out}


def examples(results, kept):
    rng, out = random.Random(1838), []
    for s, (name, (items, texts, mine)) in zip(results, kept.items()):
        decs = [d for d in texts if d in s["dec"]]
        full = [d for d in decs if d in RIVALS and "part" not in s["dec"][d]]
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
                        "about": " · ".join(str(x) for x in (COND.get(i.get("cond"), i.get("cond")), "%s dB" % i["snr"] if name == "syn-test" else i.get("snr") and i["snr"] + " dB in 250 Hz",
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


def entry(s, d):
    """what a decoder has on a set; vail_one is vail where it gave only one text"""
    return s["dec"].get("vail" if d == "vail_one" and not s["home"] else d)


def average(results, d, key="cer"):
    """over the eleven sets, or None if one is missing"""
    es = [entry(s, d) for s in results if s["id"] != EXACT]
    return sum(e[key] for e in es) / len(es) if all(es) else None


def closest(s, one):
    """(clearly behind vail, how much more it has, from, to, name) of the rival that comes closest: if there are any that are not
    clearly behind, the closest of those, so that a win is one against every rival"""
    k = "1" if one and s["home"] else ""
    return min((e["lo" + k] > 0, e["d" + k], e["lo" + k], e["hi" + k], d) for d, e in s["dec"].items() if d in RIVALS)


def verdict(s, one):
    clear, _, _, hi, _ = closest(s, one)
    return "ahead" if clear else "behind" if hi < 0 else "level"


def tables(results, false):
    def cell(x, best=False, digits=2):
        return "–" if x is None else ("**%s**" if best else "%s") % ("%.*f" % (digits + (digits == 1 and x < 0.095), x))

    def row(*cells):
        print("| " + " | ".join(cells) + " |")

    def head(*names):
        row(*names)
        row("---", *["---:"] * (len(names) - 1))
    signed, called = (lambda x: ("%+.2f" % x).replace("-", "−")), (lambda d: NAMES.get(d, d))
    eleven = [s for s in results if s["id"] != EXACT]
    print("README: errors per 100 characters\n")
    five = ["cwformer", "deepcw", "picw", "morse_rs", "morsedecode"]
    rest = [r for r in RIVALS if r.removesuffix("_all") not in five]

    def better(s, d):                                              # morse_rs with all its channels, where that was run
        return min(s["dec"][x]["cer"] for x in (d, d + "_all") if x in s["dec"])
    head("Test set", "vail picks by itself", "you pick the station", *five, "best of the rest")
    for s in eleven:
        one, others = entry(s, "vail_one")["cer"], [better(s, d) for d in five]
        last = min((s["dec"][r]["cer"], r) for r in rest if r in s["dec"])
        low = min([one, last[0]] + others)
        row(s["title"], cell(one, one == low, 1), cell(entry(s, "vail")["cer"], False, 1), *(cell(x, x == low, 1) for x in others),
            called(last[1]) + " " + cell(last[0], last[0] == low, 1))
    others = [sum(better(s, d) for s in eleven) / 11 for d in five]
    last = min((average(results, r), r) for r in rest if average(results, r) is not None)
    row("**average**", cell(average(results, "vail_one"), True, 1), cell(average(results, "vail"), False, 1), *(cell(x, False, 1) for x in others), called(last[1]) + " " + cell(last[0], False, 1))

    print("\nAverage\n")
    head("Decoder", "Errors per 100", "with word spaces")
    whole = [(average(results, d), average(results, d, "sp"), d) for d in ["vail_one", "vail", "old"] + RIVALS if average(results, d) is not None]
    label = {"vail_one": "**vail picks by itself**", "vail": "**vail, you pick the station**"}
    for a, sp, d in sorted(whole):
        row(label.get(d, called(d)), cell(a, d in label), cell(sp, d in label))
    print("\nOne program\n")
    head("vail on the eleven sets", "vail picks by itself", "you pick the station")
    row("as in the other tables", cell(average(results, "vail_one")), cell(average(results, "vail")))
    for one, near, text in ALONE:
        row(text + " on all of them", cell(average(results, one)), cell(near and average(results, near)))
    for home in (0, 1):
        sets = [s for s in results if s["home"] == home]
        rows = [("**vail** picks by itself", "vail_one"), ("**vail**, you pick the station", "vail"), ("`vail_decode`", "engine")] if home else \
            [("**vail**", "vail"), ("`vail-cli --all`, it picks", "all_one"), ("`vail-cli --all`, you pick", "all")]
        rows += [("`vail-cli`, it picks", "cli_one"), ("`vail-cli`, you pick", "cli")] + [(called(d), d) for d in ["old"] + RIVALS]
        low = [min(round(entry(s, d)["cer"], 2) for d in ["vail_one"] + RIVALS if entry(s, d)) for s in sets]
        print("\nResults\n")
        head("", *(s["short"] for s in sets))
        for text, d in rows:
            es = [s["dec"].get(d) for s in sets]
            if any(es):
                row(text, *(cell(e and e["cer"], bool(e) and round(e["cer"], 2) <= m) + ("\\*" if e and "part" in e else "") for e, m in zip(es, low)))
    print("\nHow sure\n")
    head("Set", "vail", "Closest rival", "It has more by (95 %)", "vail is")
    for s in results:
        for one in (1, 0) if s["home"] else (1,):
            _, d, lo, hi, r = closest(s, one)
            row(s["short"] + ((", vail picks" if one else ", you pick") if s["home"] else ""), cell(entry(s, "vail_one" if one else "vail")["cer"]),
                f"{called(r)}, {s['dec'][r]['cer']:.2f}", f"{signed(d)} ({signed(lo)} … {signed(hi)})", verdict(s, one))
    for one in (1, 0):
        said = [verdict(s, one) for s in eleven]
        lowest = sum(entry(s, "vail_one" if one else "vail")["cer"] < min(e["cer"] for d, e in s["dec"].items() if d in RIVALS) for s in eleven)
        print(("vail picks" if one else "you pick") + ": " + ", ".join(f"{v} on {said.count(v)}" for v in ("ahead", "level", "behind")) + f"; the lowest on {lowest} of {len(eleven)}")
    for s in results:
        if s["alone"]:
            print(f"\n{s['short']}, the {s['alone']} files that have nothing to do with the tuning half: " +
                  ", ".join("%s %.2f" % (called(d), x) for x, d in sorted((e["alone"], d) for d, e in s["dec"].items() if d == "vail" or d in RIVALS)[:6]))
    print("\nFile by file\n")
    head("Decoder", *(s["short"] for s in results))
    for d in RIVALS:
        row(called(d), *("–" if d not in s["dec"] else "%d : %d" % tuple(s["dec"][d][k + ("1" if s["home"] else "")] for k in "wl") for s in results))
    print("\nWord spaces\n")
    head("", *(s["short"] for s in results))
    for text, d in (("**vail** picks by itself", "vail_one"), ("**vail**, you pick the station", "vail")):
        row(text, *(cell(entry(s, d)["sp"]) for s in results))
    row("best of the others", *("%s %.2f" % (called(r), x) for x, r in (min((e["sp"], d) for d, e in s["dec"].items() if d in RIVALS) for s in results)))
    syn = results[0]["dec"]
    print("\nBy SNR\n")
    head("SNR, dB", *(v.replace("-", "−") for v in syn["vail"]["snr"]))
    for d in ["vail", "old"] + sorted((r for r in RIVALS if r in syn), key=lambda r: syn[r]["cer"]):
        if d in syn:
            row("**vail**" if d == "vail" else called(d), *("%.1f" % x for x in syn[d]["snr"].values()))
    print("\nBy what was added\n")
    paired = next(s for s in results if s["id"] == "paired")["dec"]
    head("", *paired["vail"]["kind"])
    for d in ["vail"] + sorted((r for r in RIVALS if r in paired), key=lambda r: paired[r]["cer"]):
        row("**vail**" if d == "vail" else called(d), *(cell(x) for x in paired[d]["kind"].values()))
    print("\nFalse text\n")
    head("", "Symbols", "A minute", "Recordings")
    for d, (n, files) in sorted(false["dec"].items(), key=lambda x: x[1]):
        row(called(d), str(n), "%.1f" % (n / false["minutes"]), str(files))


def skimmer():
    """the two runs of CW Skimmer on the synthetic test half, each with vail on the very audio that CW Skimmer heard"""
    out = []
    for name, pad in (("synthetic", "silence"), ("static", "static")):
        items = list(V.records(os.path.join(ROOT, "docs", f"cw-skimmer-{name}.jsonl")).values())
        rows = {d: V.score(items, {i["id"]: i[d] for i in items}) for d in ("skimmer", "control", "vail")}
        w, l = (sum(f(a[0], b[0]) for a, b in zip(rows["control"], rows["skimmer"])) for f in (int.__lt__, int.__gt__))
        run = {"pad": pad, "n": len(items), "w": w, "l": l, "gap": V.against(items, rows["control"], rows["skimmer"]), "dec": {}}
        for d, r in rows.items():
            run["dec"][d] = {"cer": V.cer(r), "edits": sum(x[0] for x in r), "empty": sum(not i[d] for i in items),
                             "snr": {str(v): V.cer([x for i, x in zip(items, r) if i["snr"] == v]) for v in dict.fromkeys(i["snr"] for i in items)}}
        out.append(run)
    return out


def about():
    """the table "The decoders" of docs/versus.md: name, by whom, source, licence, what it says of itself"""
    text = open(os.path.join(ROOT, "docs", "versus.md"), encoding="utf-8").read().split("## The decoders", 1)[1].split("\nNot run", 1)[0]
    return [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("| ")][2:]


def short(x):
    """numbers as short as they are shown"""
    if isinstance(x, float):
        return round(x, 3)
    if isinstance(x, dict):
        return {k: short(v) for k, v in x.items()}
    return [short(v) for v in x] if isinstance(x, (list, tuple)) else x


def write(data):
    data = json.dumps(short(data), ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    page = open(os.path.join(ROOT, "tools", "versus_page.html"), encoding="utf-8").read()
    with open(os.path.join(ROOT, "docs", "versus.html"), "w", encoding="utf-8") as f:
        f.write(page.replace("/*DATA*/null", data, 1))
    print(f"docs/versus.html: {len(page) + len(data)} bytes, {len(json.loads(data)['examples'])} recordings", file=sys.stderr)


def again():
    page = open(os.path.join(ROOT, "docs", "versus.html"), encoding="utf-8").read()
    data = json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])
    write({**data, "skimmer": skimmer()})


def main():
    argv = sys.argv[1:]
    if argv == ["--again"]:
        return again()

    def opt(name):
        return argv[argv.index(name) + 1].rstrip("/") if name in argv else None
    if not argv or not opt("--eng") or not opt("--cli"):
        sys.exit(__doc__)
    sets, eng, cli, old = argv[0].rstrip("/"), opt("--eng"), opt("--cli"), opt("--old")
    quick_lev()
    if opt("--more"):
        second_run(opt("--more"))
    for name, _, _ in HOME:                                        # what is not kept yet, before the workers start
        lines_of(sets, name, V.load(f"{sets}/{name}.jsonl"), cli)
    with multiprocessing.get_context("fork").Pool(4) as pool:      # forked, so that the workers have the quick distances too
        got = pool.map(measure, [(s, sets, eng, cli, old) for s in OWN + HOME], chunksize=1)
    results, kept = [g[0] for g in got], {s[0]: g[1] for s, g in zip(OWN + HOME, got)}
    false = false_text(sets, eng, cli, old)
    if "--tables" in argv:
        tables(results, false)
    for s in results:
        for d in APART:
            s["dec"].pop(d, None)
    shown, top = examples(results, kept)
    write({"sets": results, "false": false, "examples": shown, "top": top, "names": NAMES, "about": about(), "rivals": RIVALS, "skimmer": skimmer()})


if __name__ == "__main__":
    main()
