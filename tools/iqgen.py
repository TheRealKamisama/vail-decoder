#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic I/Q band recordings with a ground truth, for measuring a CW skimmer (docs/iq-bench.md).

  tools/iqgen.py -o OUT.wav [--scenario NAME] [--seed N] [--seconds S] [--rate HZ] [--center HZ] [--stations N]
                 [--snr LO:HI] [--wpm LO:HI] [--float] [--real-noise REC.wav [--real-noise-time T0:T1]
                 [--real-noise-band F0:F1]] [knobs ...]
  tools/iqgen.py --suite DIR [--rate HZ] [--seconds S] [--only NAME,...]     # the standard suite

Writes OUT.wav, 2-channel I/Q (I left, Q right; 16-bit by default, --float for 32-bit float), full scale 1.0, and
OUT.truth.json, which lists every transmission: station, RF frequency and drift, start and end, speed, SNR, impairments,
text, the time of every character and every key-down interval. The centre frequency is written in an HDSDR-style auxi
chunk and in the file name (..._14040000Hz.wav; added if OUT has none). A file over 4 GB is written as RF64.

SNR is the power of a signal (key down, averaged over its fading) over the power of the complex Gaussian noise in 2500 Hz:
SNR = A^2 / (N0 * 2500), with A the key-down amplitude and N0 the noise power per Hz (the noise's total power over the
sample rate). For a real (USB) receiver of any bandwidth this is the same number as tools/cwgen's -n. snr_local_db also
counts the noise humps, ripple or real band noise at the station's frequency during its transmissions.

