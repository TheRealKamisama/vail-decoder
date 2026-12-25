/* SPDX-License-Identifier: GPL-3.0-or-later */
/* LNG — language model of the joint decoder (see lng.h).
 *
 * A mixture of two models. The first is a character n-gram with interpolated smoothing, kept as a trie: LNG_TRIE has its
 * entries breadth first, each entry's children together and in the order of their parents, so that only their number is
 * stored. An entry is a string of characters; as a context it holds what is left for the next shorter one (its string
 * without the first character), as a character after its parent its own share of the probability. The second model knows only
 * the shape of the word so far: letter, digit, slash or stop for each of its last LNG_SHAPE_LEN characters.
 *
 * That is for text. In code groups any letter is as likely as any other, so there is a second mixture, of that and of a model
 * which has the shape's probability for the kind of character, and none is likelier than another of its kind. How much each
 * counts follows from the text so far: the state keeps the log-odds of groups against text, in LNG_ODDS steps. */
#include <math.h>
#include <string.h>
#include "lng.h"
#include "lng_table.h"

#define SYM(i)   ((int)(LNG_TRIE[i] & 63))
#define P(i)     (LNG_TRIE[i] >> 6 & 255)
#define REST(i)  (LNG_TRIE[i] >> 14 & 255)
#define KIDS(i)  ((int)(LNG_TRIE[i] >> 22))
#define START    (LNG_N)            /* the symbol before an over; only ever context */
#define SHAPE_TOP (1 << 2 * LNG_SHAPE_LEN)
#define STATE(node, shape) ((LngState)(node) << 8 | (shape))
#define NODE(s)  ((uint32_t)(s) >> 8 & 0x3FFFF)
#define ODDS(s)  ((s) >> 26 & 7)

#ifndef LNG_ODDS_LEAST
#define LNG_ODDS_LEAST -6.5f        /* those log-odds, nats: at least this, ... */
#endif
#ifndef LNG_ODDS_STEP
#define LNG_ODDS_STEP  1.5f         /* ... in steps of this, ... */
#endif
#define LNG_ODDS       8            /* ... so many, ... */
#ifndef LNG_ODDS_FIRST
#define LNG_ODDS_FIRST 1            /* ... from this one on as an over begins */
#endif

static uint32_t first[LNG_NODES];   /* first child */
static uint32_t shorter[LNG_NODES]; /* the entry of the string without its first character */
static uint8_t shapeNext[LNG_SHAPES][4];
static float shapeP[LNG_SHAPES][LNG_N], expq[256];
static float anyP[LNG_SHAPES][5];   /* of a character of each kind, and of the word's end, in code groups */
static float groupsP[LNG_ODDS];     /* how likely groups are at each of the log-odds */
static int ready;

static int child(uint32_t i, int sym)      /* -1: none; children stand in the order of their symbols */
{
    int lo = 0, hi = KIDS(i) - 1;
    while (lo <= hi) {
        int m = (lo + hi) >> 1, s = SYM(first[i] + m);
        if (s == sym) return (int)(first[i] + m);
        if (s < sym) lo = m + 1; else hi = m - 1;
    }
    return -1;
}

static int class_of(int sym) { return sym < 26 ? 0 : sym < 36 ? 1 : sym == 36 ? 2 : 3; }

/* a shape's code is its classes in base 4 behind a 1, or behind a 2 if the word began before them; a shape without a row of
 * its own is served by the same without its oldest class */
static int shape_row(int code)
{
    for (;;) {
        int lo = 0, hi = LNG_SHAPES - 1, n = 1;
        while (lo <= hi) {
            int m = (lo + hi) >> 1;
            if (LNG_SHAPE[m] == code) return m;
            if (LNG_SHAPE[m] < code) lo = m + 1; else hi = m - 1;
        }
        while (code >= 8 * n || (code >= 4 * n && code < 8 * n)) n *= 4;     /* n: the weight of the mark */
        if (n == 1) return 0;                                                 /* row 0 is the empty shape, code 1 */
        code = code % (n / 4) + 2 * (n / 4);
    }
}

