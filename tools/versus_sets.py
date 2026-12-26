#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes test sets for tools/versus.py (docs/versus.md).

  tools/versus_sets.py syn DIR [--cwgen build/cwgen]      DIR/syn-dev.jsonl and DIR/syn-test.jsonl, with their audio
  tools/versus_sets.py qso DIR [--cwgen build/cwgen]      DIR/qso-dev.jsonl and DIR/qso-test.jsonl: two stations taking turns
  tools/versus_sets.py field CORPUS DIR                   the on-air clips of MorseDecode's benchmarks/cw: field-dev, field-test
  tools/versus_sets.py paired CORPUS DIR                  its paired synthetic derivatives: paired.jsonl
  tools/versus_sets.py telegrams AUDIO DIR                the recordings of tools/telegrams.py: telegram-dev, telegram-test
  tools/versus_sets.py rf CWFORMER AUDIO DIR              the radio recordings of CWformer's locked test: rf.jsonl
  tools/versus_sets.py nomorse AUDIO DIR                  the first 120 s of recordings without Morse: nomorse.jsonl

syn is made by cwgen: nine conditions x SNR, with speed (14 to 36 WPM), pitch (550 to 800 Hz) and text drawn for each file.
SNR is key-down power over the noise power in 2500 Hz. The dev and test halves share no seed, sentence, name or place. qso is made from
cwgen's keying too: four overs, two of each station, 0.3 to 2 s apart, one station 0 to 30 dB weaker than the other and up to
20 Hz beside it, each at its own speed; the weaker one is at -4 to 6 dB, and the text is that of all overs. Both are made anew
each time, always the same.

field is split by capture, so that no recording is in both halves. That is not quite the split of the corpus: it puts the eight
captures of 29 November 2026 in one group, as they are of one day and contest, and here three of them are in dev and five in test.
The key group has its groups, and the intervals of versus.py go by them. paired is made from 43 of the field clips, those with
the ids in the key parent, 18 of them from field-dev; cap is the capture that the parent is from. The key snr of both is the
corpus's own measure, in 250 Hz and not in 2500 Hz.