Scenarios (--scenario): band (default: everything), clean, weak, crowded, fading, timing; --suite writes one file of each
with fixed seeds. Knobs override a scenario: --ft8 N, --rtty N, --psk N, --carriers N, --dc DB|off, --crashes PER_S,
--clicks PER_S, --humps N, --close P, --edge N, --allow-dc. The generator is deterministic for a given seed and options.
"""
import argparse
import datetime
import json
import math
import os
import re
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

GEN_VERSION = 1
SNR_BW = 2500.0
LOW_RATE = 8000.0           # every narrow-band signal is made at about this rate, then mixed up to the output rate

# ------------------------------------------------------------------------------------------------- Morse and text

MORSE = {
    'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.', 'G': '--.', 'H': '....', 'I': '..',
    'J': '.---', 'K': '-.-', 'L': '.-..', 'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
    'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-', 'Y': '-.--', 'Z': '--..',
    '0': '-----', '1': '.----', '2': '..---', '3': '...--', '4': '....-', '5': '.....', '6': '-....',
    '7': '--...', '8': '---..', '9': '----.', '/': '-..-.', '?': '..--..', '=': '-...-', '.': '.-.-.-', ',': '--..--',
    '<AR>': '.-.-.', '<SK>': '...-.-', '<KN>': '-.--.', '<BK>': '-...-.-', '<AS>': '.-...',
}
SYMBOL = re.compile(r'<[A-Z]{2}>|[^ ]')


def words_of(text):
    """'CQ DE K1ABC <AR>' -> [['C', 'Q'], ['D', 'E'], ['K', '1', 'A', 'B', 'C'], ['<AR>']]"""
    out = []
    for w in text.split():
        syms = SYMBOL.findall(w)
        for s in syms:
            if s not in MORSE:
                raise ValueError('no Morse code for %r in %r' % (s, text))
        out.append(syms)
    return out


# Callsigns: (weight, region, prefixes, digits, suffix lengths). Weights follow who is heard on HF CW.
CALLS = [
    (14, 'us', ['K', 'W', 'N'], '0123456789', (2, 3, 3)),
    (10, 'us', ['AA', 'AB', 'AC', 'AD', 'AE', 'AF', 'AG', 'AI', 'AJ', 'AK', 'KA', 'KB', 'KC', 'KD', 'KE', 'KF', 'KG',
                'KI', 'KJ', 'KK', 'KM', 'KN', 'KO', 'KQ', 'KS', 'KT', 'KU', 'KV', 'KW', 'KX', 'NA', 'NB', 'NC', 'ND',
                'NE', 'NF', 'NG', 'NI', 'NJ', 'NK', 'NM', 'NN', 'NO', 'NQ', 'NR', 'NS', 'NT', 'NU', 'NV', 'NW', 'NX',
                'WA', 'WB', 'WD', 'WN', 'WO', 'WS', 'WT', 'WU', 'WV', 'WW', 'WX', 'WY', 'WZ'], '0123456789', (1, 2, 3)),
    (3, 'ca', ['VE', 'VA'], '1234567', (2, 3)),
    (6, 'gb', ['G', 'M', '2E', 'GM', 'GW', 'MM', 'MW', 'GI'], '00344', (3,)),
    (10, 'de', ['DL', 'DJ', 'DK', 'DF', 'DG', 'DH', 'DM', 'DO', 'DB', 'DC'], '123456789', (2, 3, 3)),
    (4, 'fr', ['F'], '4568', (3,)),
    (5, 'it', ['I', 'IK', 'IZ', 'IW'], '12345678', (3,)),
    (3, 'es', ['EA', 'EB', 'EC'], '1234579', (2, 3)),
    (3, 'nl', ['PA', 'PD', 'PE'], '0123', (2, 3)),
    (2, 'be', ['ON'], '45678', (2, 3)),
    (5, 'pl', ['SP', 'SQ', 'SO'], '1234569', (2, 3)),
    (4, 'cz', ['OK', 'OL', 'OM'], '12', (2, 3)),
    (7, 'ru', ['UA', 'RA', 'RN', 'RW', 'RV', 'RZ', 'R', 'UB', 'RK'], '0134679', (2, 3)),
    (3, 'ua', ['UR', 'UT', 'US', 'UX'], '0123456789', (2, 3)),
    (5, 'jp', ['JA', 'JH', 'JR', 'JE', 'JF', 'JG', 'JI', 'JJ', '7K', '7L'], '0123456789', (3,)),
    (2, 'vk', ['VK'], '234567', (2, 3)),
    (1, 'zl', ['ZL'], '1234', (2, 3)),
    (2, 'br', ['PY', 'PU', 'PP'], '1234578', (2, 3)),
    (1, 'ar', ['LU'], '123456789', (2, 3)),
    (3, 'nordic', ['SM', 'SA', 'OH', 'LA', 'OZ', 'OF'], '0123456789', (2, 3)),
    (2, 'alpine', ['OE', 'HB9'], '123456789', (2, 3)),
    (3, 'east', ['HA', 'HG', '9A', 'S5', 'LZ', 'YO', 'YU', 'LY', 'YL', 'ES', 'EW', 'UN', 'SV', 'CT', 'EI', '4X'],
     '0123456789', (2, 3)),
    (1, 'dx', ['ZS', 'BG', 'BH', 'HL', 'DS', 'VU', 'XE', 'CE', 'KP4', 'KH6', 'KL7', '5B4', '9H1', 'A61', 'EA8', 'CT3',
               'JY', 'TA', '3B8', 'ZD7', 'VP8', 'FY', 'HK', 'CX', 'YV', 'OA', 'TI', 'HP', 'CO', 'V5', '9J'], '0123456789',
     (2, 3)),
]
NAMES = {
    'us': 'BOB JOHN MIKE TOM JIM DAVE JOE ED AL BILL GEORGE FRED KEN RON WALT RICK STEVE GARY LARRY DON CHUCK HANK '
          'PAUL MARK DAN JEFF SCOTT CHRIS RANDY DOUG KEITH PETE RAY ART BUD JACK SAM NED',
    'ca': 'BOB JOHN MIKE PIERRE ANDRE LUC DAVE KEN BRUCE DOUG GORD',
    'gb': 'NIGEL IAN COLIN DEREK GRAHAM ALAN KEITH DAVE STEVE PHIL ROGER NEIL MARTIN TONY GEOFF',
    'de': 'HANS PETER KLAUS UWE JUERGEN WOLF DIETER GUENTER HORST RALF FRANK THOMAS MICHA BERND HELMUT JENS',
    'fr': 'JEAN PIERRE MICHEL ALAIN PHIL PATRICK CHRISTIAN DANIEL BERNARD ERIC LUC',
    'it': 'PAOLO MARCO LUCA GIUSEPPE FRANCO MARIO GIANNI ROBERTO ANDREA ENZO SANDRO',
    'es': 'JOSE ANTONIO MANUEL JUAN PACO LUIS CARLOS JAVIER',
    'nl': 'JAN PIET KEES HENK WIM GERRIT BEN',
    'be': 'JAN LUC MARC DIRK PATRICK',
    'pl': 'JAN PIOTR MAREK TOMASZ ZBIGNIEW ADAM KRZYSZTOF',
    'cz': 'JIRI PAVEL KAREL MILAN PETR JAN',
    'ru': 'YURI IGOR OLEG SERGEI ALEX VLAD ANDREY DIMA VICTOR NIK BORIS SASHA',
    'ua': 'YURI IGOR OLEG SERGEI ALEX ANDRIY TARAS',
    'jp': 'TAKA HIRO KAZU YOSHI MASA AKI KEN SHIN TOSHI',
    'vk': 'BRUCE IAN COLIN PETER GRAHAM JOHN',
    'zl': 'BRUCE IAN JOHN MURRAY',
    'br': 'JOSE CARLOS PAULO JOAO RICARDO',
    'ar': 'JOSE CARLOS JUAN HECTOR',
    'nordic': 'LARS OLE PER BJORN ERIK JARI PEKKA KARI',
    'alpine': 'HANS FRANZ KURT SEPP MARKUS BEAT',
    'east': 'LACI ZOLI IVAN MARKO DRAGO NIKOLA PETER ALEX JONAS',
    'dx': 'JOHN ALEX ALI JOSE LEE KIM RAJ',
}
QTHS = {
    'us': ['DALLAS TX', 'AUSTIN TX', 'BOSTON MA', 'DENVER CO', 'OHIO', 'ATLANTA GA', 'SEATTLE WA', 'MAINE',
           'PHOENIX AZ', 'NR CHICAGO', 'TAMPA FL', 'IOWA', 'RENO NV', 'NJ', 'UTAH', 'NR NASHVILLE TN'],
    'ca': ['TORONTO', 'OTTAWA', 'VANCOUVER', 'MONTREAL', 'HALIFAX', 'CALGARY'],
    'gb': ['LONDON', 'LEEDS', 'BRISTOL', 'YORK', 'GLASGOW', 'CARDIFF', 'NR OXFORD'],
    'de': ['BERLIN', 'MUNICH', 'HAMBURG', 'KOELN', 'DRESDEN', 'BREMEN', 'KIEL', 'ESSEN', 'BONN', 'NR STUTTGART'],
    'fr': ['PARIS', 'LYON', 'NANTES', 'LILLE', 'BREST', 'NR TOULOUSE'],
    'it': ['ROMA', 'MILANO', 'TORINO', 'BOLOGNA', 'NAPOLI', 'NR FIRENZE'],
    'es': ['MADRID', 'VALENCIA', 'SEVILLA', 'BILBAO'],
    'nl': ['UTRECHT', 'LEIDEN', 'DELFT', 'NR AMSTERDAM'],
    'be': ['GENT', 'BRUGGE', 'LIEGE'],
    'pl': ['WARSZAWA', 'KRAKOW', 'GDANSK', 'POZNAN'],
    'cz': ['PRAHA', 'BRNO', 'PLZEN'],
    'ru': ['MOSCOW', 'KAZAN', 'OMSK', 'SAMARA', 'NR ST PETERSBURG'],
    'ua': ['KYIV', 'LVIV', 'ODESA'],
    'jp': ['TOKYO', 'OSAKA', 'NAGOYA', 'SAPPORO'],
    'vk': ['SYDNEY', 'PERTH', 'HOBART'],
    'zl': ['AUCKLAND', 'NELSON'],
    'br': ['SAO PAULO', 'RIO'],
    'ar': ['CORDOBA', 'ROSARIO'],
    'nordic': ['STOCKHOLM', 'OSLO', 'HELSINKI', 'AARHUS', 'TAMPERE'],
    'alpine': ['WIEN', 'GRAZ', 'BERN', 'ZURICH'],
    'east': ['ZAGREB', 'SOFIA', 'RIGA', 'VILNIUS', 'BUDAPEST', 'TALLINN'],
    'dx': ['CAPE TOWN', 'SEOUL', 'BEIJING', 'MEXICO CITY', 'SANTIAGO', 'NICOSIA'],
}
STATES = 'MA NH CT NY NJ PA OH MI IL WI MN IA MO TX OK KS CO AZ NM CA OR WA ID MT ND SD NE GA FL AL NC SC VA TN KY'.split()
RIGS = ['IC7300', 'K3', 'K4', 'KX2', 'KX3', 'FT991', 'TS590', 'FTDX10', 'IC705', 'IC7610', 'FT817', 'HOMEBREW', 'TS50',
        'K2', 'QCX', 'FTDX101']
ANTS = ['DIPOLE', 'VERTICAL', '3 EL YAGI', 'EFHW', 'LOOP', 'INV V', 'G5RV', 'HEX BEAM', 'LONG WIRE', 'DELTA LOOP']
WXS = ['SUNNY', 'CLDY', 'RAIN', 'SNOW', 'FOGGY', 'WINDY', 'CLEAR', 'OVERCAST']
CHAT = ['AGE HR IS {age} ES BEEN HAM SINCE {year}', 'RETIRED NOW ES ENJOY CW', 'TNX FER THE NICE REPORT',
        'UR SIG IS {rst2} WID SOME QSB', 'CONDX ARE {condx} TODAY', 'PSE QSL VIA LOTW', 'QSL VIA BURO OK',
        'NICE TO MEET U', 'MY XYL SENDS HER 73', 'I ALSO ENJOY {hobby}', 'SRI ABT THE QRM', 'OK {name} SOLID CPY',
        'FIRST QSO WID {cty} TODAY', 'WORKING ON A NEW ANT', 'ONLY {pwr}W HR TODAY', 'HAVE A GREAT WEEKEND',
        'TEMP HR IS {temp}C', 'BAND IS OPEN TO {cty}', 'PLS QRS', 'SKCC NR {skcc}', 'NEW KEY HR', 'QRL? ON TIME HR']
HOBBIES = ['HIKING', 'FISHING', 'GARDENING', 'SAILING', 'CHESS', 'GOLF', 'MUSIC', 'BIKING']
CONDX = ['GUD', 'FB', 'POOR', 'UP ES DN', 'VY GUD', 'NOISY']
CTYS = ['EU', 'JA', 'VK', 'USA', 'SA', 'AFRICA', 'ASIA']


class Text:
    """Texts that operators send: callsigns from real prefixes, QSOs, contests, POTA, rag-chew."""

    def __init__(self, rng):
        self.rng = rng
        self.used = set()
        w = np.array([c[0] for c in CALLS], float)
        self.cw = w / w.sum()

    def pick(self, seq):
        return seq[int(self.rng.integers(len(seq)))]

    def callsign(self):
        r = self.rng
        while True:
            _, region, prefixes, digits, lens = CALLS[int(r.choice(len(CALLS), p=self.cw))]
            pre = self.pick(prefixes)
            if pre[-1].isdigit() and len(pre) >= 3:        # HB9, KP4, 9H1: the digit is part of the prefix
                digit = ''
            else:
                digit = self.pick(digits)
            n = self.pick(lens)
            suf = ''.join(chr(65 + int(x)) for x in r.integers(0, 26, n))
            call = pre + digit + suf
            u = r.random()
            if u < 0.03:
                call += '/P'
            elif u < 0.045:
                call += '/QRP'
            elif u < 0.055:
                call += '/M'
            if call not in self.used:
                self.used.add(call)
                return call, region

    def operator(self):
        call, region = self.callsign()
        r = self.rng
        op = {'call': call, 'region': region, 'name': self.pick(NAMES[region].split()),
              'qth': self.pick(QTHS[region]), 'rig': self.pick(RIGS), 'ant': self.pick(ANTS),
              'pwr': self.pick(['5', '10', '50', '100', '100', '100', '400', '500', '1000']),
              'state': self.pick(STATES), 'zone': str(int(r.integers(1, 41))), 'itu': str(int(r.integers(1, 76))),
              'serial': int(r.integers(1, 400)), 'cut': r.random() < 0.3}
        if region == 'us':
            op['state'] = op['qth'].split()[-1] if len(op['qth'].split()[-1]) == 2 else self.pick(STATES)
        return op

    def rst(self, strong=True):
        return self.pick(['599', '599', '579', '589', '5NN', '579'] if strong else ['559', '449', '339', '569', '539'])

    def greet(self):
        return self.pick(['GM', 'GA', 'GE', 'GM', 'HI'])

    def cq(self, a):
        c = a['call']
        return self.pick(['CQ CQ CQ DE {c} {c} {c} K', 'CQ CQ DE {c} {c} K', 'CQ CQ CQ DE {c} {c} <AR>',
                          'CQ DX CQ DX DE {c} {c} K', 'CQ CQ CQ DE {c} {c} PSE K', 'CQ CQ DE {c} {c} {c} <AR> K',
                          'CQ {c} {c} K']).format(c=c)

    def chat(self, op, other):
        r = self.rng
        s = self.pick(CHAT)
        return s.format(age=int(r.integers(25, 88)), year=int(r.integers(1960, 2025)), rst2=self.rst(r.random() < 0.6),
                        condx=self.pick(CONDX), hobby=self.pick(HOBBIES), name=other['name'], cty=self.pick(CTYS),
                        pwr=op['pwr'], temp=int(r.integers(0, 35)), skcc=int(r.integers(100, 30000)))

    def qso(self, a, b, ragchew=False):
        """The overs of a QSO that a starts with a CQ: [(0 or 1, text)]"""
        r, A, B = self.rng, a['call'], b['call']
        ra, rb = self.rst(r.random() < 0.7), self.rst(r.random() < 0.7)
        overs = [(0, self.cq(a)),
                 (1, self.pick(['{A} DE {B} {B} K', '{A} DE {B} {B} <AR>', '{A} DE {B} {B} <KN>',
                                '{A} DE {B} {B} {B} K', '{B} {B}']).format(A=A, B=B))]
        x = ['{B} DE {A} {g} TNX FER CALL', 'UR RST {r} {r}', 'NAME {n} {n}', 'QTH {q} {q}', 'HW CPY? {B} DE {A} <KN>']
        overs.append((0, ' = '.join(x).format(A=A, B=B, g=self.greet(), r=ra, n=a['name'], q=a['qth'])))
        y = ['R R {A} DE {B} {g} {n2} TNX FER RPT', 'UR RST {r} {r}', 'NAME {n} {n}', 'QTH {q} {q}']
        if r.random() < 0.6 or ragchew:
            y.append('RIG {rig} PWR {p}W ANT {ant}')
        if r.random() < 0.5 or ragchew:
            y.append('WX {wx}')
        y.append('HW? {A} DE {B} <KN>')
        overs.append((1, ' = '.join(y).format(A=A, B=B, g=self.greet(), n2=a['name'], r=rb, n=b['name'], q=b['qth'],
                                             rig=b['rig'], p=b['pwr'], ant=b['ant'], wx=self.pick(WXS))))
        if ragchew:
            for k in range(2 * int(r.integers(1, 3))):
                me, other = (a, b) if k % 2 == 0 else (b, a)
                body = [self.chat(me, other) for _ in range(int(r.integers(3, 7)))]
                overs.append((k % 2, ' = '.join(['{O} DE {M} R FB {n}'.format(O=other['call'], M=me['call'],
                                                                              n=other['name'])] + body +
                                                 ['BTU {O} DE {M} <KN>'.format(O=other['call'], M=me['call'])])))
        z = ['R {B} DE {A} FB {n}', 'RIG HR {rig} ES ANT {ant}', 'TNX FER QSO ES HPE CUAGN', '73 {B} DE {A} <SK>']
        if r.random() < 0.5:
            z.insert(2, self.chat(a, b))
        overs.append((0, ' = '.join(z).format(A=A, B=B, n=b['name'], rig=a['rig'], ant=a['ant'])))
        overs.append((1, self.pick(['R TNX {n} 73 GL <SK> {A} DE {B} E E', 'TU {n} 73 <SK> E E',
                                    'R R 73 {n} GL <SK> {A} DE {B} TU']).format(A=A, B=B, n=a['name'])))
        if r.random() < 0.5:
            overs.append((0, self.pick(['E E', 'TU', '73 TU'])))
        return overs

    def exchange(self, op, kind):
        if kind == 'cqww':
            return op['zone']
        if kind == 'iaru':
            return op['itu']
        if kind == 'arrl':
            return op['state'] if op['region'] in ('us', 'ca') else self.pick(['100', 'KW', '500', '1K', '5TT'])
        n = op['serial']
        op['serial'] += 1
        s = '%d' % n if n >= 10 else '%03d' % n
        if op['cut']:
            s = s.replace('0', 'T').replace('9', 'N')
        return s

    def contest_cq(self, run):
        return self.pick(['CQ TEST {R} {R}', 'CQ {R} {R} TEST', 'TEST {R}', '{R} TEST', 'CQ TEST {R}']).format(
            R=run['call'])

    def contest_qso(self, run, caller, kind):
        R, X, r = run['call'], caller['call'], self.rng
        overs = [(1, self.pick(['{X}', '{X} {X}', '{X}']).format(X=X))]
        if r.random() < 0.15:                                   # a bad copy: runner asks again
            part = X[:int(r.integers(2, max(3, len(X))))]
            overs += [(0, part + '?'), (1, '{X} {X}'.format(X=X))]
        overs.append((0, '{X} 5NN {e}'.format(X=X, e=self.exchange(run, kind))))
        overs.append((1, self.pick(['TU 5NN {e}', '5NN {e}', 'R 5NN {e}', 'TU 5NN {e} {e}']).format(
            e=self.exchange(caller, kind))))
        overs.append((0, self.pick(['TU {R}', 'TU {R} TEST', 'TU', 'QSL TU', 'TU {R}']).format(R=R)))
        return overs

    def pota_cq(self, act):
        return self.pick(['CQ POTA CQ POTA DE {A} {A} K', 'CQ POTA DE {A} {A} K', 'QRZ POTA DE {A}',
                          'CQ SOTA CQ SOTA DE {A} {A} K']).format(A=act['call'])

    def pota_qso(self, act, h):
        A, H = act['call'], h['call']
        return [(1, self.pick(['{H}', '{H} {H}']).format(H=H)),
                (0, self.pick(['{H} TU UR {r} {r} {s} {s} BK', '{H} GM UR 5NN {s} BK', '{H} UR {r} {s} {s} BK']).format(
                    H=H, r=self.rst(False), s=act['state'])),
                (1, self.pick(['BK TU UR {r} {r} {s} {s} 73 BK', 'R R TU UR 5NN {s} 73 EE', 'BK TU 5NN {s} 73 E E']).format(
                    r=self.rst(), s=h['state'])),
                (0, self.pick(['TU 73 EE', 'EE', 'BK 73 TU EE {A}', 'TU {H} 73']).format(A=A, H=H))]

    def test(self, a):
        return self.pick(['VVV VVV DE {c} {c} <AR>', 'QRL? QRL? DE {c}', 'TEST DE {c} {c} <AR>', 'VVV DE {c} TEST',
                          'QRL? QRL?']).format(c=a['call'])


# ------------------------------------------------------------------------------------------------ keying

def keying_style(rng, style, wpm):
    """Timing parameters of one sender. u is the dot length in seconds (1.2 / WPM)."""
    st = {'style': style, 'wpm': wpm, 'u': 1.2 / wpm, 'dash': 3.0, 'weight': 0.0, 'jitter': 0.0,
          'letter': 3.0, 'word': 7.0, 'gap_jitter': 0.0, 'wander': 0.0}
    if style == 'keyer':
        st.update(dash=3.0, weight=float(rng.uniform(-0.08, 0.15)), jitter=float(rng.uniform(0.005, 0.03)),
                  letter=float(rng.uniform(2.8, 3.4)), word=float(rng.uniform(6.5, 8.0)),
                  gap_jitter=float(rng.uniform(0.0, 0.08)))
        if rng.random() < 0.35:                         # a computer keying: exact
            st.update(weight=0.0, jitter=0.0, letter=3.0, word=7.0, gap_jitter=0.0, style='keyer')
    elif style == 'hand':
        st.update(dash=float(rng.uniform(2.6, 3.6)), weight=float(rng.uniform(0.0, 0.3)),
                  jitter=float(rng.uniform(0.07, 0.16)), letter=float(rng.uniform(2.6, 4.5)),
                  word=float(rng.uniform(5.5, 10.0)), gap_jitter=float(rng.uniform(0.15, 0.3)),
                  wander=float(rng.uniform(0.03, 0.08)))
    elif style == 'bug':                                # automatic dots, hand-made dashes and gaps
        st.update(dash=float(rng.uniform(3.0, 4.2)), weight=float(rng.uniform(0.0, 0.15)),
                  jitter=float(rng.uniform(0.06, 0.12)), letter=float(rng.uniform(2.8, 4.2)),
                  word=float(rng.uniform(6.0, 9.0)), gap_jitter=float(rng.uniform(0.12, 0.25)),
                  wander=float(rng.uniform(0.02, 0.05)), bug_dot=float(rng.uniform(0.75, 1.0)))
    elif style == 'farnsworth':                         # characters at char_wpm, spacing stretched to wpm overall
        c = float(min(30.0, max(wpm + 5.0, rng.uniform(18.0, 26.0))))
        ta = (60.0 * c - 37.2 * wpm) / (wpm * c)       # ARRL: extra delay per 5-letter word, seconds
        uc = 1.2 / c
        st.update(u=uc, char_wpm=c, letter=3.0 + 3.0 * ta / 19.0 / uc, word=7.0 + 7.0 * ta / 19.0 / uc,
                  jitter=float(rng.uniform(0.0, 0.02)))
    return st


def key_over(words, st, rng, rise):
    """Key closures a[] and openings b[] (seconds from the start of the over) and each symbol's (sym, first a, last b)."""
    u, w = st['u'], st['weight']
    jit, gj, wander = st['jitter'], st['gap_jitter'], st['wander']
    min_gap = max(0.3 * u, rise + 0.002)
    a, b, chars = [], [], []
    t, z = 0.0, 0.0
    first = True
    for wi, word in enumerate(words):
        for si, sym in enumerate(word):
            if wander:
                z = 0.85 * z + wander * math.sqrt(1 - 0.85 ** 2) * rng.standard_normal()
            m = math.exp(z)
            if not first:
                g = (st['word'] if si == 0 else st['letter']) * u * m * (1 + gj * rng.standard_normal())
                t += max(g - w * u, min_gap)
            first = False
            t0 = t
            code = MORSE[sym]
            for ei, e in enumerate(code):
                if ei:
                    if st['style'] == 'bug' and code[ei - 1] == '.':
                        g = st['bug_dot'] * u
                    else:
                        g = u * m * (1 + 1.5 * jit * rng.standard_normal())
                    t += max(g - w * u, min_gap)
                if e == '.':
                    d = st['bug_dot'] * u if st['style'] == 'bug' else u * m * (1 + jit * rng.standard_normal())
                else:
                    d = st['dash'] * u * m * (1 + jit * rng.standard_normal())
                d = max(d + w * u, 0.3 * u)
                a.append(t)
                b.append(t + d)
                t += d
            chars.append((sym, t0, t))
    return a, b, chars, t


