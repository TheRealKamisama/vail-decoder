#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds src/lng_table.h, the joint decoder's language model (src/lng.c): what the next character is, or whether the word
ends, given the text before it.

  tools/lnggen.py --english DIR [--nodes N] [--order N] [--out FILE] [--score FILE..]     needs numpy

It is a mixture of two models. One is a character n-gram with interpolated Kneser-Ney smoothing over up to --order - 1
characters, cut down to about --nodes entries by dropping those that say least. The other sees only the shape of the word so
far (letter, digit, slash, stop), which is what callsigns, reports and serial numbers have in common; how much it counts is
learned for each shape. The text is tools/cwtext.py's and the English of --english: a directory of plain-text books
(docs/joint-decoder.md lists those the table in the repository was made from; only counts of letters are taken from them).

--score prints the cross entropy in bits per character of each line of FILE, for texts the model has not seen."""
import glob
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cwtext  # noqa: E402

SYMS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/.,?="
NS = len(SYMS)
SPACE, START = NS, NS + 1                   # START: only ever context, the beginning of an over
B = NS + 2
SHAPE = np.array([0] * 26 + [1] * 10 + [2] + [3] * 4 + [9, 9])
SHAPE_LEN = 6
Q = 16.0                                    # steps per nat of the table


def clean(text):
    return " ".join(re.sub(r"[^A-Z0-9/.,?= ]", "", text.upper()).split())


def english(folder, chars):
    out, n = [], 0
    books = []
    for path in sorted(glob.glob(os.path.join(folder, "*.txt"))):
        t = open(path, encoding="utf-8", errors="replace").read()
        a, b = t.find("*** START OF"), t.find("*** END OF")
        t = t[t.find("\n", a) if a >= 0 else 0: b if b >= 0 else None]
        t = re.sub(r"[-\u2013\u2014_\n\r]+", " ", t)
        t = re.sub(r"[;:]", ",", t).replace("!", ".")
        books.append([clean(x) for x in re.split(r"(?<=[.?]) +", t) if 20 < len(x) < 400])
    i = 0
    while n < chars:                        # a little of each in turn
        for k, s in enumerate(books):
            for x in s[i * 40:i * 40 + 40]:
                x = x if (len(out) & 1) else re.sub(r"[.,?]", "", x)      # senders leave out most stops
                out.append(x)
                n += len(x)
        i += 1
        if i * 40 > max(len(s) for s in books):
            break
    return out


def encode(lines):
    lut = np.full(256, 255, np.uint8)
    for i, c in enumerate(SYMS):
        lut[ord(c)] = i
    lut[ord(" ")] = SPACE
    lut[ord("\n")] = START
    a = lut[np.frombuffer(("\n" + "".join(x + " \n" for x in lines if x)).encode("ascii", "ignore"), np.uint8)]
    a = a[a != 255].astype(np.int64)
    return a[:-1]


def grams(a, k):
    """for each position whose k - 1 characters before it belong to the same over: the key of the n-gram that ends there"""
    n = len(a)
    ok = np.ones(n, bool)
    ok &= a != START                        # START is never predicted
    ok[:k - 1] = False
    key = np.zeros(n, np.int64)
    for j in range(k):                      # j: characters back
        s = np.concatenate([np.zeros(j, np.int64), a[:n - j]]) if j else a
        key += s * B ** j
        if j and j < k - 1:
            ok &= s != START
    return key, ok


class Model:
    def __init__(self, a, order, nodes):
        self.order = order
        raw, cnt = [None] * (order + 1), [None] * (order + 1)
        for k in range(1, order + 1):
            key, ok = grams(a, k)
            raw[k], cnt[k] = np.unique(key[ok], return_counts=True)
        # Kneser-Ney: below the top order an n-gram counts once for each character seen before it, unless an over begins with it
        use = [None] * (order + 1)
        for k in range(1, order + 1):
            c = cnt[k].astype(np.float64)
            if k < order:
                tail = raw[k + 1] % B ** k
                kn = np.bincount(np.searchsorted(raw[k], tail), minlength=len(raw[k])).astype(np.float64)
                first = raw[k] // B ** (k - 1)
                if k > 1:
                    c = np.where(first == START, c, np.maximum(kn, 1))
                else:
                    c = np.maximum(kn, 1)
            use[k] = c
        disc = [None] * (order + 1)
        ctxs = [None] * (order + 1)
        for k in range(1, order + 1):
            c = use[k]
            n1, n2, n3, n4 = (float(np.sum(c == i)) + 1 for i in (1, 2, 3, 4))
            y = n1 / (n1 + 2 * n2)
            d = np.where(c == 1, 1 - 2 * y * n2 / n1, np.where(c == 2, 2 - 3 * y * n3 / n2, 3 - 4 * y * n4 / n3))
            d = np.clip(d, 0.1, np.minimum(c, 3) * 0.95)
            ctx, inv = np.unique(raw[k] // B, return_inverse=True)
            tot = np.bincount(inv, weights=c)
            disc[k] = (c - d) / tot[inv]
            ctxs[k] = (ctx, inv)
        self.raw, self.disc = raw, disc
        full = self.lower(raw, disc)
        # how much each n-gram says beyond what the shorter one does, in nats over the whole text
        gain = [None] * (order + 1)
        for k in range(2, order + 1):
            ctx, inv = ctxs[k]
            gam = 1 - np.bincount(inv, weights=disc[k])
            low = full[k - 1][np.searchsorted(raw[k - 1], raw[k] % B ** (k - 1))]
            gain[k] = cnt[k] * np.log((disc[k] + gam[inv] * low) / (np.maximum(gam[inv], 1e-3) * low))
        lo, hi = 0.0, 1e5
        for _ in range(40):
            th = (lo * hi) ** 0.5 if lo > 0 else hi / 2 ** 10 if hi > 1 else hi / 2
            keep = self.prune(raw, gain, th)
            n = sum(int(x.sum()) for x in keep[1:])
            if n > nodes:
                lo = th
            else:
                hi = th
            if abs(n - nodes) < nodes * 0.01:
                break
        self.key = [None] * (order + 1)
        self.p = [None] * (order + 1)
        for k in range(1, order + 1):
            self.key[k] = raw[k][keep[k]]
            self.p[k] = np.exp(-np.minimum(np.round(-np.log(disc[k][keep[k]]) * Q), 255) / Q)         # as the table has it
        self.ctx, self.gam = [None] * (order + 1), [None] * (order + 1)
        for k in range(1, order + 1):
            c, inv = np.unique(self.key[k] // B, return_inverse=True)
            g = np.maximum(1 - np.bincount(inv, weights=self.p[k]), 1e-6)
            self.ctx[k], self.gam[k] = c, np.exp(-np.minimum(np.round(-np.log(g) * Q), 255) / Q)
        self.nodes = sum(len(x) for x in self.key[1:])

    def lower(self, raw, disc):
        """the complete probability of every n-gram seen"""
        full = [None] * (self.order + 1)
        for k in range(1, self.order + 1):
            ctx, inv = np.unique(raw[k] // B, return_inverse=True)
            gam = 1 - np.bincount(inv, weights=disc[k])
            low = 1 / (NS + 1) if k == 1 else full[k - 1][np.searchsorted(raw[k - 1], raw[k] % B ** (k - 1))]
            full[k] = disc[k] + gam[inv] * low
        return full

    def prune(self, raw, gain, th):
        keep = [None] * (self.order + 1)
        need = None
        for k in range(self.order, 0, -1):
            keep[k] = gain[k] >= th if k > 1 else np.ones(len(raw[1]), bool)
            if need is not None:
                keep[k][need] = True
            if k > 1:                       # a kept entry needs its context, and the same without its first character
                kept = raw[k][keep[k]]
                a = kept // B
                b = kept % B ** (k - 1)
                want = np.unique(np.concatenate([a, b]))
                i = np.searchsorted(raw[k - 1], want)
                i = np.minimum(i, len(raw[k - 1]) - 1)
                need = i[raw[k - 1][i] == want]                 # contexts that end with START are not n-grams themselves
        return keep

    def prob(self, a):
        """P of each character of a given those before it"""
        p = np.full(len(a), 1 / (NS + 1))
        for k in range(1, self.order + 1):
            key, ok = grams(a, k)
            c = key // B
            i = np.minimum(np.searchsorted(self.ctx[k], c), len(self.ctx[k]) - 1)
            has = ok & (self.ctx[k][i] == c)
            j = np.minimum(np.searchsorted(self.key[k], key), len(self.key[k]) - 1)
            d = np.where(self.key[k][j] == key, self.p[k][j], 0.0)
            p = np.where(has, d + self.gam[k][i] * p, p)
        return p


def shapes(a):
    """the code of the word's shape before each character: classes since the word began, 1 ahead; 2 ahead of the last
    SHAPE_LEN of a longer one"""
    out = np.zeros(len(a), np.int64)
    top = 4 ** SHAPE_LEN
    q = 1
    cls = SHAPE[a]
    for i, c in enumerate(cls.tolist()):
        out[i] = q
        q = 1 if c == 9 else next_shape(q, c, top)
    return out


def next_shape(q, c, top=4 ** SHAPE_LEN):
    q = q * 4 + c
    return q if q < 2 * top else q % top + 2 * top


def shorter(q, top=4 ** SHAPE_LEN):
    """the shape without its oldest class; a word that has lost its beginning is marked by 2"""
    n = 1
    while q >= 2 * n * 4 or (q >= n * 4 and q // (n * 4) == 1):
        n *= 4
    mark = q // n
    rest = q % n
    if n == 1:
        return 1
    return rest % (n // 4) + 2 * (n // 4) if mark else 1


class Shapes:
    def __init__(self, a, least=300):
        q = shapes(a)
        ok = a != START
        q, c = q[ok], a[ok]
        # every shape also counts for its shorter forms
        counts = {}
        u, n = np.unique(q * 64 + c, return_counts=True)
        for x, k in zip(u.tolist(), n.tolist()):
            s, sym = x >> 6, x & 63
            while True:
                counts.setdefault(s, np.zeros(NS + 1))[sym] += k
                t = shorter(s)
                if t == s or t == 1 or s == 1:
                    break
                s = t
        total = {s: v.sum() for s, v in counts.items()}
        self.codes = sorted(s for s in counts if s == 1 or total[s] >= least)
        self.row = {s: i for i, s in enumerate(self.codes)}
        self.p = np.zeros((len(self.codes), NS + 1))
        uni = sum(v for s, v in counts.items() if s != 1)
        uni = (uni + 0.5) / (uni + 0.5).sum()
        for s, i in sorted(self.row.items()):
            t = shorter(s)
            while t not in self.row and t != 1:
                t = shorter(t)
            low = self.p[self.row[t]] if t in self.row and t != 1 and t < s else uni
            v = counts[s] + 30 * low
            if s == 1:
                v[SPACE] = 0                # a word has at least one character
            self.p[i] = v / v.sum()
        self.p = np.exp(-np.minimum(np.round(-np.log(np.maximum(self.p, 1e-12)) * Q), 255) / Q)
        self.p /= self.p.sum(1, keepdims=True)
        self.w = np.full(len(self.codes), 0.2)

    def rows(self, a):
        q = shapes(a)
        cache = {}
        for s in np.unique(q).tolist():
            t = s
            while t not in self.row:
                t = shorter(t)
            cache[s] = self.row[t]
        return np.array([cache[s] for s in q.tolist()])

    def weigh(self, a, pn):
        """EM for the share of the shape model in the mixture, per shape"""
        ok = a != START
        r, pq = self.rows(a)[ok], None
        pq = self.p[r, a[ok]]
        pn = pn[ok]
        for _ in range(30):
            w = self.w[r]
            post = w * pq / (w * pq + (1 - w) * pn)
            n = np.bincount(r, minlength=len(self.w))
            self.w = np.clip((np.bincount(r, weights=post, minlength=len(self.w)) + 2 * self.w) / (n + 2), 0.004, 0.996)
        self.w = np.round(self.w * 255) / 255

    def prob(self, a):
        return self.p[self.rows(a), a], self.w[self.rows(a)]


def score(name, lines, m, s, old=None):
    a = encode(lines)
    ok = a != START
    pn = m.prob(a)
    pq, w = s.prob(np.where(ok, a, 0))
    p = w * pq + (1 - w) * pn
    bits = -np.log2(p)
    sp = a == SPACE
    say = f"{name:26s} {ok.sum():8d} characters: {bits[ok].mean():5.2f} bits (n-gram alone {-np.log2(pn[ok]).mean():5.2f})"
    if old is not None:                     # the letter trigram of CVD, with a flat 0.2 for a word's end
        s1 = np.concatenate([[SPACE], a[:-1]])
        s2 = np.concatenate([[SPACE, SPACE], a[:-2]])
        s1 = np.where(s1 == START, SPACE, s1)
        s2 = np.where(s2 == START, SPACE, s2)
        o = np.where(sp, 0.2, np.where(s1 == SPACE, 1.0, 0.8) * old[s2 * (NS + 1) + s1, np.minimum(a, NS - 1)])
        say += f", trigram {-np.log2(o[ok]).mean():5.2f}"
    print(say)


def main():
    argv = sys.argv[1:]

    def opt(name, default):
        return argv[argv.index(name) + 1] if name in argv else default
    order, nodes = int(opt("--order", 7)), int(opt("--nodes", 60000))
    folder = opt("--english", None)
    if not folder:
        sys.exit(__doc__)
    cw = cwtext.lines(1, int(opt("--lines", 260000)))
    size = sum(len(x) for x in cw)
    en = english(folder, int(size * float(opt("--share", 0.6))))
    a = encode(cw + en)
    m = Model(a, order, nodes)
    s = Shapes(encode(cwtext.lines(2, 60000)))
    held = encode(cwtext.lines(3, 30000) + en[:3000])
    s.weigh(held, m.prob(held))
    print(f"{size} characters of CW text, {sum(len(x) for x in en)} of English; {m.nodes} entries of up to {order} characters, {len(s.codes)} shapes")
    try:
        t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "lm_table.h")).read()
        t = t[t.index("LM_TRIGRAM["):]
        old = np.exp(np.array([int(x) for x in re.findall(r"-?\d+", t[t.index("= {"):])]).reshape(-1, NS) / 16.0)
    except (OSError, ValueError):
        old = None
    score("other band text", cwtext.lines(4, 5000), m, s, old)
    for path in argv[argv.index("--score") + 1:] if "--score" in argv else []:
        score(os.path.basename(path), [clean(x) for x in open(path, encoding="utf-8", errors="replace")], m, s, old)
    out = opt("--out", None)
    if out:
        write(out, m, s)


def contexts_of(words):
    """how many entries there are up to the last one with children, and how many of these have some"""
    has = [i for i, w in enumerate(words) if w >> 22]
    return has[-1] + 1, len(has)


def write(path, m, s):
    # breadth first: each entry's children stand together, after those of every entry before it
    order = m.order
    child = {}
    for k in range(1, order + 1):
        for key, p in zip(m.key[k].tolist(), m.p[k].tolist()):
            child.setdefault((k - 1, key // B), []).append((key % B, p))
    gam = {}
    for k in range(1, order + 1):
        for c, g in zip(m.ctx[k].tolist(), m.gam[k].tolist()):
            gam[(k - 1, c)] = g
    ql = lambda x: int(min(255, max(0, round(-np.log(x) * Q))))
    words = [(START + 1) | ql(1.0) << 6 | ql(gam[(0, 0)]) << 14 | len(child[(0, 0)]) << 22]
    queue = [(0, 0)]
    while queue:
        nxt = []
        for k, c in queue:
            kids = child.get((k, c), [])
            if k == 0 and (1, START) in child:                 # START is a context without being an n-gram
                kids = kids + [(START, None)]
                words[0] += 1 << 22
            for sym, p in kids:
                id_ = (k + 1, c * B + sym)
                n = len(child.get(id_, []))
                words.append(sym | (255 if p is None else ql(p)) << 6 | ql(gam.get(id_, 1.0)) << 14 | n << 22)
                nxt.append(id_)
        queue = [x for x in nxt if x in child]
        # entries without children take part in the numbering but not in the queue: their child count is 0
    inner, contexts = contexts_of(words)
    with open(path, "w") as f:
        f.write("/* SPDX-License-Identifier: GPL-3.0-or-later */\n/* Generated by tools/lnggen.py. Do not edit. The language model of the joint decoder; src/lng.c says how to read it. */\n")
        f.write(f"#define LNG_NSYM {NS}\n#define LNG_ORDER {order}\n#define LNG_NODES {len(words)}\n#define LNG_INNER {inner}\n#define LNG_CONTEXTS {contexts}\n#define LNG_SHAPES {len(s.codes)}\n#define LNG_SHAPE_LEN {SHAPE_LEN}\n")
        f.write(f'static const char LNG_SYMS[LNG_NSYM + 1] = "{SYMS}";\n')
        f.write("/* symbol, -16 log of its own probability, -16 log of what is left for the shorter context, number of children */\n")
        f.write("static const uint32_t LNG_TRIE[LNG_NODES] = {\n")
        for i in range(0, len(words), 16):
            f.write(",".join("%d" % w for w in words[i:i + 16]) + ",\n")
        f.write("};\n/* the word shapes, their share in the mixture x 255, and -16 log P of each symbol and of the word's end */\n")
        f.write("static const uint16_t LNG_SHAPE[LNG_SHAPES] = {" + ",".join(map(str, s.codes)) + "};\n")
        f.write("static const uint8_t LNG_SHAPE_W[LNG_SHAPES] = {" + ",".join(str(int(round(w * 255))) for w in s.w) + "};\n")
        f.write("static const uint8_t LNG_SHAPE_P[LNG_SHAPES][LNG_NSYM + 1] = {\n")
        for r in s.p:
            f.write("{" + ",".join(str(ql(max(x, 1e-9))) for x in r) + "},\n")
        f.write("};\n")
    print(f"{path}: {len(words)} words, {os.path.getsize(path)} bytes")


if __name__ == "__main__":
    main()