The telegrams' halves are every other line of telegrams.tsv; their text is scored with free ends, as what was sent before and
after it is not known. rf is cut from the audio that CWformer's own benchmark makes of three public I/Q recordings
(benchmarks/local-carriers/rf-protocol.md in its repository); each of the three is a group. The WAVs for nomorse are named
not-ID.wav, by their Freesound numbers (docs/engine-confidence.md)."""
import array
import json
import math
import os
import random
import subprocess
import sys
import wave
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SENTENCES = """THE FERRY LEAVES THE HARBOUR AT NOON UNLESS THE FOG COMES BACK
SHE KEPT THE LETTERS IN A TIN BOX UNDER THE STAIRS
OUR NEIGHBOUR REPAIRS CLOCKS AND SELLS HONEY AT THE MARKET
THREE GEESE CROSSED THE FIELD BEFORE THE TRAIN ARRIVED
NOBODY EXPECTED THE BRIDGE TO CLOSE FOR A WHOLE MONTH
THE BAKER OPENED LATE BECAUSE HIS OVEN WOULD NOT LIGHT
WE PAINTED THE BOAT GREEN AND NAMED IT AFTER GRANDMOTHER
A QUIET STREET BEHIND THE MUSEUM HAS THE BEST COFFEE
THEIR COUSIN PLAYS THE CELLO IN A SMALL ORCHESTRA
THE MAP SHOWED A PATH THAT NO LONGER EXISTS
PLEASE BRING BOTH KEYS AND THE BLUE FOLDER TOMORROW
IT TOOK SEVEN PEOPLE TO CARRY THE PIANO UPSTAIRS
THE LIBRARY LENDS TOOLS AS WELL AS BOOKS NOW
HE FORGOT HIS UMBRELLA ON THE BUS TWICE THIS WEEK
FROZEN PIPES KEPT THE SCHOOL SHUT UNTIL WEDNESDAY
THE COOK ADDED LEMON AND A PINCH OF PEPPER
JUNE BROUGHT HEAVY RAIN AND VERY FEW STRAWBERRIES
AN OLD MILL STANDS WHERE THE TWO RIVERS MEET
THE PILOT ASKED FOR A LOWER ALTITUDE OVER THE LAKE
MOST OF THE ORCHARD WAS PLANTED BY MY UNCLE""".split("\n")
LAST_SENTENCES = SENTENCES[1::2] + """THE CARPENTER MEASURED TWICE AND STILL CUT IT SHORT
GRANDFATHER GREW PEARS ALONG THE SOUTH WALL
THEY FOUND A FOSSIL UNDER THE KITCHEN FLOOR
EVERY WINTER THE LAKE FREEZES FROM THE EAST SIDE
MY SISTER REPAIRS ACCORDIONS IN A CONVERTED GARAGE
THE SIGN SAID CLOSED BUT THE DOOR WAS OPEN
A HERON STOOD IN THE SHALLOW WATER ALL AFTERNOON
THE ORCHESTRA TUNED WHILE THE HALL FILLED SLOWLY
BUY FLOUR YEAST AND TWO DOZEN EGGS PLEASE
HER NOVEL BEGINS ON A FERRY NEAR ICELAND""".split("\n")
NAMES = "ERIK LENA OTTO RUTH HUGO VERA EMIL NORA KARL INGE FINN ELSA ROLF GRETA SVEN DORA".split()
PLACES = "BERGEN GENT TURKU GRAZ BREMEN CARDIFF NANTES TRIESTE GDANSK MALMO PORTO TAMPA RENO TULSA OMAHA BOISE".split()
PREFIX = ("K W N AA KB WA VE G M DL F ON PA OZ SM LA OH SP OK OM HA LZ S5 9A YU I IK EA CT HB9 UA UR JA JH VK ZL PY LU".split())
RIGS = "IC7300 K3 KX2 FT817 TS590 G90 QMX FTDX10".split()
# those of the test halves, of which tools/cwtext.py, that the language model was trained on, has only the rigs
LAST_NAMES = "TILDA ASTRID WALDO FREYA GUSTAV HEDDA LEIF MAREK OLGA PIETRO QUENTIN SIGRID TOVE YVONNE ZENO AGATHA".split()
LAST_PLACES = "OULU DELFT DERBY IZMIR NAMUR AARHUS COVENTRY DAVOS EXETER FARGO".split()
LAST_RIGS = "FT991 IC705 K4 TS480 KX3 FTDX101 IC718 TS2000".split()
WORDS = {"dev": (SENTENCES[::2], NAMES, PLACES, RIGS), "test": (LAST_SENTENCES, LAST_NAMES, LAST_PLACES, LAST_RIGS)}

# name: cwgen options (tools/weak.py has the same ones); -j is the standard deviation of each element length as a fraction
CONDITIONS = {
    "clean": ["-j", "0.02"],
    "hand": ["-j", "0.08", "-W", "3.2", "-G", "1.25"],
    "fist": ["-j", "0.14", "-W", "3.5", "-G", "1.1"],
    "qsb": ["-j", "0.03", "-R", "0.25"],
    "rx": ["-j", "0.03", "-B", "350:1100", "-d", "12"],
    "qrm": ["-j", "0.03"],
    "qrn": ["-j", "0.03", "-Q", "1.5"],
    "drift": ["-j", "0.03", "-d", "40"],
    "short": ["-j", "0.05", "-l", "0.3"],
}
SNRS = [10, 0, -4, -6, -8, -10, -12, -14]


def call(r):
    c = r.choice(PREFIX)
    if not c[-1].isdigit():
        c += str(r.randint(0, 9))
    return c + "".join(r.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(r.choice((1, 2, 2, 3, 3))))


def text(r, words, short):
    sentences, names, places, rigs = words
    a, b = call(r), call(r)
    if short:
        return r.choice([f"TU {a}", f"{a} 5NN {r.randint(1, 40)}", f"CQ TEST {a}", f"{a} {a}", f"R {r.randint(1, 999):03d} TU", f"DE {a} K",
                         " ".join(r.choice(sentences).split()[:3])])
    k = r.random()
    if k < 0.18:
        return f"CQ CQ DE {a} {a} PSE K"
    if k < 0.36:
        return f"{a} DE {b} UR RST {r.choice(['599', '579', '559', '449', '339'])} NAME {r.choice(names)} QTH {r.choice(places)}"
    if k < 0.48:
        return f"{a} 5NN {r.randint(1, 1999)} TU {b} TEST"
    if k < 0.58:
        return f"RIG {r.choice(rigs)} PWR {r.choice([5, 10, 50, 100, 400])}W ANT {r.choice(['DIPOLE', 'YAGI', 'LOOP', 'GP'])} WX {r.randint(1, 30)}C ES RAIN"
    if k < 0.70:
        return " ".join("".join(r.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(5)) for _ in range(5))
    s = r.choice(sentences).split()
    n = r.randint(6, 9)
    return " ".join(s[:n])


def make(args):
    exe, item, opts = args
    subprocess.run([exe, "-o", item["wav"], "-t", item["text"]] + opts, check=True)


def syn(out, exe):
    for half, seed in (("dev", 1000), ("test", 2000)):
        r = random.Random(seed)
        folder = os.path.join(out, "syn-" + half)
        os.makedirs(folder, exist_ok=True)
        jobs, items = [], []
        for cond, base in CONDITIONS.items():
            for snr in SNRS:
                for n in range(16 if cond == "short" else 7):
                    wpm, hz = round(r.uniform(14, 36), 1), round(r.uniform(550, 800), 1)
                    name = f"{cond}_{snr}_{n}"
                    item = dict(id=name, wav=os.path.join(folder, name + ".wav"), text=text(r, WORDS[half], cond == "short"),
                                cond=cond, snr=snr, wpm=wpm, speed="<18" if wpm < 18 else "18-24" if wpm < 24 else "24-30" if wpm < 30 else "30+")
                    opts = base + ["-w", str(wpm), "-f", str(hz), "-n", str(snr), "-r", str(r.randint(1, 10 ** 6))]
                    if cond != "short":
                        opts += ["-l", f"{r.uniform(0.5, 2.5):.2f}"]
                    if cond == "qrm":
                        side = r.choice([-1, 1]) * r.uniform(90, 180)
                        opts += ["-S", f"{hz + side:.1f}:{r.uniform(16, 32):.1f}:-3:VVV TEST DE OK1XYZ OK1XYZ AR"]
                    items.append(item)
                    jobs.append((exe, item, opts))
        with Pool() as pool:
            pool.map(make, jobs, chunksize=8)
        with open(os.path.join(out, f"syn-{half}.jsonl"), "w") as f:
            for i in items:
                f.write(json.dumps(i) + "\n")
        print(half, len(items), "files")


def mix(args):
    """one file of qso: the overs, each made by cwgen without noise, one after the other in the same white noise"""
    exe, item, overs, seed = args
    r, sigma, out, tmp = random.Random(seed), 0.008, [], item["wav"] + ".tmp"
    for words, wpm, hz, snr, pause in overs:
        subprocess.run([exe, "-o", tmp, "-t", words, "-w", str(wpm), "-f", str(hz), "-j", "0.04", "-l", "0", "-r",
                        str(r.randint(1, 10 ** 6))], check=True)
        with wave.open(tmp) as w:
            x = array.array("h", w.readframes(w.getnframes()))
        top = max(max(x), -min(x))
        gain = math.sqrt(2.0 * 10.0 ** (snr / 10.0) * sigma * sigma * 2500.0 / 4000.0) / top
        last = max(i for i, v in enumerate(x) if abs(v) > top // 50)          # cwgen's own silence after the text goes
        out += [0.0] * int(8000 * pause) + [v * gain for v in x[:last + 1]]
    os.remove(tmp)
    out += [0.0] * 8000
    x = array.array("h", (max(-32768, min(32767, round(32768.0 * (v + r.gauss(0.0, sigma))))) for v in out))
    with wave.open(item["wav"], "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(x.tobytes())


def qso(out, exe):
    for half, seed in (("dev", 3000), ("test", 4000)):
        r = random.Random(seed)
        folder = os.path.join(out, "qso-" + half)
        os.makedirs(folder, exist_ok=True)
        jobs, items = [], []
        for weaker in (0, 10, 20, 30):
            for beside in (0, 10, 20):
                for n in range(10):
                    name = f"{weaker}dB_{beside}Hz_{n}"
                    hz, snr = r.uniform(550, 800), r.uniform(-4, 6)
                    who = [(hz, round(r.uniform(14, 36), 1), snr + weaker), (hz + r.choice((-1, 1)) * beside, round(r.uniform(14, 36), 1), snr)]
                    overs = [(text(r, WORDS[half], i % 2 != n % 4 // 2), who[(i + n) % 2][1], round(who[(i + n) % 2][0], 1),
                              who[(i + n) % 2][2], r.uniform(0.5, 1.5) if i == 0 else r.uniform(0.3, 2.0)) for i in range(4)]
                    item = dict(id=name, wav=os.path.join(folder, name + ".wav"), text=" ".join(o[0] for o in overs),
                                weaker=weaker, beside=beside, first="strong" if n % 2 == 0 else "weak")
                    items.append(item)
                    jobs.append((exe, item, overs, r.randint(1, 10 ** 9)))
        with Pool() as pool:
            pool.map(mix, jobs, chunksize=4)
        with open(os.path.join(out, f"qso-{half}.jsonl"), "w") as f:
            for i in items:
                f.write(json.dumps(i) + "\n")
        print("qso", half, len(items), "files")


DEV_CAPTURES = ["gqrx_20261129_170436", "HDSDR_20261206_000459Z", "HDSDR_20261205_231914Z", "gqrx_20261129_145019",
                "gqrx_20261129_144544", "gqrx_20261123_000841", "gqrx_20261123_001221", "gqrx_20261123_001614",
                "websdr_recording_2026-11-19T12_46_25Z", "websdr_recording_2026-11-20T01_15_44Z",
                "websdr_recording_2026-11-20T01_03_03Z", "dod-23735", "freesound-347147"]


def band(v, edges, names):
    return next((n for e, n in zip(edges, names) if v < e), names[-1])


def corpus(path, audio):
    """(recording, clip, manifest entry) of each clip of a MorseDecode catalog whose WAV is in the directory audio"""
    for r in json.load(open(path))["recordings"]:
        for c in r["clips"]:
            wav = os.path.join(audio, c["id"] + ".wav")
            m = c.get("measurements") or {}
            s, w, d = m.get("snr_250hz_db"), m.get("character_wpm"), (c["end_frame"] - c["start_frame"]) / r["sample_rate"]
            if os.path.exists(wav):
                yield r, c, dict(
                    id=c["id"], wav=wav, text=c["text"], src=c["id"].split("-")[0],
                    snr=None if s is None else band(s, [8, 12, 16, 20, 25], ["<8", "8-12", "12-16", "16-20", "20-25", "25+"]),
                    wpm=None if not w else band(w, [15, 20, 25, 30, 35], ["<15", "15-20", "20-25", "25-30", "30-35", "35+"]),
                    dur=band(d, [2, 3, 5, 10], ["<2s", "2-3s", "3-5s", "5-10s", "10s+"]))


def capture(r):
    return (r.get("channel") or {}).get("capture_file") or r["file"]


def field(base, out):
    files = {h: open(os.path.join(out, f"field-{h}.jsonl"), "w") for h in ("dev", "test")}
    n = dict(dev=0, test=0)
    for r, c, item in corpus(os.path.join(base, "corpus.json"), os.path.join(base, "audio")):
        item["cap"] = capture(r)
        item["group"] = (r.get("channel") or {}).get("split_group") or item["cap"]
        half = "dev" if any(item["cap"].startswith(p) for p in DEV_CAPTURES) else "test"
        files[half].write(json.dumps(item) + "\n")
        n[half] += 1
    print(n)


def paired(base, out):
    n, captures = 0, {c["id"]: capture(r) for r in json.load(open(os.path.join(base, "corpus.json")))["recordings"] for c in r["clips"]}
    with open(os.path.join(out, "paired.jsonl"), "w") as f:
        for r, c, item in corpus(os.path.join(base, "synthetic", "corpus.json"), os.path.join(base, "synthetic", "audio")):
            item["cond"], item["parent"] = r["derivation"]["transform"], r["derivation"]["parent_clip_id"]
            item["cap"] = captures[item["parent"]]
            f.write(json.dumps(item) + "\n")
            n += 1
    print(n, "files")


def telegrams(audio, out):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import telegrams as t
    for half, name in enumerate(("telegram-dev", "telegram-test")):
        with open(os.path.join(out, name + ".jsonl"), "w", encoding="utf-8") as f:
            for c in t.load()[half::2]:
                if c["name"].startswith("Oct_11"):             # what is to be heard there is a contact between two stations
                    continue
                f.write(json.dumps({"id": c["name"], "wav": os.path.abspath(os.path.join(audio, c["name"] + ".wav")),
                                    "text": c["text"], "free": True}) + "\n")


def cut(source, start, end, path):
    """writes the seconds from start to end (None: all there is) of a mono WAV to path, and says how many they are"""
    with wave.open(source) as w, wave.open(path, "wb") as o:
        rate = w.getframerate()
        first = round(start * rate)
        last = w.getnframes() if end is None else min(w.getnframes(), round(end * rate))
        w.setpos(first)
        o.setparams(w.getparams())
        o.writeframes(w.readframes(last - first))
        return (last - first) / rate


def rf(base, audio, out):
    os.makedirs(os.path.join(out, "rf"), exist_ok=True)
    with open(os.path.join(base, "benchmarks", "local-carriers", "rf-reference.json")) as f:
        cases = json.load(f)["cases"]
    with open(os.path.join(out, "rf.jsonl"), "w") as f:
        for c in cases:
            cut(os.path.join(audio, c["path"]), c["start"], c["end"], os.path.join(out, "rf", c["id"] + ".wav"))
            f.write(json.dumps(dict(id=c["id"], wav="rf/" + c["id"] + ".wav", text=c["text"], cap=c["path"],
                                    cond=c["source"], group=c["source"])) + "\n")
    print(len(cases), "files")


def nomorse(audio, out):
    names = sorted(n for n in os.listdir(audio) if n.startswith("not-") and n.endswith(".wav"))
    os.makedirs(os.path.join(out, "nomorse"), exist_ok=True)
    with open(os.path.join(out, "nomorse.jsonl"), "w") as f:
        for n in names:
            t = cut(os.path.join(audio, n), 0, 120, os.path.join(out, "nomorse", n))
            f.write(json.dumps(dict(id=n[:-4], wav="nomorse/" + n, text="", seconds=round(t, 1))) + "\n")
    print(len(names), "files")


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] in ("syn", "qso"):
        {"syn": syn, "qso": qso}[a[0]](os.path.abspath(a[1]), os.path.abspath(a[a.index("--cwgen") + 1] if "--cwgen" in a else os.path.join(ROOT, "build", "cwgen")))
    elif len(a) == 3 and a[0] in ("field", "paired", "telegrams", "nomorse"):
        dict(field=field, paired=paired, telegrams=telegrams, nomorse=nomorse)[a[0]](*map(os.path.abspath, a[1:]))
    elif len(a) == 4 and a[0] == "rf":
        rf(*map(os.path.abspath, a[1:]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