void lng_init(void)
{
    uint32_t i, next = 1;
    int k, c;
    if (ready) return;
    for (i = 0; i < 256; i++) expq[i] = i == 255 ? 0.0f : expf(-(float)i / 16.0f);
    for (i = 0; i < LNG_NODES; i++) { first[i] = next; next += (uint32_t)KIDS(i); }
    shorter[0] = 0;
    for (i = 0; i < LNG_NODES; i++)
        for (k = 0; k < KIDS(i); k++) {
            uint32_t j = first[i] + (uint32_t)k, x = i;
            int s = -1;
            while (x) { x = shorter[x]; if ((s = child(x, SYM(j))) >= 0) break; }
            shorter[j] = s > 0 ? (uint32_t)s : 0;
        }
    for (k = 0; k < LNG_SHAPES; k++) {
        float sum = 0.0f;
        for (c = 0; c < 4; c++) {
            int code = LNG_SHAPE[k] * 4 + c;
            if (code >= 2 * SHAPE_TOP) code = code % SHAPE_TOP + 2 * SHAPE_TOP;
            shapeNext[k][c] = (uint8_t)shape_row(code);
        }
        for (c = 0; c < LNG_N; c++) sum += shapeP[k][c] = expq[LNG_SHAPE_P[k][c]];
        for (c = 0; c < LNG_N; c++) shapeP[k][c] /= sum;
        for (c = 0; c < LNG_N; c++) {
            const int of = c == LNG_END || class_of(c) == 2 ? 1 : c < 26 ? 26 : c < 36 ? 10 : LNG_END - 37;     /* its class */
            anyP[k][c == LNG_END ? 4 : class_of(c)] += shapeP[k][c] / (float)of;
        }
    }
    for (k = 0; k < LNG_ODDS; k++) groupsP[k] = 1.0f / (1.0f + expf(-(LNG_ODDS_LEAST + LNG_ODDS_STEP * (float)k)));
    ready = 1;
}

int lng_symbol(char c)
{
    const char *p = c ? strchr(LNG_SYMS, c) : NULL;
    return p ? (int)(p - LNG_SYMS) : -1;
}

static uint32_t with_children(uint32_t x)  /* an entry nothing follows says no more than a shorter one */
{
    while (x && !KIDS(x)) x = shorter[x];
    return x;
}

LngState lng_start(void)
{
    int s = child(0, START);
    return STATE(s < 0 ? 0 : with_children((uint32_t)s), 0) | (LngState)LNG_ODDS_FIRST << 26;
}

float lng_text(LngState s, int sym)
{
    uint32_t x = NODE(s);
    float p = 0.0f, left = 1.0f, w = LNG_SHAPE_W[s & 255] / 255.0f;
    for (;;) {
        int k = child(x, sym);
        if (k >= 0) p += left * expq[P(k)];
        left *= expq[REST(x)];
        if (!x) break;
        x = shorter[x];
    }
    return w * shapeP[s & 255][sym] + (1.0f - w) * (p + left / LNG_N);
}

LngState lng_next(LngState s, int sym)
{
    uint32_t x = NODE(s);
    float odds = LNG_ODDS_LEAST + LNG_ODDS_STEP * (float)ODDS(s)
                 + logf(anyP[s & 255][sym == LNG_END ? 4 : class_of(sym)] / lng_text(s, sym));
    int k, o = (int)floorf((odds - LNG_ODDS_LEAST) / LNG_ODDS_STEP + 0.5f);
    o = o < 0 ? 0 : o > LNG_ODDS - 1 ? LNG_ODDS - 1 : o;
    while ((k = child(x, sym)) < 0 && x) x = shorter[x];
    return STATE(with_children(k < 0 ? 0 : (uint32_t)k), sym == LNG_END ? 0 : shapeNext[s & 255][class_of(sym)]) | (LngState)o << 26;
}

void lng_probs(LngState s, float p[LNG_N])
{
    uint32_t x = NODE(s);
    const float *q = shapeP[s & 255], *any = anyP[s & 255];
    float left = 1.0f, w = LNG_SHAPE_W[s & 255] / 255.0f, sum = 0.0f, groups = groupsP[ODDS(s)];
    int i;
    memset(p, 0, LNG_N * sizeof *p);
    for (;;) {
        for (i = 0; i < KIDS(x); i++) {
            int c = SYM(first[x] + (uint32_t)i);
            if (c < LNG_N) p[c] += left * expq[P(first[x] + (uint32_t)i)];
        }
        left *= expq[REST(x)];
        if (!x) break;
        x = shorter[x];
    }
    for (i = 0; i < LNG_N; i++) sum += p[i] = w * q[i] + (1.0f - w) * (p[i] + left / LNG_N);
    for (i = 0; i < LNG_N; i++)                                /* the table is rounded */
        p[i] = (1.0f - groups) * p[i] / sum + groups * any[i == LNG_END ? 4 : class_of(i)];
}