# ------------------------------------------------------------------------------------------------ fading

class Rayleigh:
    """Complex Gaussian gain with a Gaussian Doppler spectrum (spread = 2 sigma, as in the CCIR/Watterson HF model),
    unit mean power over its span."""

    def __init__(self, rng, doppler, t0, t1, rate=20.0):
        n = int(math.ceil((t1 - t0) * rate)) + 64
        nf = 1 << int(math.ceil(math.log2(n)))
        x = rng.standard_normal(nf) + 1j * rng.standard_normal(nf)
        f = np.fft.fftfreq(nf, 1.0 / rate)
        sd = doppler / 2.0
        g = np.fft.ifft(np.fft.fft(x) * np.exp(-0.25 * (f / sd) ** 2))[:n]
        g /= math.sqrt(np.mean(np.abs(g) ** 2))
        self.t0, self.rate, self.g = t0, rate, g

    def __call__(self, t):
        x = (t - self.t0) * self.rate
        i = np.clip(x.astype(np.int64), 0, len(self.g) - 2)
        f = np.clip(x - i, 0.0, 1.0)
        return self.g[i] * (1 - f) + self.g[i + 1] * f


class Qsb:
    """Slow sinusoidal fading: the level swings depth_db peak to peak, unit mean power."""

    def __init__(self, rng, depth_db, period):
        self.depth, self.period, self.phase = depth_db, period, float(rng.uniform(0, 2 * math.pi))
        s = np.sin(np.linspace(0, 2 * math.pi, 1000, endpoint=False))
        self.norm = 1.0 / math.sqrt(np.mean(10 ** (depth_db * s / 10.0)))

    def __call__(self, t):
        return self.norm * 10 ** (self.depth / 40.0 * np.sin(2 * math.pi * t / self.period + self.phase))


# ------------------------------------------------------------------------------------------------ signals
# Each signal is rendered as complex baseband around its own offset (Hz from the centre) at the low rate; the Mixer
# moves it into place. render(t) takes absolute times in seconds.

def overlaps(spans, t0, t1):
    return any(a < t1 and b > t0 for a, b in spans)


class CwStation:
    def __init__(self, sid, op, offset, amp, st, rise, hard, chirp, drift, fading):
        self.sid, self.op, self.offset, self.amp, self.st = sid, op, offset, amp, st
        self.rise, self.hard, self.chirp, self.drift, self.fading = rise, hard, chirp, drift, fading
        self.a = np.zeros(0)
        self.b = np.zeros(0)
        self.spans = []
        self.overs = []

    def add_over(self, a, b):
        self.a = np.concatenate([self.a, a])
        self.b = np.concatenate([self.b, b])
        o = np.argsort(self.a, kind='stable')
        self.a, self.b = self.a[o], self.b[o]
        self.spans.append((float(a[0]) - 0.05, float(b[-1]) + self.rise + 0.05))

    def render(self, t):
        out = np.zeros(len(t), np.complex128)
        if not len(self.a):
            return out
        i = np.searchsorted(self.a, t, side='right') - 1
        on = i >= 0
        i = np.maximum(i, 0)
        d1 = t - self.a[i]
        d2 = t - self.b[i]
        r = self.rise
        rise = np.where(d1 >= r, 1.0, 0.5 - 0.5 * np.cos(np.pi * np.clip(d1, 0, r) / r))
        fall = np.where(d2 <= 0, 1.0, np.where(d2 >= r, 0.0, 0.5 + 0.5 * np.cos(np.pi * np.clip(d2, 0, r) / r)))
        env = np.where(on & (d1 >= 0), np.minimum(rise, fall), 0.0)
        k = np.nonzero(env > 0)[0]
        if not len(k):
            return out
        tk = t[k]
        ph = np.pi * self.drift * tk * tk
        if self.chirp:
            df, tau = self.chirp
            ph = ph + 2 * np.pi * df * tau * (1 - np.exp(-d1[k] / tau))
        g = self.amp * env[k]
        if self.fading is not None:
            g = g * self.fading(tk)
        out[k] = g * np.exp(1j * ph)
        return out


class Carrier:
    """A steady carrier (a spur, a birdie, the DC spike), with a slow drift and a little wander of level and phase."""

    def __init__(self, offset, amp, drift=0.0, wobble=0.0, rng=None, t1=0.0):
        self.offset, self.amp, self.drift, self.wobble = offset, amp, drift, wobble
        self.spans = [(-1e9, 1e9)]
        self.w = Rayleigh(rng, 0.05, -2.0, t1 + 2.0) if wobble else None

    def render(self, t):
        g = self.amp * np.exp(1j * np.pi * self.drift * t * t)
        if self.w is not None:
            g = g * (1.0 + self.wobble * self.w(t))
        return g


class Bursts:
    """A signal made of transmissions, each generated whole when first needed (FT8, RTTY, PSK31)."""

    def __init__(self, offset, fl):
        self.offset, self.fl = offset, fl
        self.tx = []            # (t0, t1, amp, make)
        self.cache = {}

    @property
    def spans(self):
        return [(t0, t1) for t0, t1, _, _ in self.tx]

    def render(self, t):
        out = np.zeros(len(t), np.complex128)
        lo, hi = t[0], t[-1]
        for j, (t0, t1, amp, make) in enumerate(self.tx):
            if t1 <= lo or t0 >= hi:
                if t1 <= lo:
                    self.cache.pop(j, None)
                continue
            if j not in self.cache:
                self.cache[j] = make()
            w = self.cache[j]
            n0 = int(round((t0 - lo) * self.fl))       # the sample of t at which w starts
            a, b = max(0, n0), min(len(t), n0 + len(w))
            if b > a:
                out[a:b] += amp * w[a - n0:b - n0]
        return out


def gfsk(rng, fl, tones, spacing, sym_s, nsym, bt):
    """An FT8/FT4-like burst: Gaussian-filtered continuous-phase FSK on random symbols, ramped ends. Unit power."""
    ns = int(round(sym_s * fl))
    sym = rng.integers(0, tones, nsym)
    f = np.repeat(sym * spacing, ns).astype(float)
    sig = math.sqrt(math.log(2)) / (2 * math.pi * bt / sym_s)        # Gaussian filter, BT product
    k = np.arange(-int(4 * sig * fl), int(4 * sig * fl) + 1) / fl
    h = np.exp(-0.5 * (k / sig) ** 2)
    h /= h.sum()
    pad = len(k)
    f = np.convolve(np.concatenate([np.full(pad, f[0]), f, np.full(pad, f[-1])]), h, 'same')[pad:-pad]
    ph = 2 * np.pi * np.cumsum(f) / fl
    env = np.ones(len(f))
    nr = max(1, ns // 8)
    ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(nr) / nr)
    env[:nr], env[-nr:] = ramp, ramp[::-1]
    return env * np.exp(1j * ph)


