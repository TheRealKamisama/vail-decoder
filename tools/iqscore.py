#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score a CW skimmer's output on a synthetic I/Q recording against its truth (tools/iqgen.py, docs/iq-bench.md).

  tools/iqscore.py TRUTH.json LINES.jsonl          # JSON Lines from any skimmer ('-': stdin)
  tools/iqscore.py TRUTH.json --run 'build/vail-cli -t 1 --plain --json {wav}'
  tools/iqscore.py TRUTH.json --standin            # iqextract + vail_decode -a around every station
  tools/iqscore.py --suite DIR --run CMD|--standin  # every *.truth.json in DIR, and all of them together
  tools/iqscore.py --selftest DIR                  # the scorer on the truth itself, then on spoiled copies

Each line needs "time" (s from the start of the file, when its text began), "frequency" (RF Hz) and "text"; "end",
"channel", "snr", "wpm" and "score" are used when present. A line is matched to the CW stations within --tol Hz of its
frequency (allowing for their drift) that were sending between 20 s before its time and 5 s after its text would end;
stations that take turns near one frequency (a QSO, a pile-up) are one reference, in time order. Lines are grouped into
streams (a channel, or one frequency over time) and each stream's lines are aligned in order, so repeated CQs land on the
right CQ. A line that covers text another line already covers is a duplicate (a station reported twice) and is counted
apart. Then each transmission's text is compared with what was matched to it: Levenshtein over characters, without
spaces and, separately, with spaces, over the reference length; the first --lock characters of a transmission may be
missed for free (decoding locks on after it starts), and so may 2 extra characters where the file cuts a transmission.
Prosigns count as their two letters (<AR>, ar and + all read AR). A station is recalled when at least half of its
characters are right. Text on no CW station is false text: on non-CW signals, on carriers (spurs, the DC spike), near a
CW station (25-150 Hz from one that is sending), on a CW frequency while that station is silent, or on noise and impulses.
"""
import argparse
import glob
import json
import math
import os
import re
import shlex
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

LAG_BEFORE = 20.0       # a line's text may have been sent this long before its time
LAG_AFTER = 5.0
NEAR_HZ = 150.0
SNR_BINS = [(-99, -10), (-10, -5), (-5, 0), (0, 5), (5, 10), (10, 20), (20, 99)]
WPM_BINS = [(0, 18), (18, 24), (24, 30), (30, 36), (36, 99)]


# ------------------------------------------------------------------------------------------------ text

def canon(text):
    """upper case, prosigns as their letters, one space between words"""
    s = text.upper()
    s = re.sub(r'<BT>', '=', s)
    s = re.sub(r'<([A-Z]{2,3})>', r'\1', s)
    s = s.replace('+', 'AR').replace('(', 'KN').replace('&', 'AS')
    s = ''.join(c if 32 < ord(c) < 127 else ' ' for c in s)
    return ' '.join(s.split())


def codes(s):
    return np.frombuffer(s.encode('ascii', 'replace'), np.uint8)


def dp(h, r, free_start_ref, lead_free=0, lock=0):
    """Edit-distance matrix of h (rows) against r. free_start_ref: the alignment may start anywhere in r; else up to
    `lock` leading characters of r may be skipped for free and up to `lead_free` leading characters of h added free."""
    m, n = len(h), len(r)
    hc, rc = codes(h), codes(r)
    D = np.empty((m + 1, n + 1), np.int32)
    ar = np.arange(n + 1, dtype=np.int32)
    D[0] = 0 if free_start_ref else np.maximum(0, ar - lock)
    for i in range(1, m + 1):
        tmp = np.empty(n + 1, np.int32)
        tmp[0] = D[i - 1, 0] + 1 if free_start_ref or i > lead_free else 0
        tmp[1:] = np.minimum(D[i - 1, :-1] + (rc != hc[i - 1]), D[i - 1, 1:] + 1)
        D[i] = np.minimum.accumulate(tmp - ar) + ar
    return D


def trace(D, h, r, i, j, free_start_ref, lead_free=0, lock=0):
    """ops from (i, j) back: list of (op, i, j), op in M S I D; free leading ops are left out"""
    ops = []
    while i > 0 or j > 0:
        if i == 0:
            if free_start_ref or j <= lock:
                break
            ops.append(('D', i, j - 1))
            j -= 1
        elif j == 0:
            if not free_start_ref and i <= lead_free:
                break
            ops.append(('I', i - 1, j))
            i -= 1
        elif D[i, j] == D[i - 1, j - 1] + (h[i - 1] != r[j - 1]):
            ops.append(('M' if h[i - 1] == r[j - 1] else 'S', i - 1, j - 1))
            i, j = i - 1, j - 1
        elif D[i, j] == D[i - 1, j] + 1:
            ops.append(('I', i - 1, j))
            i -= 1
        else:
            ops.append(('D', i, j - 1))
            j -= 1
    ops.reverse()
    return ops


def global_score(h, r, lock, lead_free, trail_free):
    """(matches, subs, ins, dels) of h against r with the free allowances"""
    D = dp(h, r, False, lead_free, lock)
    m, n = len(h), len(r)
    end = m
    if trail_free:
        end = min(range(max(0, m - trail_free), m + 1), key=lambda i: (D[i, n], -i))
    ops = trace(D, h, r, end, n, False, lead_free, lock)
    c = {'M': 0, 'S': 0, 'I': 0, 'D': 0}
    for op, _, _ in ops:
        c[op] += 1
    return c['M'], c['S'], c['I'], c['D']


# ------------------------------------------------------------------------------------------------ truth

class Truth:
    def __init__(self, path):
        t = json.load(open(path))
        self.path, self.t = path, t
        self.wav = os.path.join(os.path.dirname(path), t['file'])
        self.center, self.rate, self.seconds = t['center_hz'], t['rate'], t['seconds']
        self.stations = {s['id']: s for s in t['stations']}
        self.txs = t['transmissions']
        for tx in self.txs:
            st = self.stations[tx['station']]
            tx['group'] = st['group']
            cs, times = [], []
            for sym, a, b in tx['chars']:
                for c in canon(sym).replace(' ', ''):
                    cs.append(c)
                    times.append(a)
            tx['ref'] = ''.join(cs)
            tx['ref_sp'] = canon(tx['text'])
            tx['times'] = times
        self.chains = {}
        for tx in sorted(self.txs, key=lambda x: x['start_s']):
            self.chains.setdefault(tx['group'], []).append(tx)
        self.chain_ref = {}
        for g, txs in self.chains.items():
            ref, times, owner = [], [], []
            for k, tx in enumerate(txs):
                ref.append(tx['ref'])
                times += tx['times']
                owner += [(k, i) for i in range(len(tx['ref']))]
            self.chain_ref[g] = (''.join(ref), np.array(times), owner)

    def freq(self, station, t):
        s = self.stations[station]
        return s['f0_hz'] + s['drift_hz_per_min'] * t / 60.0


# ------------------------------------------------------------------------------------------------ lines

def load_lines(src, truth=None):
    lines = []
    for raw in src.splitlines() if isinstance(src, str) else src:
        raw = raw.strip()
        if not raw.startswith('{'):
            continue
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        if not all(k in d for k in ('time', 'frequency', 'text')):
            continue
        d['f'] = float(d['frequency'])
        d['t'] = float(d['time'])
        lines.append(d)
    if truth and lines and truth.center > truth.rate and all(abs(d['f']) <= truth.rate / 2 for d in lines):
        for d in lines:                      # offsets from the centre, not RF: make them RF
            d['f'] += truth.center
    for i, d in enumerate(lines):
        d['i'] = i
        d['sp'] = canon(str(d['text']))
        d['ns'] = d['sp'].replace(' ', '')
        char_s = 12.0 / float(d['wpm']) if d.get('wpm') else 0.48
        d['t_end'] = float(d['end']) if d.get('end') is not None else d['t'] + len(d['ns']) * char_s
    return lines


def streams_of(lines):
    """lines in time order, split into streams: one channel, or one frequency over time without overlaps"""
    out = []
    for d in sorted(lines, key=lambda x: x['t']):
        best = None
        for s in out:
            last = s[-1]
            if d.get('channel') is not None and last.get('channel') is not None and d['channel'] != last['channel']:
                continue
            if abs(d['f'] - last['f']) > (30 if d.get('channel') is not None else 8):
                continue
            if d['t'] < last['t'] + 0.5 * (last['t_end'] - last['t']) or d['t'] - last['t'] > 300:
                continue
            if best is None or abs(d['f'] - last['f']) < abs(d['f'] - best[-1]['f']):
                best = s
        if best is None:
            out.append([d])
        else:
            best.append(d)
    return out


# ------------------------------------------------------------------------------------------------ scoring

def candidates(tr, d, tol):
    """{group: (nearest Hz, set of chain indices of its transmissions within tol Hz of the line while its text could
    have been sent)}"""
    a, b = d['t'] - LAG_BEFORE, d['t_end'] + LAG_AFTER
    out = {}
    for g, txs in tr.chains.items():
        for k, tx in enumerate(txs):
            if tx['end_s'] < a or tx['start_s'] > b:
                continue
            tc = min(max(d['t'], tx['start_s']), tx['end_s'])
            df = abs(d['f'] - tr.freq(tx['station'], tc))
            if df <= tol:
                near, ks = out.get(g, (1e9, set()))
                ks.add(k)
                out[g] = (min(near, df), ks)
    return out


def align_line(tr, d, g, ks, start_pos):
    """the whole line against the text of transmissions ks of chain g inside the time window, anywhere in it;
    returns (matches, cost, ops with chain positions)"""
    ref, times, owner = tr.chain_ref[g]
    lo = max(start_pos, int(np.searchsorted(times, d['t'] - LAG_BEFORE)))
    hi = int(np.searchsorted(times, d['t_end'] + LAG_AFTER, side='right'))
    idx = [j for j in range(lo, hi) if owner[j][0] in ks]
    h = d['ns']
    if not idx or not h:
        return 0, len(h), []
    r = ''.join(ref[j] for j in idx)
    D = dp(h, r, True)
    last = D[len(h)]
    best = int(last.min())
    choice = None
    txs = tr.chains[g]
    for j in np.nonzero(last == best)[0][-12:]:
        # ties (repeated calls, CQs): rather inside one transmission, then the one nearest in frequency, then the
        # text sent nearest before the line's time
        ops = trace(D, h, r, len(h), int(j), True)
        js = [idx[o[2]] for o in ops if o[0] in 'MS']
        if js:
            ks = [owner[x][0] for x in js]
            k = max(set(ks), key=ks.count)
            tx = txs[k]
            df = abs(d['f'] - tr.freq(tx['station'], min(max(d['t'], tx['start_s']), tx['end_s'])))
            key = (len(set(ks)), round(df / 5.0), abs(d['t'] - 2.0 - times[js[0]]))
        else:
            key = (9, 0, 0)
        if choice is None or key < choice[0]:
            choice = (key, ops)
    ops = [(op, i, idx[j] if j < len(idx) else idx[-1] + 1) for op, i, j in choice[1]]
    return sum(1 for o in ops if o[0] == 'M'), best, ops


def score(tr, lines, tol=25.0, lock=3):
    """assigns lines to transmissions, then scores every transmission and station; returns the report"""
    assigned = {}            # line index -> (group, ops)
    for s in streams_of(lines):
        pos = {}
        for d in s:
            cands = candidates(tr, d, tol)
            best = None
            for g, (df, ks) in cands.items():
                m, cost, ops = align_line(tr, d, g, ks, max(0, pos.get(g, 0) - 3))
                key = (m, -cost, -df)
                if best is None or key > best[0]:
                    best = (key, g, ops)
            if best is None:
                continue
            (m, _, _), g, ops = best
            if m < 0.25 * len(d['ns']):         # mostly junk: only if the station was sending around the line's time
                if not any(tx['start_s'] - 1 <= d['t'] <= tx['end_s'] + 8 for tx in tr.chains[g]):
                    continue
            assigned[d['i']] = (g, ops)
            js = [o[2] for o in ops if o[0] in 'MSD']
            if js:
                pos[g] = max(pos.get(g, 0), js[-1] + 1)
    # duplicates: a line most of whose stretch another (better) line already covers
    covered = {}
    dup = set()
    order = sorted(assigned, key=lambda i: -sum(1 for o in assigned[i][1] if o[0] == 'M'))
    for i in order:
        g, ops = assigned[i]
        js = [o[2] for o in ops if o[0] in 'MSD']
        if js:
            span = set(range(js[0], js[-1] + 1))
            cov = covered.setdefault(g, set())
            if len(span & cov) > 0.5 * len(span):
                dup.add(i)
                continue
            cov |= span
    # each transmission's hypothesis: the characters of accepted lines aligned to it, in time order
    by_line = {d['i']: d for d in lines}
    hyp = {}                 # (group, tx index) -> list of (line time, line index, no-space part, spaced part)
    for i, (g, ops) in assigned.items():
        if i in dup:
            continue
        _, _, owner = tr.chain_ref[g]
        d = by_line[i]
        txk = [None] * len(d['ns'])
        for op, hi_, j in ops:
            if op in 'MS':
                txk[hi_] = owner[j][0]
            elif op == 'I':
                txk[hi_] = owner[min(j, len(owner) - 1)][0] if j < len(owner) else owner[-1][0]
        last = next((k for k in txk if k is not None), 0)
        for n in range(len(txk)):
            if txk[n] is None:
                txk[n] = last
            last = txk[n]
        k_ns = 0
        parts = {}
        for c in d['sp'] + ' ':
            if c == ' ':
                k = txk[k_ns - 1] if k_ns else (txk[0] if txk else 0)
                parts.setdefault(k, ['', ''])[1] += ' '
            else:
                k = txk[k_ns]
                p = parts.setdefault(k, ['', ''])
                p[0] += c
                p[1] += c
                k_ns += 1
        for k, (ns, sp) in parts.items():
            hyp.setdefault((g, k), []).append((d['t'], i, ns, sp))
    tx_rep = []
    for g, txs in tr.chains.items():
        for k, tx in enumerate(txs):
            ps = sorted(hyp.get((g, k), []))
            h_ns = ''.join(p[2] for p in ps)
            h_sp = ' '.join(' '.join(p[3].split()) for p in ps if p[3].strip())
            lead = 2 if tx['truncated'] == 'start' else 0
            trail = 2 if tx['truncated'] == 'end' else 0
            m, s_, i_, d_ = global_score(h_ns, tx['ref'], lock, lead, trail)
            nl = sum(1 for c in tx['ref_sp'][:] if c != ' ')
            lock_sp = len(tx['ref_sp']) if lock >= nl else [n for n, c in enumerate(tx['ref_sp']) if c != ' '][lock]
            m2, s2, i2, d2 = global_score(h_sp, tx['ref_sp'], lock_sp, lead, trail)
            tx_rep.append({'id': tx['id'], 'station': tx['station'], 'start_s': tx['start_s'], 'end_s': tx['end_s'],
                           'ref': tx['ref_sp'], 'hyp': h_sp, 'n': len(tx['ref']), 'right': m, 'sub': s_, 'ins': i_,
                           'del': d_, 'n_sp': len(tx['ref_sp']), 'err_sp': s2 + i2 + d2})
    st_rep = []
    for sid, st in tr.stations.items():
        rs = [x for x in tx_rep if x['station'] == sid]
        n = sum(x['n'] for x in rs)
        err = sum(x['sub'] + x['ins'] + x['del'] for x in rs)
        st_rep.append({'id': sid, 'call': st['call'], 'freq_hz': st['f0_hz'], 'snr_db': st['snr_db'],
                       'snr_local_db': st['snr_local_db'], 'wpm': st['wpm'], 'style': st['style'],
                       'impairments': st['impairments'], 'activity': st.get('activity'), 'n': n,
                       'right': sum(x['right'] for x in rs), 'err': err, 'n_sp': sum(x['n_sp'] for x in rs),
                       'err_sp': sum(x['err_sp'] for x in rs),
                       'recalled': n > 0 and sum(x['right'] for x in rs) >= 0.5 * n})
    false = {'non_cw': 0, 'carrier': 0, 'near_cw': 0, 'idle_cw': 0, 'noise': 0}
    false_lines = []
    for d in lines:
        if d['i'] in assigned:
            continue
        kind = classify(tr, d, tol)
        false[kind] += len(d['ns'])
        false_lines.append({'time': d['t'], 'frequency': d['f'], 'text': d['sp'], 'kind': kind})
    dup_chars = sum(len(by_line[i]['ns']) for i in dup)
    return {'file': tr.t['file'], 'scenario': tr.t.get('scenario'), 'seconds': tr.seconds,
            'params': {'tol_hz': tol, 'lock': lock, 'lag_before_s': LAG_BEFORE, 'lag_after_s': LAG_AFTER},
            'lines': len(lines), 'lines_matched': len(assigned) - len(dup), 'duplicate_lines': len(dup),
            'duplicate_chars': dup_chars, 'false_chars': false, 'false_lines': false_lines,
            'stations': st_rep, 'transmissions': tx_rep}


def classify(tr, d, tol):
    """where a line that matched no CW station was printed"""
    t0, t1, f = d['t'] - 2.0, d['t_end'] + 2.0, d['f']
    for o in tr.t['others']:
        if o['kind'] in ('carrier', 'dc'):
            continue
        if o['lo_freq_hz'] - tol <= f <= o['hi_freq_hz'] + tol:
            spans = o.get('spans', [[0, tr.seconds]])
            if any(a < t1 + LAG_BEFORE and b > t0 for a, b in spans):
                return 'non_cw'
    for o in tr.t['others']:
        if o['kind'] in ('carrier', 'dc') and abs(f - o['freq_hz']) <= tol:
            return 'carrier'
    for tx in tr.txs:
        if tx['end_s'] >= t0 - LAG_BEFORE and tx['start_s'] <= t1 + LAG_AFTER:
            if abs(f - tr.freq(tx['station'], min(max(d['t'], tx['start_s']), tx['end_s']))) <= NEAR_HZ:
                return 'near_cw'
    for sid in tr.stations:
        if abs(f - tr.freq(sid, d['t'])) <= tol:
            return 'idle_cw'
    return 'noise'


# ------------------------------------------------------------------------------------------------ summary

def summarise(rep_list):
    st = [s for r in rep_list for s in r['stations']]
    minutes = sum(r['seconds'] for r in rep_list) / 60.0
    false = {}
    for r in rep_list:
        for k, v in r['false_chars'].items():
            false[k] = false.get(k, 0) + v

    def agg(ss):
        n = sum(s['n'] for s in ss)
        nsp = sum(s['n_sp'] for s in ss)
        return {'stations': len(ss), 'recalled': sum(1 for s in ss if s['recalled']),
                'recall': sum(1 for s in ss if s['recalled']) / len(ss) if ss else 0.0,
                'cer': sum(s['err'] for s in ss) / n if n else 0.0,
                'cer_sp': sum(s['err_sp'] for s in ss) / nsp if nsp else 0.0,
                'right': sum(s['right'] for s in ss) / n if n else 0.0, 'chars': n}

    out = {'overall': agg(st), 'false_chars': false, 'false_per_min': sum(false.values()) / minutes if minutes else 0,
           'duplicate_chars': sum(r['duplicate_chars'] for r in rep_list), 'minutes': minutes, 'by': {}}
    out['by']['snr'] = [('%+d..%+d' % b if -99 < b[0] and b[1] < 99 else ('< %+d' % b[1] if b[0] == -99 else
                         '>= %+d' % b[0]), agg([s for s in st if b[0] <= s['snr_local_db'] < b[1]])) for b in SNR_BINS]
    out['by']['wpm'] = [('%d..%d' % b if b[1] < 99 else '>= %d' % b[0], agg([s for s in st if b[0] <= s['wpm'] < b[1]]))
                        for b in WPM_BINS]
    tags = sorted({t for s in st for t in s['impairments']})
    out['by']['impairment'] = [(t, agg([s for s in st if t in s['impairments']])) for t in tags]
    acts = sorted({s['activity'] for s in st if s['activity']})
    out['by']['activity'] = [(a, agg([s for s in st if s['activity'] == a])) for a in acts]
    return out


def print_summary(title, sm, out=sys.stdout):
    o = sm['overall']
    f = sm['false_chars']
    p = lambda *a: print(*a, file=out)  # noqa: E731
    p(title)
    p('  %d stations, %d characters: recalled %d (%.0f %%), CER %.1f %% (with spaces %.1f %%), right %.1f %%' % (
        o['stations'], o['chars'], o['recalled'], 100 * o['recall'], 100 * o['cer'], 100 * o['cer_sp'],
        100 * o['right']))
    p('  false text %d characters (%.1f a minute): non-CW %d, carriers %d, near CW %d, idle CW frequency %d, '
      'noise/impulses %d; duplicates %d' % (sum(f.values()), sm['false_per_min'], f.get('non_cw', 0),
                                            f.get('carrier', 0), f.get('near_cw', 0), f.get('idle_cw', 0),
                                            f.get('noise', 0), sm['duplicate_chars']))
    for name, rows in (('SNR dB (local)', sm['by']['snr']), ('WPM', sm['by']['wpm']),
                       ('impairment', sm['by']['impairment']), ('activity', sm['by']['activity'])):
        p('  %-16s %8s %7s %7s %8s %7s' % (name, 'stations', 'recall', 'CER', 'CER+sp', 'right'))
        for label, a in rows:
            if a['stations']:
                p('  %-16s %8d %6.0f%% %6.1f%% %7.1f%% %6.1f%%' % (label, a['stations'], 100 * a['recall'],
                                                                   100 * a['cer'], 100 * a['cer_sp'], 100 * a['right']))


# ------------------------------------------------------------------------------------------------ stand-in

def extract_many(rec, offsets, t0, t1, rate_out=8000, pitch=700.0):
    """8 kHz USB audio for several offsets at once (each signal at `pitch`), one FFT per block for all of them"""
    fs = rec.rate
    g = math.gcd(int(fs), int(rate_out))
    unit_in, unit_out = int(fs) // g, int(rate_out) // g
    m = max(1, int(round((1 << 19) / unit_in)))
    L, Lo = m * unit_in, m * unit_out
    ovo = (L // 8) * Lo // L
    ov = ovo * L // Lo
    hop, hopo = L - 2 * ov, Lo - 2 * ovo
    s0, s1 = int(round(t0 * fs)), min(rec.frames, int(round(t1 * fs)))
    qf = np.fft.fftfreq(Lo, 1.0 / rate_out)
    keep = np.nonzero((qf > 10) & (qf < rate_out / 2 - 10))[0]
    q = np.round(qf[keep] * L / fs).astype(np.int64)
    outs = [[] for _ in offsets]
    pos = s0 - ov
    while pos + ov < s1:
        a, b = max(pos, 0), min(pos + L, rec.frames)
        z = np.zeros(L, np.complex64)
        if b > a:
            z[a - pos:b - pos] = rec.read(a, b - a)
        Z = np.fft.fft(z)
        want = min(hopo, int(round((s1 - (pos + ov)) * rate_out / fs)))
        tt = (pos + ov) / fs + np.arange(hopo) / rate_out
        for n, off in enumerate(offsets):
            shift = off - pitch
            k = int(round(shift * L / fs))
            eps = shift - k * fs / L
            Y = np.zeros(Lo, np.complex128)
            Y[keep] = Z[(q + k) % L]
            y = np.fft.ifft(Y)[ovo:ovo + hopo] * (Lo / L) * np.exp(-2j * np.pi * k * (pos % L) / L)
            y = y * np.exp(-2j * np.pi * eps * tt)
            outs[n].append(y[:want].real)
        pos += hop
    return [np.concatenate(o) for o in outs]


def standin(tr, build, jobs=3, chunk_s=60.0, keep_hz=60.0):
    """For each group of CW stations: its audio (USB, the group at 700 Hz), in chunks of about a minute, decoded by
    vail_decode -a -c; each channel near a station of the group becomes one line spanning its chunk."""
    from iqwav import open_iq
    from iqextract import write_wav
    rec = open_iq(tr.wav)
    T = tr.seconds
    n = max(1, int(round(T / chunk_s)))
    edges = [T * i / n for i in range(n + 1)]
    chunks = [(max(0.0, edges[i] - 1.0), min(T, edges[i + 1] + 1.0)) for i in range(n)]
    groups = {}
    for tx in tr.txs:
        groups.setdefault(tx['group'], set()).add(tx['station'])
    gids = sorted(groups)
    lines = []
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=jobs) as pool:
        for ci, (a, b) in enumerate(chunks):
            mid = (a + b) / 2
            centers = [float(np.mean([tr.freq(s, mid) for s in groups[g]])) - tr.center for g in gids]
            audio = extract_many(rec, centers, a, b)
            jobs_ = []
            for g, c, y in zip(gids, centers, audio):
                p = os.path.join(tmp, '%s_%d.wav' % (g, ci))
                write_wav(p, y, 8000)
                jobs_.append((g, c, p, pool.submit(subprocess.run, [os.path.join(build, 'vail_decode'), '-a', '-c', p],
                                                   capture_output=True, text=True)))
            for g, c, p, fut in jobs_:
                for row in fut.result().stdout.splitlines():
                    mm = re.match(r'\s*(\d+) Hz(?:\s+(\S+)\s+(\S+))?: (.*)', row)
                    if not mm or not mm[4].strip():
                        continue
                    f = tr.center + c - 700.0 + int(mm[1])
                    if min(abs(f - tr.freq(s, mid)) for s in groups[g]) > keep_hz:
                        continue
                    lines.append({'time': round(a, 3), 'end': round(b, 3), 'frequency': int(round(f)),
                                  'channel': '%s/%d/%s' % (g, ci, mm[1]), 'score': float(mm[3]) if mm[3] else None,
                                  'text': tidy(mm[4])})
    return lines


def tidy(text):
    """as vail-cli prints it: prosigns (two lower-case letters) as <AR>"""
    return ' '.join(re.sub(r'([a-z]{2})', lambda m: '<%s>' % m[1].upper(), w) for w in text.split())


# ------------------------------------------------------------------------------------------------ the scorer's own check

def oracle(tr, latency=1.0):
    """what a perfect skimmer would print: each transmission in lines of up to 60 characters, at word ends"""
    out = []
    for tx in tr.txs:
        words, chars = tx['text'].split(), tx['chars']
        k, line, t_first = 0, [], None
        for w in words:
            n = len(re.findall(r'<[A-Z]{2}>|[^ ]', w))
            if line and sum(len(re.findall(r'<[A-Z]{2}>|[^ ]', x)) for x in line) + n > 60:
                out.append({'time': round(t_first + latency, 3), 'frequency': int(round(tr.freq(tx['station'], t_first))),
                            'text': ' '.join(line), 'channel': tx['station']})
                line, t_first = [], None
            if t_first is None:
                t_first = chars[k][1]
            line.append(w)
            k += n
        if line:
            out.append({'time': round(t_first + latency, 3), 'frequency': int(round(tr.freq(tx['station'], t_first))),
                        'text': ' '.join(line), 'channel': tx['station']})
    return out


def selftest(directory):
    tr_path = sorted(glob.glob(os.path.join(directory, '*.truth.json')))
    if not tr_path:
        sys.exit('%s: no *.truth.json (make one with tools/iqgen.py)' % directory)
    tr = Truth(tr_path[0])
    rng = np.random.default_rng(5)
    base = oracle(tr)
    ok = True

    def run(name, lines, check):
        nonlocal ok
        rep = score(tr, load_lines([json.dumps(x) for x in lines], tr))
        sm = summarise([rep])
        o = sm['overall']
        good = check(o, sm)
        ok &= good
        print('%-44s CER %5.1f %%  +sp %5.1f %%  recall %3.0f %%  false %4d  dup %4d  %s' % (
            name, 100 * o['cer'], 100 * o['cer_sp'], 100 * o['recall'], sum(sm['false_chars'].values()),
            sm['duplicate_chars'], 'ok' if good else 'FAILED'))

    def spoil(text, p):
        out = []
        for c in text:
            if c != ' ' and rng.random() < p:
                c = 'ETIANMSURWDKGOHVF'[int(rng.integers(17))]
            out.append(c)
        return ''.join(out)

    run('the truth itself', base, lambda o, s: o['cer'] == 0 and o['cer_sp'] == 0 and o['recall'] == 1)
    run('the truth, 3 s late', [dict(x, time=x['time'] + 3) for x in base], lambda o, s: o['cer'] == 0)
    run('the truth, 5 Hz high', [dict(x, frequency=x['frequency'] + 5) for x in base], lambda o, s: o['cer'] == 0)
    run('the truth, 20 Hz high (QSO partners can swap)', [dict(x, frequency=x['frequency'] + 20) for x in base],
        lambda o, s: o['cer'] < 0.01)
    run('the truth, 60 Hz high', [dict(x, frequency=x['frequency'] + 60) for x in base],
        lambda o, s: o['recall'] < 0.1 and sum(s['false_chars'].values()) > 0)
    run('10 % of characters changed', [dict(x, text=spoil(x['text'], 0.1)) for x in base],
        lambda o, s: 0.06 < o['cer'] < 0.12)
    run('every other line left out', base[::2], lambda o, s: 0.3 < o['cer'] < 0.7)
    run('each line twice, 3 Hz apart', base + [dict(x, frequency=x['frequency'] + 3, channel='d' + str(x['channel']))
                                             for x in base],
        lambda o, s: o['cer'] == 0 and s['duplicate_chars'] > 0)
    run('word spaces lost', [dict(x, text=x['text'].replace(' ', '')) for x in base],
        lambda o, s: o['cer'] == 0 and o['cer_sp'] > 0.1)
    junk = []
    for ob in tr.t['others'][:20]:
        junk.append({'time': 5.0, 'frequency': ob['freq_hz'] + (20 if ob['kind'] == 'ft8' else 0), 'text': 'EEE TTT'})
    junk.append({'time': 30.0, 'frequency': tr.center + 0.49 * tr.rate - 50, 'text': 'E T E T'})
    run('truth plus junk on other signals and noise', base + junk,
        lambda o, s: o['cer'] == 0 and sum(s['false_chars'].values()) == sum(len(j['text'].replace(' ', ''))
                                                                              for j in junk))
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ main

def get_lines(tr, args):
    if args.lines:
        src = sys.stdin.read() if args.lines == '-' else open(args.lines).read()
        return load_lines(src, tr), None
    if args.standin:
        raw = standin(tr, args.build, args.jobs)
        text = '\n'.join(json.dumps(x) for x in raw)
    elif args.run:
        cmd = args.run.replace('{wav}', shlex.quote(tr.wav)) if '{wav}' in args.run else args.run + ' ' + \
            shlex.quote(tr.wav)
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if p.returncode:
            sys.stderr.write('%s: exit status %d\n%s' % (cmd, p.returncode, p.stderr[-2000:]))
        text = p.stdout
    else:
        sys.exit('give LINES.jsonl, --run CMD or --standin')
    return load_lines(text, tr), text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('truth', nargs='?')
    ap.add_argument('lines', nargs='?', help='JSON Lines file, or - for stdin')
    ap.add_argument('--run', metavar='CMD', help='skimmer command; {wav} is replaced by the recording (else appended)')
    ap.add_argument('--standin', action='store_true', help='iqextract + vail_decode -a around every station')
    ap.add_argument('--suite', metavar='DIR', help='score every *.truth.json in DIR')
    ap.add_argument('--selftest', metavar='DIR', help='check the scorer on the first truth in DIR')
    ap.add_argument('--build', default=os.path.join(ROOT, 'build'), help='where vail_decode is (stand-in)')
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--tol', type=float, default=25.0, help='frequency tolerance, Hz (default 25)')
    ap.add_argument('--lock', type=int, default=3, help='characters a transmission may lose at its start (default 3)')
    ap.add_argument('--report', metavar='OUT.json', help='write the full report')
    ap.add_argument('--save-lines', metavar='DIR', help='keep the lines that --run or --standin produced')
    ap.add_argument('--show', action='store_true', help='print every transmission and false line')
    args = ap.parse_args()
    if args.selftest:
        return selftest(args.selftest)
    paths = sorted(glob.glob(os.path.join(args.suite, '*.truth.json'))) if args.suite else [args.truth]
    if not paths or not paths[0]:
        ap.error('give TRUTH.json or --suite DIR')
    reps = []
    for p in paths:
        tr = Truth(p)
        lines, raw = get_lines(tr, args)
        if raw is not None and args.save_lines:
            os.makedirs(args.save_lines, exist_ok=True)
            with open(os.path.join(args.save_lines, os.path.basename(p).replace('.truth.json', '.jsonl')), 'w') as f:
                f.write(raw.rstrip('\n') + '\n')
        rep = score(tr, lines, args.tol, args.lock)
        rep['summary'] = summarise([rep])
        reps.append(rep)
        print_summary('%s (%s): %d lines, %d matched' % (rep['file'], rep['scenario'], rep['lines'],
                                                           rep['lines_matched']), rep['summary'])
        if args.show:
            for x in rep['transmissions']:
                print('  %s %s %6.1f-%6.1f  %d/%d right, %d errors\n      ref: %s\n      hyp: %s' % (
                    x['id'], x['station'], x['start_s'], x['end_s'], x['right'], x['n'], x['sub'] + x['ins'] + x['del'],
                    x['ref'], x['hyp']))
            for x in rep['false_lines']:
                print('  false %-8s %7.1f s %10.0f Hz  %s' % (x['kind'], x['time'], x['frequency'], x['text']))
        print()
    total = summarise(reps)
    if len(reps) > 1:
        print_summary('all %d files' % len(reps), total)
    if args.report:
        with open(args.report, 'w') as f:
            json.dump({'files': reps, 'summary': total}, f, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