def rtty(rng, fl, seconds, shift=170.0, baud=45.45):
    """FSK at baud with 1 start, 5 data and 1.5 stop bits, random characters, idle mark between some. Unit power."""
    bits = []
    while len(bits) < seconds * baud:
        if rng.random() < 0.1:
            bits += [1] * int(rng.integers(2, 12))
        bits += [0] + list(rng.integers(0, 2, 5)) + [1.5]
    spb = fl / baud
    level = []
    for x in bits:
        n = 1.5 if x == 1.5 else 1.0
        level += [1.0 if x else -1.0] * int(round(n * spb))
    f = np.array(level[:int(seconds * fl)]) * shift / 2.0
    h = np.hanning(int(fl * 0.004) | 1)
    f = np.convolve(f, h / h.sum(), 'same')
    ph = 2 * np.pi * np.cumsum(f) / fl
    env = np.ones(len(f))
    nr = int(0.01 * fl)
    env[:nr] = np.linspace(0, 1, nr)
    env[-nr:] = np.linspace(1, 0, nr)
    return env * np.exp(1j * ph)


def psk31(rng, fl, seconds):
    """BPSK at 31.25 Bd: varicode-like random characters, cosine-shaped phase reversals. Unit power on average."""
    bits = [0] * 32
    while len(bits) < seconds * 31.25:
        n = int(rng.integers(1, 9))
        c = [1]
        while len(c) < n:
            c.append(1 if c[-1] == 0 else int(rng.integers(0, 2)))
        if c[-1] == 0:
            c.append(1)
        bits += c + [0, 0]
    bits += [0] * 32
    nsym = int(seconds * 31.25)
    bits = bits[:nsym]
    ns = fl / 31.25
    d = np.ones(nsym + 1)
    for i, x in enumerate(bits):
        d[i + 1] = -d[i] if x == 0 else d[i]
    t = np.arange(int(nsym * ns)) / ns
    k = np.minimum(t.astype(int), nsym - 1)
    frac = t - k
    prev, cur = d[k], d[k + 1]
    a = np.where(prev == cur, cur, prev * np.cos(np.pi * frac))
    a = a / math.sqrt(np.mean(a * a))
    return a.astype(np.complex128)


class RealNoise:
    """A quiet stretch of a real recording, moved to this tile of the band (see --real-noise)."""

    def __init__(self, bb, fl, offset, width, overlap, t_shift, scale):
        self.bb, self.fl, self.offset, self.scale = bb, fl, offset, scale
        self.width, self.overlap, self.t_shift = width, overlap, t_shift
        self.spans = [(-1e9, 1e9)]

    def render(self, t):
        n = (np.round(t * self.fl).astype(np.int64) + int(self.t_shift * self.fl)) % len(self.bb)
        return self.scale * self.bb[n]

    def mask(self, f):
        """power-complementary edges, so that neighbouring tiles add up to a flat floor"""
        lo = self.width / 2 - self.overlap / 2
        x = np.clip((np.abs(f) - lo) / self.overlap, 0, 1)
        return np.cos(0.5 * np.pi * x)


# ------------------------------------------------------------------------------------------------ noise shape

class NoiseShape:
    """The noise floor's shape over frequency and time: drifting Gaussian humps and a ripple, in dB over N0."""

    def __init__(self, rng, fs, humps, ripple_db):
        self.humps = []
        for _ in range(humps):
            self.humps.append({'center_hz': float(rng.uniform(-0.45, 0.45) * fs),
                               'width_hz': float(rng.uniform(1500, 6000)),
                               'peak_db': float(rng.uniform(1.5, 7.0)),
                               'drift_hz_per_min': float(rng.uniform(-600, 600)),
                               'swing_db': float(rng.uniform(0.5, 2.5)),
                               'swing_period_s': float(rng.uniform(40, 200)),
                               'swing_phase': float(rng.uniform(0, 2 * math.pi))})
        self.ripple = {'db': ripple_db, 'period_hz': float(rng.uniform(15000, 45000)),
                       'phase': float(rng.uniform(0, 2 * math.pi))} if ripple_db else None

    def __bool__(self):
        return bool(self.humps or self.ripple)

    def gain(self, f, t):
        """power gain over N0 at offsets f (Hz) and time t (s)"""
        g = np.ones_like(f, dtype=float)
        for h in self.humps:
            c = h['center_hz'] + h['drift_hz_per_min'] * t / 60.0
            pk = h['peak_db'] + h['swing_db'] * math.sin(2 * math.pi * t / h['swing_period_s'] + h['swing_phase'])
            g = g + (10 ** (pk / 10.0) - 1) * np.exp(-0.5 * ((f - c) / h['width_hz']) ** 2)
        if self.ripple:
            r = self.ripple
            g = g * 10 ** (r['db'] * np.sin(2 * math.pi * f / r['period_hz'] + r['phase']) / 10.0)
        return g


# ------------------------------------------------------------------------------------------------ output file

class IQWriter:
    """2-channel I/Q WAV, 16-bit or 32-bit float, an HDSDR-style auxi chunk; turned into RF64 when over 4 GB."""

    def __init__(self, path, rate, center, use_float, start_utc, seconds, force_rf64=False):
        self.path, self.use_float, self.force_rf64 = path, use_float, force_rf64
        self.f = open(path, 'wb')
        self.frames = 0
        self.clipped = 0
        bits = 32 if use_float else 16
        if use_float:
            fmt = struct.pack('<HHIIHHH', 3, 2, rate, rate * 8, 8, 32, 0)
        else:
            fmt = struct.pack('<HHIIHH', 1, 2, rate, rate * 4, 4, 16)
        self.bits = bits

        def systime(d):
            return struct.pack('<8H', d.year, d.month, (d.weekday() + 1) % 7, d.day, d.hour, d.minute, d.second,
                               d.microsecond // 1000)

        stop = start_utc + datetime.timedelta(seconds=seconds)
        auxi = (systime(start_utc) + systime(stop) + struct.pack('<IIIIiIIII', int(round(center)), rate, 0, rate, 0,
                                                                0, 0, 0, 0) + bytes(96))
        hdr = b'WAVE'
        hdr += b'JUNK' + struct.pack('<I', 28) + bytes(28)          # room for a ds64 chunk
        hdr += b'fmt ' + struct.pack('<I', len(fmt)) + fmt
        if use_float:
            self.fact_pos = 8 + len(hdr) + 8                  # hdr starts at byte 8, after 'RIFF' and its size
            hdr += b'fact' + struct.pack('<I', 4) + struct.pack('<I', 0)
        hdr += b'auxi' + struct.pack('<I', len(auxi)) + auxi
        self.data_pos = 8 + len(hdr) + 4
        hdr += b'data' + struct.pack('<I', 0)
        self.f.write(b'RIFF' + struct.pack('<I', 0) + hdr)

    def write(self, z):
        x = np.empty((len(z), 2), np.float32)
        x[:, 0] = z.real
        x[:, 1] = z.imag
        self.clipped += int(np.count_nonzero(np.abs(x) > 1.0))
        if self.use_float:
            self.f.write(x.astype('<f4').tobytes())
        else:
            self.f.write(np.clip(np.round(x * 32767.0), -32768, 32767).astype('<i2').tobytes())
        self.frames += len(z)

    def close(self):
        data = self.frames * (8 if self.use_float else 4)
        size = self.f.tell()
        rf64 = self.force_rf64 or size - 8 > 0xFFFFFFFF
        if rf64:
            self.f.seek(0)
            self.f.write(b'RF64' + struct.pack('<I', 0xFFFFFFFF) + b'WAVE')
            self.f.write(b'ds64' + struct.pack('<I', 28) + struct.pack('<QQQI', size - 8, data, self.frames, 0))
            self.f.seek(self.data_pos)
            self.f.write(struct.pack('<I', 0xFFFFFFFF))
        else:
            self.f.seek(4)
            self.f.write(struct.pack('<I', size - 8))
            self.f.seek(self.data_pos)
            self.f.write(struct.pack('<I', data))
        if self.use_float:
            self.f.seek(self.fact_pos)
            self.f.write(struct.pack('<I', min(self.frames, 0xFFFFFFFF)))
        self.f.close()
        return rf64


# ------------------------------------------------------------------------------------------------ the mixer

class Mixer:
    """Renders the band block by block. Each narrow-band signal is made at fl = fs / D (about 8 kHz) and moved into
    place in the frequency domain of an overlap-save block: its FFT is added to the block's spectrum at the signal's
    offset (whole bins; the remainder, under half a bin, is a phase ramp at the low rate), so the result is exact
    band-limited interpolation, phase-continuous across blocks. Noise is made at the full rate, shaped per second;
    impulses are added in the time domain."""

    LB = 65536            # low-rate block, about 8 s
    ML = 4096             # low-rate margin at each side, about 0.5 s

    def __init__(self, fs, comps, sigma, shape, impulses, seed, gauss=True):
        self.fs, self.gauss = fs, gauss
        self.D = max(1, int(round(fs / LOW_RATE)))
        self.fl = fs / self.D
        self.B, self.M = self.LB * self.D, self.ML * self.D
        self.H = self.B - 2 * self.M
        self.HL = self.LB - 2 * self.ML
        self.df = self.fl / self.LB                     # bin spacing, the same at both rates
        self.comps, self.sigma, self.shape, self.impulses, self.seed = comps, sigma, shape, impulses, seed
        f = (np.arange(self.LB) - self.LB // 2) * self.df
        x = np.clip((np.abs(f) - 0.80 * self.fl / 2) / (0.17 * self.fl / 2), 0, 1)
        self.mask = (0.5 + 0.5 * np.cos(np.pi * x)) * self.D
        self.fmask = f

    def block(self, k):
        """the samples [k * H, (k + 1) * H)"""
        B, M, H, LB = self.B, self.M, self.H, self.LB
        n0 = k * self.HL - self.ML
        s0 = k * H - M
        t = (n0 + np.arange(LB)) / self.fl
        X = np.zeros(B, np.complex128)
        for c in self.comps:
            if not overlaps(c.spans, t[0], t[-1]):
                continue
            x = c.render(t)
            if not np.any(x):
                continue
            kc = int(round(c.offset / self.df))
            ff = c.offset - kc * self.df
            if ff:
                x = x * np.exp(2j * np.pi * ff * t)
            Xc = np.fft.fftshift(np.fft.fft(x))
            Xc *= self.mask if not hasattr(c, 'mask') else c.mask(self.fmask) * self.D
            j0 = kc + B // 2 - LB // 2
            lo, hi = max(0, -j0), min(LB, B - j0)
            if hi <= lo:
                continue
            ph = np.exp(2j * np.pi * ((kc * s0) % B) / B)
            X[j0 + lo:j0 + hi] += Xc[lo:hi] * ph
        y = np.fft.ifft(np.fft.ifftshift(X))[M:M + H]
        y += self.noise(k)
        self.add_impulses(y, k * H)
        return y

    def noise(self, k):
        H, fs = self.H, self.fs
        if not self.gauss:                                # real band noise instead (a component)
            return np.zeros(H, np.complex128)
        rng = np.random.default_rng([self.seed, 1, k])
        n = (rng.standard_normal(H) + 1j * rng.standard_normal(H)) * (self.sigma / math.sqrt(2))
        if not self.shape:
            return n
        parts = max(1, int(round(H / fs)))
        edges = np.linspace(0, H, parts + 1).astype(int)
        for a, b in zip(edges[:-1], edges[1:]):
            f = np.fft.fftfreq(b - a, 1.0 / fs)
            tm = (k * H + (a + b) / 2) / fs
            n[a:b] = np.fft.ifft(np.fft.fft(n[a:b]) * np.sqrt(self.shape.gain(f, tm)))
        return n

    def add_impulses(self, y, s_start):
        fs, H = self.fs, len(y)
        for i, imp in enumerate(self.impulses):
            a = int(round(imp['t'] * fs)) - s_start
            n = int(imp['len_s'] * fs) + 1
            if a >= H or a + n <= 0:
                continue
            rng = np.random.default_rng([self.seed, 2, i])
            tt = np.arange(n) / fs
            env = np.zeros(n)
            for (dt, amp, tau) in imp['strokes']:
                d = tt - dt
                env += np.where(d >= 0, amp * (1 - np.exp(-np.maximum(d, 0) / imp['rise_s'])) *
                                np.exp(-np.maximum(d, 0) / tau), 0.0)
            w = (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * (self.sigma / math.sqrt(2)) * env
            lo, hi = max(0, a), min(H, a + n)
            y[lo:hi] += w[lo - a:hi - a]


# ------------------------------------------------------------------------------------------------ scenarios

SCENARIOS = {
    # everything a busy band has: the default
    'band': dict(stations=40, snr=(-15.0, 30.0, 'weak'), wpm=(12.0, 40.0),
                 styles={'keyer': 0.65, 'hand': 0.15, 'bug': 0.1, 'farnsworth': 0.1},
                 p_hard=0.08, p_chirp=0.08, p_drift=0.2, fading={'rayleigh': 0.25, 'qsb': 0.2},
                 groups={'qso': 0.3, 'ragchew': 0.08, 'cq': 0.2, 'contest': 0.2, 'pota': 0.15, 'test': 0.07},
                 close=0.2, edge=2, ft8=15, rtty=1, psk=2, carriers=6, comb=5, dc=10.0, crashes=0.08, clicks=0.3,
                 humps=3, ripple=0.7),
    'clean': dict(stations=20, snr=(10.0, 30.0, 'uniform'), wpm=(16.0, 32.0), styles={'keyer': 1.0},
                  p_hard=0.0, p_chirp=0.0, p_drift=0.0, fading={},
                  groups={'qso': 0.4, 'cq': 0.3, 'contest': 0.15, 'pota': 0.15},
                  close=0.0, edge=2, ft8=0, rtty=0, psk=0, carriers=0, comb=0, dc=None, crashes=0.0, clicks=0.0,
                  humps=0, ripple=0.0),
    'weak': dict(stations=30, snr=(-15.0, 3.0, 'uniform'), wpm=(14.0, 30.0), styles={'keyer': 0.8, 'hand': 0.2},
                 p_hard=0.0, p_chirp=0.0, p_drift=0.1, fading={'rayleigh': 0.15},
                 groups={'qso': 0.35, 'cq': 0.35, 'pota': 0.15, 'test': 0.15},
                 close=0.0, edge=2, ft8=0, rtty=0, psk=0, carriers=0, comb=0, dc=None, crashes=0.0, clicks=0.0,
                 humps=0, ripple=0.0),
    'crowded': dict(stations=70, snr=(-10.0, 30.0, 'weak'), wpm=(18.0, 40.0),
                    styles={'keyer': 0.85, 'hand': 0.05, 'bug': 0.1},
                    p_hard=0.05, p_chirp=0.03, p_drift=0.1, fading={'rayleigh': 0.1, 'qsb': 0.1},
                    groups={'contest': 0.45, 'qso': 0.25, 'cq': 0.15, 'pota': 0.15},
                    close=0.45, edge=4, ft8=0, rtty=0, psk=0, carriers=0, comb=0, dc=None, crashes=0.0, clicks=0.0,
                    humps=0, ripple=0.0),
    'fading': dict(stations=40, snr=(-5.0, 25.0, 'uniform'), wpm=(14.0, 34.0),
                   styles={'keyer': 0.75, 'hand': 0.15, 'bug': 0.1},
                   p_hard=0.0, p_chirp=0.25, p_drift=0.5, fading={'rayleigh': 0.5, 'qsb': 0.5},
                   groups={'qso': 0.35, 'ragchew': 0.15, 'cq': 0.25, 'pota': 0.15, 'test': 0.1},
                   close=0.1, edge=2, ft8=0, rtty=0, psk=0, carriers=0, comb=0, dc=None, crashes=0.0, clicks=0.0,
                   humps=0, ripple=0.0),
    'timing': dict(stations=40, snr=(0.0, 25.0, 'uniform'), wpm=(12.0, 40.0),
                   styles={'keyer': 0.15, 'hand': 0.4, 'bug': 0.25, 'farnsworth': 0.2},
                   p_hard=0.3, p_chirp=0.1, p_drift=0.1, fading={},
                   groups={'qso': 0.35, 'ragchew': 0.15, 'cq': 0.25, 'pota': 0.1, 'test': 0.15},
                   close=0.1, edge=2, ft8=0, rtty=0, psk=0, carriers=0, comb=0, dc=None, crashes=0.0, clicks=0.0,
                   humps=0, ripple=0.0),
}
# the standard suite: (scenario, seed, centre Hz)
SUITE = [('clean', 101, 14040000), ('weak', 102, 7025000), ('crowded', 103, 21030000), ('fading', 104, 10115000),
         ('timing', 105, 3545000), ('band', 106, 14040000)]

GROUP_SIZE = {'qso': 2, 'ragchew': 2, 'cq': 1, 'test': 1}
STYLE_WPM = {'keyer': (16, 40), 'hand': (12, 24), 'bug': (16, 30), 'farnsworth': (12, 16)}
GROUP_WPM = {'contest': (24, 40), 'pota': (16, 30), 'qso': (14, 30), 'ragchew': (12, 26), 'cq': (14, 34),
             'test': (14, 30)}


class Scenario:
    """Decides everything that is in the file before a sample is made."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.fs = cfg['rate']
        self.T = cfg['seconds']
        self.rng = np.random.default_rng([cfg['seed'], 0])
        self.text = Text(self.rng)
        self.n0 = 10 ** (cfg['noise_dbfs_hz'] / 10.0)          # noise power per Hz, full scale 1.0
        self.sigma = math.sqrt(self.n0 * self.fs)
        self.stations = []
        self.groups = []
        self.others = []
        self.occupied = []         # (lo, hi, kind) offsets kept clear of CW
        self.comps = []
        self.impulses = []
        self.notes = []

    def amp(self, snr_db):
        return math.sqrt(10 ** (snr_db / 10.0) * self.n0 * SNR_BW)

    # -------------------------------------------------------------------- non-CW signals
    def place_band(self, width, avoid_dc=True):
        """a free stretch [lo, lo + width] of offsets"""
        r, half = self.rng, self.fs / 2
        for _ in range(1000):
            lo = float(r.uniform(-half + 1500, half - 1500 - width))
            hi = lo + width
            if avoid_dc and lo < 1000 and hi > -1000:
                continue
            if any(lo < b + 600 and hi > a - 600 for a, b, _ in self.occupied):
                continue
            return lo
        raise RuntimeError('no room for a %d Hz signal' % width)

    def make_noncw(self):
        cfg, r, fl, T = self.cfg, self.rng, self.fs / max(1, int(round(self.fs / LOW_RATE))), self.T
        if cfg['dc'] is not None and cfg['dc'] != 'off':
            c = Carrier(0.0, self.amp(float(cfg['dc'])), 0.0, 0.15, np.random.default_rng([cfg['seed'], 5, 0]), T)
            self.comps.append(c)
            self.others.append({'kind': 'dc', 'offset_hz': 0.0, 'lo_hz': -25.0, 'hi_hz': 25.0,
                                'snr_db': float(cfg['dc']), 'start_s': 0.0, 'end_s': T})
        if cfg['ft8']:
            dial = self.place_band(3100)
            self.occupied.append((dial, dial + 3100, 'ft8'))
            slot0 = float(r.uniform(0, 15))
            for i in range(int(cfg['ft8'])):
                base = dial + float(r.uniform(200, 2950))
                parity = int(r.integers(0, 2))
                p_tx = float(r.uniform(0.6, 1.0))
                snr = float(r.uniform(-20, 10))
                sig = Bursts(base, fl)
                srng = np.random.default_rng([cfg['seed'], 6, i])
                spans = []
                k = -1
                while slot0 + 15 * k < T:
                    t_slot = slot0 + 15 * k
                    if k % 2 == parity and srng.random() < p_tx:
                        t0 = t_slot + 0.5 + float(np.clip(srng.normal(0.1, 0.25), -0.6, 1.0))
                        seed = int(srng.integers(1 << 30))
                        sig.tx.append((t0, t0 + 12.64, self.amp(snr),
                                       lambda seed=seed: gfsk(np.random.default_rng(seed), fl, 8, 6.25, 0.16, 79, 2.0)))
                        if t0 + 12.64 > 0 and t0 < T:
                            spans.append([round(max(0.0, t0), 3), round(min(T, t0 + 12.64), 3)])
                    k += 1
                self.comps.append(sig)
                self.others.append({'kind': 'ft8', 'offset_hz': base, 'lo_hz': base, 'hi_hz': base + 50.0,
                                    'snr_db': snr, 'spans': spans})
        for i in range(int(cfg['rtty'])):
            c = self.place_band(500) + 250
            self.occupied.append((c - 250, c + 250, 'rtty'))
            sig = Bursts(c, fl)
            srng = np.random.default_rng([cfg['seed'], 7, i])
            snr = float(r.uniform(0, 25))
            t, spans = float(srng.uniform(-20, 10)), []
            while t < T:
                d = float(srng.uniform(15, 60))
                seed = int(srng.integers(1 << 30))
                sig.tx.append((t, t + d, self.amp(snr), lambda seed=seed, d=d: rtty(np.random.default_rng(seed), fl, d)))
                if t + d > 0:
                    spans.append([round(max(0.0, t), 3), round(min(T, t + d), 3)])
                t += d + float(srng.uniform(5, 30))
            self.comps.append(sig)
            self.others.append({'kind': 'rtty', 'offset_hz': c, 'lo_hz': c - 85 - 60, 'hi_hz': c + 85 + 60,
                                'snr_db': snr, 'spans': spans, 'shift_hz': 170, 'baud': 45.45})
        for i in range(int(cfg['psk'])):
            c = self.place_band(200) + 100
            self.occupied.append((c - 100, c + 100, 'psk31'))
            sig = Bursts(c, fl)
            srng = np.random.default_rng([cfg['seed'], 8, i])
            snr = float(r.uniform(-5, 15))
            t, spans = float(srng.uniform(-20, 20)), []
            while t < T:
                d = float(srng.uniform(20, 60))
                seed = int(srng.integers(1 << 30))
                sig.tx.append((t, t + d, self.amp(snr), lambda seed=seed, d=d: psk31(np.random.default_rng(seed), fl, d)))
                if t + d > 0:
                    spans.append([round(max(0.0, t), 3), round(min(T, t + d), 3)])
                t += d + float(srng.uniform(5, 40))
            self.comps.append(sig)
            self.others.append({'kind': 'psk31', 'offset_hz': c, 'lo_hz': c - 40, 'hi_hz': c + 40, 'snr_db': snr,
                                'spans': spans})
        for i in range(int(cfg['carriers'])):
            c = self.place_band(60) + 30
            self.occupied.append((c - 30, c + 30, 'carrier'))
            snr = float(r.uniform(-3, 20))
            drift = float(r.choice([0.0, 0.0, r.uniform(-1, 1)]))
            self.comps.append(Carrier(c, self.amp(snr), drift / 60.0, 0.05, np.random.default_rng([self.cfg['seed'], 5, i + 1]), T))
            self.others.append({'kind': 'carrier', 'offset_hz': c, 'lo_hz': c - 25, 'hi_hz': c + 25, 'snr_db': snr,
                                'drift_hz_per_min': drift})
        if cfg['comb']:
            n = int(cfg['comb'])
            step = float(r.uniform(150, 400))
            lo = self.place_band(step * (n - 1) + 60, avoid_dc=False) + 30
            self.occupied.append((lo - 30, lo + step * (n - 1) + 30, 'comb'))
            for j in range(n):
                c = lo + j * step
                snr = float(r.uniform(-3, 15))
                self.comps.append(Carrier(c, self.amp(snr), 0.0, 0.0))
                self.others.append({'kind': 'carrier', 'offset_hz': c, 'lo_hz': c - 25, 'hi_hz': c + 25,
                                    'snr_db': snr, 'comb': True})
        if not cfg['allow_dc']:
            self.occupied.append((-300.0, 300.0, 'dc'))      # with the 300 Hz margin: no CW within 600 Hz of DC

    def make_impulses(self):
        cfg, r, T = self.cfg, np.random.default_rng([self.cfg['seed'], 9]), self.T
        t = 0.0
        while cfg['crashes'] > 0:
            t += float(r.exponential(1.0 / cfg['crashes']))
            if t >= T:
                break
            strokes = []
            for j in range(int(r.integers(1, 5))):
                strokes.append((float(r.uniform(0, 0.25)) if j else 0.0, 10 ** (float(r.uniform(6, 25)) / 20.0),
                                float(r.uniform(0.003, 0.04))))
            self.impulses.append({'kind': 'crash', 't': t, 'rise_s': float(r.uniform(0.0003, 0.002)),
                                  'strokes': strokes, 'len_s': max(s[0] + 6 * s[2] for s in strokes)})
        t = 0.0
        while cfg['clicks'] > 0:
            t += float(r.exponential(1.0 / cfg['clicks']))
            if t >= T:
                break
            tau = float(r.uniform(0.00005, 0.0005))
            self.impulses.append({'kind': 'click', 't': t, 'rise_s': 0.00002,
                                  'strokes': [(0.0, 10 ** (float(r.uniform(10, 32)) / 20.0), tau)], 'len_s': 8 * tau})

    # -------------------------------------------------------------------- CW
    def snr(self):
        lo, hi, shape = self.cfg['snr']
        u = float(self.rng.random())
        if shape == 'weak':                       # density falling linearly from lo to hi: many weak, few strong
            return hi - (hi - lo) * math.sqrt(u)
        return lo + (hi - lo) * u

    def new_station(self, op, gtype, role, offset):
        cfg, r = self.cfg, self.rng
        styles = cfg['styles']
        names = list(styles)
        style = names[int(r.choice(len(names), p=np.array([styles[k] for k in names]) / sum(styles.values())))]
        lo, hi = cfg['wpm']
        glo, ghi = GROUP_WPM.get(gtype, (lo, hi))
        slo, shi = STYLE_WPM[style]
        a, b = max(lo, glo, slo), min(hi, ghi, shi)
        if a > b:
            a, b = max(lo, slo), min(hi, shi)
        if a > b:
            a, b = lo, hi
        wpm = float(r.uniform(a, b))
        st = keying_style(r, style, wpm)
        hard = r.random() < cfg['p_hard']
        rise = float(r.uniform(0.0002, 0.0004)) if hard else float(r.uniform(0.002, 0.008))
        chirp = None
        if r.random() < cfg['p_chirp']:
            chirp = (float(r.choice([-1, 1]) * r.uniform(5, 40)), float(r.uniform(0.005, 0.04)))
        drift = float(r.uniform(-20, 20)) if r.random() < cfg['p_drift'] else float(r.normal(0, 0.7))
        fad, fading = None, None
        u = r.random()
        fr = cfg['fading']
        snr = self.snr()
        if u < fr.get('rayleigh', 0):
            d = float(r.uniform(0.1, 1.0))
            fad = {'kind': 'rayleigh', 'doppler_hz': round(d, 3)}
            fading = Rayleigh(np.random.default_rng([cfg['seed'], 3, len(self.stations)]), d, -60.0, self.T + 60.0)
        elif u < fr.get('rayleigh', 0) + fr.get('qsb', 0):
            depth, period = float(r.uniform(6, 20)), float(r.uniform(6, 40))
            fad = {'kind': 'qsb', 'depth_db': round(depth, 2), 'period_s': round(period, 2)}
            fading = Qsb(r, depth, period)
        sid = 'S%02d' % (len(self.stations) + 1)
        s = CwStation(sid, op, offset, self.amp(snr), st, rise, hard, chirp, drift / 60.0, fading)
        s.info = {'id': sid, 'call': op['call'], 'role': role, 'snr_db': round(snr, 2), 'wpm': round(wpm, 2),
                  'style': style, 'drift_hz_per_min': round(drift, 3), 'rise_ms': round(rise * 1000, 3),
                  'hard_keyed': bool(hard), 'fading': fad,
                  'chirp': {'hz': round(chirp[0], 2), 'tau_ms': round(chirp[1] * 1000, 2)} if chirp else None,
                  'keying': {k: (round(v, 4) if isinstance(v, float) else v) for k, v in st.items()
                             if k not in ('style', 'wpm')}}
        self.stations.append(s)
        return s

    def free_offset(self, close_to=None):
        r, half = self.rng, self.fs / 2
        for _ in range(5000):
            if close_to is not None:
                f = close_to + float(r.choice([-1, 1]) * r.uniform(40, 150))
            else:
                f = float(r.uniform(-half + 300, half - 300))
            if abs(f) > half - 300:
                continue
            if any(lo - 300 < f < hi + 300 for lo, hi, _ in self.occupied):
                continue
            if close_to is None and any(abs(f - g['offset']) < 700 for g in self.groups):
                continue
            if close_to is not None and any(abs(f - g['offset']) < 35 for g in self.groups):
                continue
            return f
        raise RuntimeError('the band is full: fewer stations or a higher rate')

    def edge_offset(self, side):
        r, half = self.rng, self.fs / 2
        for _ in range(1000):
            f = side * float(r.uniform(half - 2000, half - 300))
            if any(lo - 300 < f < hi + 300 for lo, hi, _ in self.occupied):
                continue
            if any(abs(f - g['offset']) < 700 for g in self.groups):
                continue
            return f
        return self.free_offset()

    def make_cw(self):
        cfg, r = self.cfg, self.rng
        n_target = int(cfg['stations'])
        gt = cfg['groups']
        names = list(gt)
        p = np.array([gt[k] for k in names], float)
        p /= p.sum()
        n_edge = int(cfg['edge'])
        count = 0
        while count < n_target:
            g = names[int(r.choice(len(names), p=p))]
            size = GROUP_SIZE.get(g, 0) or int(r.integers(3, 7) if g == 'contest' else r.integers(3, 6))
            size = min(size, n_target - count)
            if size < GROUP_SIZE.get(g, 1):
                g, size = 'cq', 1
            if g == 'qso' and size == 1:
                g = 'cq'
            idx = len(self.groups)
            if idx < n_edge:
                off = self.edge_offset(1 if idx % 2 == 0 else -1)
                close = None
            elif self.groups and r.random() < cfg['close']:
                other = self.groups[int(r.integers(len(self.groups)))]
                off = self.free_offset(close_to=other['offset'])
                close = other['id']
            else:
                off = self.free_offset()
                close = None
            gid = 'G%02d' % (idx + 1)
            group = {'id': gid, 'type': g, 'offset': off, 'close_to': close, 'stations': []}
            spread = {'qso': 25.0, 'ragchew': 25.0, 'contest': 70.0, 'pota': 60.0}.get(g, 0.0)
            for j in range(size):
                if j == 0:
                    o = off
                else:
                    o = off + float(np.clip(r.normal(0, spread), -2.2 * spread, 2.2 * spread))
                    if abs(o) > self.fs / 2 - 300:
                        o = off
                role = {'qso': ('qso_a', 'qso_b'), 'ragchew': ('qso_a', 'qso_b')}.get(g, None)
                if role:
                    role = role[j]
                else:
                    role = {'contest': ('runner', 'caller'), 'pota': ('activator', 'hunter')}.get(g, (g, g))[min(j, 1)]
                group['stations'].append(self.new_station(self.text.operator(), g, role, o))
            if close is not None:
                other = next(x for x in self.groups if x['id'] == close)
                group['t0'] = other['t0'] + float(r.uniform(-15, 15))
            else:
                group['t0'] = float(r.uniform(-60.0, 0.6 * self.T))
            self.groups.append(group)
            count += size
        for g in self.groups:
            self.schedule(g)
        # a station that the schedule left out of the file (a caller never reached) calls CQ on a frequency of its own
        for s in self.stations:
            if any(o['in_file'] for o in s.overs):
                continue
            old = next(g for g in self.groups if s in g['stations'])
            old['stations'].remove(s)
            off = self.free_offset()
            self.groups.append({'id': 'G%02d' % (len(self.groups) + 1), 'type': 'cq', 'offset': off, 'close_to': None,
                                'stations': [s], 't0': float(r.uniform(0, 0.6 * self.T))})
            s.offset, s.overs, s.spans = off, [], []
            s.a, s.b = np.zeros(0), np.zeros(0)
            s.info['role'] = 'cq'
            self.cq_loop(s, self.groups[-1]['t0'], self.T + 2.0)

    def send(self, s, t0, text):
        """key one over from t0; returns its end"""
        st = s.st
        a, b, chars, dur = key_over(words_of(text), st, self.rng, s.rise)
        a = np.array(a) + t0
        b = np.array(b) + t0
        half = s.rise / 2
        over = {'text': text, 'start': t0, 'a': a, 'b': b, 'chars': [(c, x + t0 + half, y + t0 + half) for c, x, y in chars],
                'wpm': st['wpm']}
        over['in_file'] = any(x >= 0 and y <= self.T for _, x, y in over['chars'])
        if b[-1] + s.rise > 0 and a[0] < self.T:
            s.add_over(a, b)
        s.overs.append(over)
        return t0 + dur + s.rise

    def cq_loop(self, s, t, t_end, max_n=1000):
        n = 0
        while t < t_end and n < max_n:
            t = self.send(s, t, self.text.cq(s.op) if s.info['role'] != 'test' else self.text.test(s.op))
            t += float(self.rng.uniform(2.0, 8.0))
            n += 1
        return t

    def schedule(self, g):
        r, T, txt = self.rng, self.T, self.text
        st = g['stations']
        t = g['t0']
        end = T + 2.0
        if g['type'] in ('cq', 'test'):
            self.cq_loop(st[0], t, end)
            return
        if g['type'] in ('qso', 'ragchew'):
            a, b = st
            for who, text in txt.qso(a.op, b.op, ragchew=g['type'] == 'ragchew'):
                t = self.send((a, b)[who], t, text) + float(r.uniform(0.8, 3.0))
                if t > end:
                    return
            self.cq_loop(a, t + float(r.uniform(1, 5)), end)
            return
        if g['type'] == 'contest':
            kind = txt.pick(['cqww', 'wpx', 'arrl', 'iaru'])
            g['contest'] = kind
            run, callers = st[0], st[1:]
            ci = 0
            while t < end:
                t = self.send(run, t, txt.contest_cq(run.op)) + float(r.uniform(0.3, 1.5))
                if ci < len(callers) and r.random() < 0.8:
                    for who, text in txt.contest_qso(run.op, callers[ci].op, kind):
                        t = self.send((run, callers[ci])[who], t, text) + float(r.uniform(0.15, 0.9))
                        if t > end:
                            return
                    ci += 1
                else:
                    t += float(r.uniform(1.0, 4.0))
            return
        if g['type'] == 'pota':
            act, hunters = st[0], st[1:]
            hi = 0
            while t < end:
                t = self.send(act, t, txt.pota_cq(act.op)) + float(r.uniform(0.5, 2.5))
                if hi < len(hunters) and r.random() < 0.75:
                    for who, text in txt.pota_qso(act.op, hunters[hi].op):
                        t = self.send((act, hunters[hi])[who], t, text) + float(r.uniform(0.4, 2.0))
                        if t > end:
                            return
                    hi += 1
                else:
                    t += float(r.uniform(2.0, 6.0))

    # -------------------------------------------------------------------- real noise
    def make_real_noise(self):
        cfg = self.cfg
        from iqwav import open_iq
        from iqextract import extract
        rec = open_iq(cfg['real_noise'])
        t0, t1 = cfg['real_noise_time'] or (0.0, rec.seconds)
        t1 = min(t1, rec.seconds)
        fl = self.fs / max(1, int(round(self.fs / LOW_RATE)))
        width, overlap = 6000.0, 400.0
        if cfg['real_noise_band']:
            f0, f1 = cfg['real_noise_band']
            mid = (f0 + f1) / 2.0 - rec.center if rec.center else (f0 + f1) / 2.0
            width = min(width, f1 - f0)
        else:
            mid = pick_quiet(rec, t0, t1, width)
        bb = extract(rec, mid, int(round(fl)), 0.0, width, t0, t1, complex_out=True)
        bb = np.asarray(bb, np.complex128)
        # the noise power per Hz of the stretch, measured inside the tile
        nfft = 4096
        nb = len(bb) // nfft
        w = np.hanning(nfft)
        P = np.abs(np.fft.fft(bb[:nb * nfft].reshape(nb, nfft) * w, axis=1)) ** 2 / (np.sum(w ** 2) * fl)
        f = np.fft.fftfreq(nfft, 1.0 / fl)
        inner = np.abs(f) < (width - 2 * overlap) / 2
        p_real = float(np.mean(P[:, inner]))
        scale = math.sqrt(self.n0 / p_real)
        tile = width - overlap - 200.0
        n_tiles = int(math.ceil(self.fs / tile)) + 1
        span = len(bb) / fl
        rng = np.random.default_rng([cfg['seed'], 10])
        for j in range(n_tiles):
            c = -self.fs / 2 + j * tile
            self.comps.append(RealNoise(bb, fl, c, tile, overlap, float(rng.uniform(0, span)), scale))
        self.real = {'file': os.path.abspath(cfg['real_noise']), 'start_s': round(t0, 3), 'end_s': round(t1, 3),
                     'band_hz': [round(rec.center + mid - width / 2), round(rec.center + mid + width / 2)],
                     'level_dbfs_hz_in_source': round(10 * math.log10(p_real), 2),
                     'gain_db': round(20 * math.log10(scale), 2), 'tile_hz': tile, 'tiles': n_tiles}

    def build(self):
        self.make_noncw()
        self.make_impulses()
        self.make_cw()
        self.comps.extend(self.stations)
        self.real = None
        if self.cfg['real_noise']:
            self.make_real_noise()
        self.shape = NoiseShape(np.random.default_rng([self.cfg['seed'], 4]), self.fs, int(self.cfg['humps']),
                                float(self.cfg['ripple']))


def pick_quiet(rec, t0, t1, width):
    """offset from the centre of the quietest stretch `width` wide: no carriers or signals, floor near the median"""
    fs, nfft = rec.rate, 8192
    acc, n = None, 0
    for t in np.linspace(t0, max(t0, t1 - 2), 12):
        z = rec.read(int(t * fs), nfft * 8).astype(np.complex128)
        if len(z) < nfft * 8:
            continue
        P = np.mean(np.abs(np.fft.fftshift(np.fft.fft(z.reshape(8, nfft) * np.hanning(nfft), axis=1), axes=1)) ** 2, 0)
        acc = P if acc is None else acc + P
        n += 1
    f = (np.arange(nfft) - nfft // 2) * fs / nfft
    P = acc / n
    med = np.median(P)
    k = int(width / (fs / nfft))
    best, best_score = None, None
    for i in range(nfft // 32, nfft - nfft // 32 - k, k // 8):
        lo, hi = f[i], f[i + k]
        if lo < 1500 and hi > -1500:
            continue
        seg = P[i:i + k]
        score = np.max(seg) / np.median(seg) + 2 * abs(math.log(np.median(seg) / med))
        if best_score is None or score < best_score:
            best, best_score = (lo + hi) / 2, score
    return float(best)


# ------------------------------------------------------------------------------------------------ truth

def local_snr(sc, offset, spans, snr_db):
    """SNR against the noise that is really at offset during spans: humps, ripple (real noise is scaled to N0)"""
    if not sc.shape:
        return snr_db
    g = []
    for a, b in spans:
        for t in np.arange(max(0.0, a), min(sc.T, b), 1.0):
            g.append(float(sc.shape.gain(np.array([offset]), t)[0]))
    return snr_db - 10 * math.log10(np.mean(g)) if g else snr_db


def truth_of(sc, path, info):
    cfg, T, center = sc.cfg, sc.T, float(sc.cfg['center'])
    tx_list, st_list = [], []
    for s in sc.stations:
        tx_ids = []
        for o in s.overs:
            # o['chars'] has one (symbol, start, end) per symbol of o['text']; keep those keyed wholly inside the file
            flat = [wi for wi, w in enumerate(words_of(o['text'])) for _ in w]
            parts, chars, last = [], [], None
            for wi, ch in zip(flat, o['chars']):
                if ch[1] >= 0 and ch[2] <= T:
                    if last is not None and wi != last:
                        parts.append(' ')
                    parts.append(ch[0])
                    chars.append(ch)
                    last = wi
            if not chars:
                continue
            half = s.rise / 2
            kd = [[round(float(x) + half, 4), round(float(y) + half, 4)] for x, y in zip(o['a'], o['b'])
                  if x + half >= 0 and y + half <= T]
            trunc = None
            if len(chars) < len(o['chars']):
                trunc = 'start' if o['chars'][0][1] < 0 else 'end'
            t_start, t_end = chars[0][1], chars[-1][2]
            tid = 'T%03d' % (len(tx_list) + 1)
            tx_ids.append(tid)
            tx_list.append({'id': tid, 'station': s.sid, 'call': s.op['call'], 'kind': 'cw',
                            'freq_hz': round(center + s.offset + s.drift * (t_start + t_end) / 2, 1),
                            'start_s': round(t_start, 4), 'end_s': round(t_end, 4), 'wpm': round(o['wpm'], 2),
                            'text': ''.join(parts), 'full_text': o['text'], 'truncated': trunc,
                            'chars': [[c, round(x, 4), round(y, 4)] for c, x, y in chars], 'keydown': kd})
        if not tx_ids:
            continue
        info_s = dict(s.info)
        spans = [(tx['start_s'], tx['end_s']) for tx in tx_list if tx['station'] == s.sid]
        info_s.update({'offset_hz': round(s.offset, 2), 'f0_hz': round(center + s.offset, 2),
                       'group': next(g['id'] for g in sc.groups if s in g['stations']),
                       'snr_local_db': round(local_snr(sc, s.offset, spans, s.info['snr_db']), 2),
                       'edge_hz': round(sc.fs / 2 - abs(s.offset), 1), 'transmissions': tx_ids,
                       'op': {k: s.op[k] for k in ('name', 'qth', 'region')}})
        st_list.append(info_s)
    # the nearest other CW station on the air at the same time, and the impairment tags
    by_id = {s['id']: s for s in st_list}
    spans = {s['id']: [(tx['start_s'], tx['end_s']) for tx in tx_list if tx['station'] == s['id']] for s in st_list}
    for s in st_list:
        near = None
        for o in st_list:
            if o is s:
                continue
            if any(a < d and c < b for a, b in spans[s['id']] for c, d in spans[o['id']]):
                d = abs(o['offset_hz'] - s['offset_hz'])
                near = d if near is None else min(near, d)
        s['nearest_cw_hz'] = None if near is None else round(near, 1)
        tags = [s['style']]
        if s['fading']:
            tags.append(s['fading']['kind'])
        if s['chirp']:
            tags.append('chirp')
        if s['hard_keyed']:
            tags.append('clicks')
        if abs(s['drift_hz_per_min']) >= 5:
            tags.append('drift')
        if near is not None and near <= 150:
            tags.append('close')
        if s['edge_hz'] <= 2000:
            tags.append('edge')
        g = next(g for g in sc.groups if g['id'] == s['group'])
        s['activity'] = g['type']
        if len(g['stations']) > 1:
            tags.append('shared')            # other stations of its QSO or pile-up take turns near its frequency
        s['impairments'] = tags
    for tx in tx_list:
        tx['impairments'] = by_id[tx['station']]['impairments']
        tx['snr_db'] = by_id[tx['station']]['snr_db']
    others = []
    for o in sc.others:
        x = dict(o)
        x['freq_hz'] = round(center + o['offset_hz'], 1)
        x['lo_freq_hz'] = round(center + o['lo_hz'], 1)
        x['hi_freq_hz'] = round(center + o['hi_hz'], 1)
        others.append(x)
    imps = [{'kind': i['kind'], 't': round(i['t'], 4), 'len_ms': round(i['len_s'] * 1000, 2),
             'peak_db': round(20 * math.log10(max(s[1] for s in i['strokes'])), 1), 'strokes': len(i['strokes'])}
            for i in sc.impulses]
    groups = [{'id': g['id'], 'type': g['type'], 'freq_hz': round(center + g['offset'], 1), 'close_to': g['close_to'],
               'contest': g.get('contest'), 'stations': [s.sid for s in g['stations'] if s.sid in by_id]}
              for g in sc.groups]
    return {
        'format': 'vail-iqgen-truth', 'version': GEN_VERSION, 'file': os.path.basename(path),
        'scenario': cfg['scenario'], 'seed': cfg['seed'], 'rate': sc.fs, 'center_hz': center, 'seconds': T,
        'sample_format': 'float32' if cfg['float'] else 'int16',
        'snr_definition': 'key-down signal power (mean over fading) over the power of the complex Gaussian noise in '
                          '2500 Hz: A^2 / (N0 * 2500), N0 = noise power per Hz = noise total power / sample rate; '
                          'snr_local_db also counts the noise humps, ripple or real noise at the station',
        'times': 'seconds from the first sample; key-down intervals and character times are the 50% points of the '
                 'keying envelope (raised-cosine edges of rise_ms)',
        'noise': {'kind': 'real' if sc.real else 'gaussian', 'n0_dbfs_hz': cfg['noise_dbfs_hz'],
                  'n0_2500_dbfs': round(cfg['noise_dbfs_hz'] + 10 * math.log10(SNR_BW), 2),
                  'total_dbfs': round(10 * math.log10(sc.sigma ** 2), 2), 'real': sc.real,
                  'humps': sc.shape.humps, 'ripple': sc.shape.ripple},
        'stations': st_list, 'transmissions': tx_list, 'others': others, 'impulses': imps, 'groups': groups,
        'generated': info,
    }


# ------------------------------------------------------------------------------------------------ self-test

def selftest(rate, workdir):
    """Checks the SNR calibration: carriers and unfaded CW stations at known SNRs, measured in the written file."""
    from iqwav import open_iq
    from iqextract import extract
    cfg = dict(SCENARIOS['clean'])
    cfg.update(scenario='clean', seed=7, rate=rate, seconds=30.0, center=14040000.0, float=False,
               noise_dbfs_hz=-110.0, real_noise=None, real_noise_time=None, real_noise_band=None, allow_dc=False,
               stations=6, snr=(-10.0, 20.0, 'uniform'), styles={'keyer': 1.0}, groups={'cq': 1.0}, edge=0)
    sc = Scenario(cfg)
    sc.build()
    tones = [(-0.32 * rate, -10.0), (-0.24 * rate, 0.0), (-0.16 * rate, 10.0), (-0.07 * rate, 20.0)]
    for off, snr in tones:
        sc.comps.append(Carrier(off, sc.amp(snr)))
    path = os.path.join(workdir, 'selftest_%dHz.wav' % int(cfg['center']))
    mix = Mixer(rate, sc.comps, sc.sigma, sc.shape, sc.impulses, cfg['seed'])
    w = IQWriter(path, rate, cfg['center'], False, datetime.datetime(2026, 1, 1), cfg['seconds'])
    n_total, k = int(cfg['seconds'] * rate), 0
    while k * mix.H < n_total:
        w.write(mix.block(k)[:n_total - k * mix.H])
        k += 1
    w.close()
    truth = truth_of(sc, path, {})
    rec = open_iq(path)
    z = rec.read(0, rec.frames).astype(np.complex128)
    # the noise per Hz, from a periodogram away from every signal
    nfft = 1 << 14
    win = np.hanning(nfft)
    nb = len(z) // nfft
    P = np.mean(np.abs(np.fft.fft(z[:nb * nfft].reshape(nb, nfft) * win, axis=1)) ** 2, 0) / (np.sum(win ** 2) * rate)
    f = np.fft.fftfreq(nfft, 1.0 / rate)
    quiet = np.abs(f) > 1000
    for o in [o for o, _ in tones] + [s['offset_hz'] for s in truth['stations']]:
        quiet &= np.abs(f - o) > 1500
    n0 = float(np.mean(P[quiet]))
    print('noise per Hz: set %.2f dBFS, measured %.2f dBFS (over %.0f kHz)' % (
        cfg['noise_dbfs_hz'], 10 * math.log10(n0), quiet.sum() * rate / nfft / 1000))
    worst = abs(10 * math.log10(n0) - cfg['noise_dbfs_hz'])
    t = np.arange(len(z)) / rate
    for off, snr in tones:                  # a carrier's power: mixed to 0 Hz and averaged over the whole file
        p = abs(np.mean(z * np.exp(-2j * np.pi * off * t))) ** 2 - n0 * rate / len(z)
        m = 10 * math.log10(p / (n0 * SNR_BW))
        worst = max(worst, abs(m - snr))
        print('carrier at %+7.0f Hz: SNR set %+6.2f dB, measured %+6.2f dB' % (off, snr, m))
    for s in truth['stations']:
        bb = extract(rec, s['offset_hz'], 2000, 0.0, 200.0, 0.0, None, complex_out=True)
        ref = extract(rec, s['offset_hz'] + 3000.0, 2000, 0.0, 200.0, 0.0, None, complex_out=True)
        pn = float(np.mean(np.abs(ref) ** 2))
        on = []
        for tx in truth['transmissions']:
            if tx['station'] != s['id']:
                continue
            for a, b in tx['keydown']:
                i, j = int((a + 0.3 * (b - a)) * 2000), int((b - 0.3 * (b - a)) * 2000)
                on.append(np.abs(bb[i:j]) ** 2)
        a2 = float(np.mean(np.concatenate(on))) - pn
        m = 10 * math.log10(a2 / (n0 * SNR_BW))
        worst = max(worst, abs(m - s['snr_db']))
        print('CW %s at %+7.0f Hz: SNR set %+6.2f dB, measured %+6.2f dB (key-down power)' % (
            s['id'], s['offset_hz'], s['snr_db'], m))
    print('largest difference %.2f dB: %s' % (worst, 'ok' if worst < 0.5 else 'FAILED'))
    return 0 if worst < 0.5 else 1


# ------------------------------------------------------------------------------------------------ main

def out_paths(path, center):
    d, name = os.path.split(path)
    base, ext = os.path.splitext(name)
    if not ext:
        ext = '.wav'
    if not re.search(r'\d{4,11}\s*Hz', base, re.I):
        base += '_%dHz' % int(round(center))
    return os.path.join(d, base + ext), os.path.join(d, base + '.truth.json')


def generate(cfg, path, quiet=False):
    t_begin = time.time()
    wav, truth_path = out_paths(path, cfg['center'])
    sc = Scenario(cfg)
    sc.build()
    fs, T = sc.fs, sc.T
    n_total = int(round(T * fs))
    mix = Mixer(fs, sc.comps, sc.sigma, sc.shape, sc.impulses, cfg['seed'], gauss=sc.real is None)
    start = datetime.datetime(2026, 12, 8, 8, 0, 0) + datetime.timedelta(minutes=int(cfg['seed']) % 600)
    w = IQWriter(wav, fs, cfg['center'], cfg['float'], start, T, cfg.get('rf64', False))
    peak = 0.0
    k = 0
    while k * mix.H < n_total:
        y = mix.block(k)
        y = y[:n_total - k * mix.H]
        peak = max(peak, float(np.max(np.abs(y))))
        w.write(y)
        k += 1
        if not quiet:
            sys.stderr.write('\r%s: %.0f%%' % (os.path.basename(wav), 100.0 * min(1.0, k * mix.H / n_total)))
    rf64 = w.close()
    if not quiet:
        sys.stderr.write('\n')
    info = {'tool': 'tools/iqgen.py', 'seconds_to_make': round(time.time() - t_begin, 1), 'peak': round(peak, 4),
            'clipped_values': w.clipped, 'rf64': rf64, 'low_rate': mix.fl, 'start_utc': start.isoformat() + 'Z'}
    truth = truth_of(sc, wav, info)
    truth['config'] = {k: v for k, v in cfg.items()}
    with open(truth_path, 'w') as f:
        json.dump(truth, f, indent=1)
    if not quiet:
        nt = len(truth['transmissions'])
        print('%s: %d stations, %d transmissions, %d other signals, %d impulses, peak %.3f, %d clipped, %.1f s' % (
            wav, len(truth['stations']), nt, len(truth['others']), len(truth['impulses']), peak, w.clipped,
            time.time() - t_begin))
        print('%s' % truth_path)
    return wav, truth_path


def range_arg(s):
    a, b = s.split(':')
    return float(a), float(b)


def config(args, scenario=None, seed=None, center=None):
    name = scenario or args.scenario
    cfg = dict(SCENARIOS[name])
    cfg.update(scenario=name, seed=args.seed if seed is None else seed, rate=args.rate, seconds=args.seconds,
               center=args.center if center is None else center, float=args.float, noise_dbfs_hz=args.noise_dbfs_hz,
               real_noise=args.real_noise, real_noise_time=args.real_noise_time, real_noise_band=args.real_noise_band,
               allow_dc=args.allow_dc, rf64=args.rf64)
    if args.stations is not None:
        cfg['stations'] = args.stations
    if args.snr:
        cfg['snr'] = (args.snr[0], args.snr[1], cfg['snr'][2])
    if args.wpm:
        cfg['wpm'] = args.wpm
    for k in ('ft8', 'rtty', 'psk', 'carriers', 'comb', 'crashes', 'clicks', 'humps', 'close', 'edge', 'ripple'):
        v = getattr(args, k)
        if v is not None:
            cfg[k] = v
    if args.dc is not None:
        cfg['dc'] = None if args.dc == 'off' else float(args.dc)
    return cfg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-o', '--out', help='output WAV (the truth goes next to it as .truth.json)')
    ap.add_argument('--suite', metavar='DIR', help='write the standard suite into DIR')
    ap.add_argument('--only', help='with --suite: only these scenarios (comma-separated)')
    ap.add_argument('--scenario', default='band', choices=sorted(SCENARIOS))
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--seconds', type=float, default=120.0)
    ap.add_argument('--rate', type=int, default=96000)
    ap.add_argument('--center', type=float, default=14040000.0, help='centre frequency, Hz')
    ap.add_argument('--stations', type=int, help='CW stations')
    ap.add_argument('--snr', type=range_arg, help='CW SNR range in dB, LO:HI')
    ap.add_argument('--wpm', type=range_arg, help='CW speed range, LO:HI')
    ap.add_argument('--float', action='store_true', help='32-bit float samples instead of 16-bit')
    ap.add_argument('--noise-dbfs-hz', type=float, default=-110.0, help='noise power per Hz, dBFS (default -110)')
    ap.add_argument('--real-noise', metavar='REC', help='noise from a quiet stretch of this I/Q recording')
    ap.add_argument('--real-noise-time', type=range_arg, metavar='T0:T1', help='seconds of REC to use')
    ap.add_argument('--real-noise-band', type=range_arg, metavar='F0:F1', help='RF Hz of REC to use (default: picked)')
    ap.add_argument('--allow-dc', action='store_true', help='let CW stations sit within 300 Hz of the centre')
    ap.add_argument('--rf64', action='store_true', help='write RF64 even if under 4 GB')
    for k, h in (('ft8', 'FT8 signals'), ('rtty', 'RTTY signals'), ('psk', 'PSK31 signals'),
                 ('carriers', 'steady carriers'), ('comb', 'tones in a comb of spurs'), ('humps', 'noise humps')):
        ap.add_argument('--' + k, type=int, help=h)
    ap.add_argument('--crashes', type=float, help='static crashes per second')
    ap.add_argument('--clicks', type=float, help='broadband clicks per second')
    ap.add_argument('--close', type=float, help='share of groups put 40-150 Hz from another')
    ap.add_argument('--edge', type=int, help='groups within 2 kHz of the band edges')
    ap.add_argument('--ripple', type=float, help='noise floor ripple, dB')
    ap.add_argument('--dc', help='DC spike, dB (SNR in 2500 Hz), or off')
    ap.add_argument('-q', '--quiet', action='store_true')
    ap.add_argument('--selftest', metavar='DIR', help='check the SNR calibration on a file written into DIR')
    args = ap.parse_args()
    if args.selftest:
        os.makedirs(args.selftest, exist_ok=True)
        return selftest(args.rate, args.selftest)
    if args.suite:
        os.makedirs(args.suite, exist_ok=True)
        only = set(args.only.split(',')) if args.only else None
        for name, seed, center in SUITE:
            if only and name not in only:
                continue
            cfg = config(args, name, seed, center)
            generate(cfg, os.path.join(args.suite, name), args.quiet)
        return 0
    if not args.out:
        ap.error('give -o OUT.wav or --suite DIR')
    generate(config(args), args.out, args.quiet)
    return 0


if __name__ == '__main__':
    sys.exit(main())
