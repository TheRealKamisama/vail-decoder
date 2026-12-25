/* SPDX-License-Identifier: GPL-3.0-or-later */
/* JSD — joint sequence decoder (see jsd.h). */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "vail_internal.h"
#include "jsd.h"
#include "lng.h"

/* ---- tuning */
#ifndef JSD_BEAM
#define JSD_BEAM         12.0f      /* hypotheses this far (nats) below the best are dropped */
#endif
#ifndef JSD_MAX
#define JSD_MAX          3000       /* and at most this many are kept */
#endif
#ifndef JSD_FAR
#define JSD_FAR          40.0f      /* a few are kept up to this far below: so clear is no signal that what the model does not know, such as
                                     * the echo of a room, could not cost the right one more than the beam for a while (jsd_effort) */
#endif
#define JSD_LEAST        48         /* that limit is no lower than this (jsd_effort) */
#ifndef JSD_RUN_ON
#define JSD_RUN_ON       0.25f      /* part of the words that are followed by a letter gap: 5NN4 */
#endif
#ifndef JSD_STRAY
#define JSD_STRAY        0.001f     /* and part of the letters in a word that are followed by a word gap: N H7T */
#endif
#ifndef JSD_START
#define JSD_START        -5.5f      /* log probability per step that a transmission starts */
#endif
#ifndef JSD_Q_FADE
#define JSD_Q_FADE       1e-5f      /* fading: variance the carrier's change per step gains in a step, x the sender's power, ... */
#endif
#ifndef JSD_FADE_FORGET
#define JSD_FADE_FORGET  0.06f      /* ... and the part of that change that is gone after a step */
#endif
#ifndef JSD_FADE_SD
#define JSD_FADE_SD      0.02f      /* that change at first, standard deviation over the amplitude */
#endif
#ifndef JSD_LEARN
#define JSD_LEARN        0.05f      /* how fast a hypothesis learns the rate of the fading */
#endif
#ifndef JSD_QUICK_MAX
#define JSD_QUICK_MAX    1000.0f    /* which is at most this many times, and at least a quarter of, the usual */
#endif
#ifndef JSD_FORGET
#define JSD_FORGET       0.0004f    /* part of the carrier's estimate that is forgotten per step */
#endif
#ifndef JSD_Q_ROT
#define JSD_Q_ROT        5e-6f      /* variance the carrier's rotation per step gains in a step */
#endif
#ifndef JSD_ROT_SD
#define JSD_ROT_SD       0.05f      /* that rotation at first, standard deviation in rad: 0.75 Hz */
#endif
#ifndef JSD_LOOSE
#define JSD_LOOSE        0.15f      /* the level of a mark is judged by itself if the carrier was less certain than this */
#endif
#ifndef JSD_RESET
#define JSD_RESET        5.0f       /* cost of a jump of the carrier's phase, at the same strength */
#endif
#ifndef JSD_JUMP_VAR
#define JSD_JUMP_VAR     0.15f      /* variance of the sample's power then, x its power */
#endif
#ifndef JSD_STEP
#define JSD_STEP         5.0f       /* cost of a step of its amplitude alone, as a receiver's gain control makes them, ... */
#endif
#ifndef JSD_STEP_WIDTH
#define JSD_STEP_WIDTH   1.15f      /* ... by at most this either way, natural logarithm of the amplitude: 10 dB */
#endif
#ifndef JSD_LOST
#define JSD_LOST         12.0f      /* cost of a sample that has nothing to do with the carrier */
#endif
#ifndef JSD_QRM
#define JSD_QRM          9.0f       /* cost of something else that begins to be heard while the key is up; 0: there is no such thing */
#endif
#ifndef JSD_QRM_LEVEL
#define JSD_QRM_LEVEL    0.10f      /* its power is at most this part of the sender's */
#endif
#ifndef JSD_QRM_IIR
#define JSD_QRM_IIR      0.3f       /* how fast it is followed */
#endif
#ifndef JSD_HUM
#define JSD_HUM          10.0f      /* cost of noise that is louder than it is known to be while there is no signal, ... */
#endif
#ifndef JSD_HUM_IIR
#define JSD_HUM_IIR      0.08f      /* ... and how fast its level is followed */
#endif
#ifndef JSD_CLICK
#define JSD_CLICK        6.0f       /* cost of a click while there is no signal, besides the log of its power */
#endif
#ifndef JSD_ANEW
#define JSD_ANEW         5.0f       /* cost of a sender whose every mark starts at a phase of its own */
#endif
#ifndef JSD_WIDE
#define JSD_WIDE         4.5f       /* cost of a sender who sets the letters apart (Farnsworth spacing), ... */
#endif
#ifndef JSD_WIDE_BY
#define JSD_WIDE_BY      0.80f      /* ... which makes the gaps after letters and after words longer by this factor, its log, ... */
#endif
#ifndef JSD_WIDE_SD
#define JSD_WIDE_SD      0.35f      /* ... give or take */
#endif
#ifndef JSD_BRIEF
#define JSD_BRIEF        5.0f       /* cost of a sender with a hand for short dashes, ... */
#endif
#ifndef JSD_BRIEF_BY
#define JSD_BRIEF_BY     -0.46f     /* ... 1.9 dots long, ... */
#endif
#ifndef JSD_BRIEF_SD
#define JSD_BRIEF_SD     0.18f      /* ... give or take */
#endif
#ifndef JSD_ROOM
#define JSD_ROOM         6.0f       /* cost of an echo after every mark ... */
#endif
#ifndef JSD_ROOM_HEARD
#define JSD_ROOM_HEARD   15.0f      /* ... of a signal this much stronger than the noise, weaker ones do not let it be heard, ... */
#endif
#ifndef JSD_ECHO
#define JSD_ECHO         0.48f      /* ... its amplitude in the first step, x the mark's, before it is learned, ... */
#endif
#ifndef JSD_ECHO_SD
#define JSD_ECHO_SD      0.28f      /* ... give or take, ... */
#endif
#ifndef JSD_ECHO_LEAST
#define JSD_ECHO_LEAST   0.08f      /* ... and at least this much when it is known, ... */
#endif
#ifndef JSD_ECHO_LEFT
#define JSD_ECHO_LEFT    0.80f      /* ... and what is left of it a step later, ... */
#endif
#ifndef JSD_ECHO_VAR
#define JSD_ECHO_VAR     0.03f      /* ... which has this variance, x its power, ... */
#endif
#ifndef JSD_ECHO_NEW
#define JSD_ECHO_NEW     0.010f     /* ... and this, x the mark's power, ... */
#endif
#ifndef JSD_ECHO_FALL
#define JSD_ECHO_FALL    0.85f      /* ... which falls by this factor per step */
#endif
#ifndef JSD_ECHO_RISE
#define JSD_ECHO_RISE    0.40f      /* a mark is weaker as it begins, by this part of its echo to come, ... */
#endif
#ifndef JSD_ECHO_ATTACK
#define JSD_ECHO_ATTACK  0.50f      /* ... and what it lacks falls by this factor per step */
#endif
#ifndef JSD_CHIRP_SD
#define JSD_CHIRP_SD     0.35f      /* chirp: spread of senders' swings of phase at a mark's start (JsdTok.swing), rad */
#endif
#ifndef JSD_CHIRP
#define JSD_CHIRP        6.0f       /* a step costs a swing that does not fit it no more than this, nats */
#endif
#ifndef JSD_CHIRP_FALL
#define JSD_CHIRP_FALL   0.57f      /* what is yet to come of the swing falls by this factor per step: 19 ms */
#endif
#ifndef JSD_CHIRP_SLIP
#define JSD_CHIRP_SLIP   0.20f      /* and is uncertain by this part, as the edge's time and the factor are */
#endif
#ifndef JSD_CHIRP_VARY
#define JSD_CHIRP_VARY   0.15f      /* as is the swing itself from one mark to the next, at least */
#endif
#define JSD_CHIRP_TOP    12.0f      /* and no larger than this */
#define JSD_CHIRP_EDGE   0.85f      /* that part in a mark's first step, which it begins in */
#ifndef JSD_ODD
#define JSD_ODD          7.0f       /* cost of an edge with any phase, as clicks and chirps make them; 0: there is no such thing */
#endif
#ifndef JSD_MODEL
#define JSD_MODEL        0.015f     /* variance of a key-down sample not explained by noise, x its power */
#endif
#ifndef JSD_AMP_VAR
#define JSD_AMP_VAR      0.05f      /* variance of a mark's log power about its sender's level ... */
#endif
#ifndef JSD_AMP_FADE
#define JSD_AMP_FADE     0.004f     /* ... plus this per step since the last mark: fading, at first; every hypothesis learns its own */
#endif
#ifndef JSD_AMP_FADE_N
#define JSD_AMP_FADE_N   12.0f      /* weight of what is known of the fading, in marks */
#endif
#ifndef JSD_AMP_FADE_MIN
#define JSD_AMP_FADE_MIN 0.002f
#endif
#ifndef JSD_AMP_FADE_MAX
#define JSD_AMP_FADE_MAX 0.30f
#endif
#ifndef JSD_AMP_FIRST
#define JSD_AMP_FIRST    1.0f       /* the same for the first mark of a transmission, about the band's level */
#endif
#ifndef JSD_JIT0
#define JSD_JIT0         0.10f      /* prior element jitter (standard deviation of a dot's log length) ... */
#endif
#ifndef JSD_JIT_N
#define JSD_JIT_N        5.0f       /* ... and its weight in elements */
#endif
#ifndef JSD_JIT_MAX
#define JSD_JIT_MAX      0.30f      /* no more than this: a sender whose lengths are at random explains anything */
#endif
#ifndef JSD_JIT_MIN
#define JSD_JIT_MIN      0.03f
#endif
#ifndef JSD_WT_SD
#define JSD_WT_SD        0.15f      /* prior standard deviations of the timing state: weight, ... */
#endif
#ifndef JSD_RD_SD
#define JSD_RD_SD        0.10f      /* ... dash, ... */
#endif
#ifndef JSD_RL_SD
#define JSD_RL_SD        0.22f      /* ... letter gap, ... */
#endif
#ifndef JSD_RW_SD
#define JSD_RW_SD        0.30f      /* ... word gap ... */
#endif
#ifndef JSD_RLW
#define JSD_RLW          0.5f       /* ... and the correlation of the last two */
#endif
#ifndef JSD_RL_MEAN
#define JSD_RL_MEAN      0.05f
#endif
#ifndef JSD_RW_MEAN
#define JSD_RW_MEAN      0.05f
#endif
#ifndef JSD_WPM_MIN
#define JSD_WPM_MIN      6.0
#endif
#ifndef JSD_WPM_MAX
#define JSD_WPM_MAX      100.0
#endif
#ifndef JSD_WPM_OVER
#define JSD_WPM_OVER     0.06f      /* a sender's learned speed goes no farther above that, in its logarithm, and 3 times below */
#endif
#ifndef JSD_SEEDS
#define JSD_SEEDS        18
#endif
#ifndef JSD_WPM0
#define JSD_WPM0         23.0       /* prior of the speed: log-normal */
#endif
#ifndef JSD_WPM_SD
#define JSD_WPM_SD       0.40
#endif
#ifndef JSD_PROSIGN_P
#define JSD_PROSIGN_P    0.008
#endif
#ifndef JSD_CUT
#define JSD_CUT          7.0f       /* cost of an input that ends within a code */
#endif
#ifndef JSD_FIT_STEPS
#define JSD_FIT_STEPS    940.0f     /* the timing score forgets over this many steps: 10 s */
#endif
#ifndef JSD_FIT_START
#define JSD_FIT_START    3.0f       /* what the beginning of a transmission takes off it, besides its speed's prior */
#endif
/* how sure it is that it is Morse (jsd_sure): */
#define JSD_SURE_FIT     15.0f      /* the timing score counts up to this, ... */
#define JSD_SURE_SPEED   0.5f       /* ... less how unlikely the speed is, x the square of its distance, ... */
#define JSD_SURE_GAPS    0.4f       /* ... and this part of how much better Morse explains the gaps than other keying, ... */
#define JSD_SURE_GAPS_MOST 6.0f     /* ... at most this, either way */
#define JSD_SURE_ALL     12.0f      /* and up to this more when all speak for Morse at length, as they do for a weak station in time: ... */
#define JSD_SURE_ALL_FIT 60.0f      /* ... that timing score, from this on, ... */
#define JSD_SURE_ALL_OVER 100.0f    /* ... and wholly when it is so much higher, ... */
#define JSD_SURE_ALL_GAPS 6.0f      /* ... the gaps, unless other keying explains them better by so much, ... */
#define JSD_SURE_ALL_HELD 40.0f     /* ... and what it is better by than a carrier that nobody keys (still_step), from this to twice that */
#define JSD_SURE_STILL   20.0f      /* but up to this against it when it is hardly better than such a carrier, ... */
#define JSD_SURE_HELD    15.0f      /* ... by less than this: in a faint steady one the search sees words */
/* keying that is not Morse (key_step), which that is measured against */
#ifndef JSD_KEY_MAX
#define JSD_KEY_MAX      40         /* hypotheses of it */
#endif
#ifndef JSD_KEY_BEAM
#define JSD_KEY_BEAM     9.0f
#endif
#ifndef JSD_KEY_VAR
#define JSD_KEY_VAR      0.30f      /* variance of the log lengths of marks, and of gaps, before any is known, ... */
#endif
#define JSD_KEY_VAR_N    6.0f       /* ... which counts for this many */
#define JSD_KEY_MEAN     2.1f       /* their mean, ... */
#define JSD_KEY_MEAN_N   0.4f       /* ... which counts for this many */
#define JSD_KEY_LEARN    24.0f      /* the most the last ones count for */
#ifndef JSD_KEY_LEAST
#define JSD_KEY_LEAST    0.6f       /* the least that mean may become: no key is faster */
#endif
#define JSD_KEY_LEAST_LEN 3.5f      /* and the least mean length of the marks and gaps of data */
#define JSD_KEY_FLOOR    0.75f      /* data keeps its state for this part of a bit at least */
#ifndef JSD_KEY_WEAK
#define JSD_KEY_WEAK     0.5f       /* its marks are at least this strong, of the noise ... */
#endif
#define JSD_KEY_WEAKER   0.03f      /* ... and of how strong marks are here */
#ifndef JSD_KEY_OVER
#define JSD_KEY_OVER     40.0f      /* steps without a mark after which the transmission may be over ... */
#endif
#define JSD_KEY_LONG     300.0f     /* ... and after which it is */
#ifndef JSD_KEY_END
#define JSD_KEY_END      6.0f       /* what it costs that it is over with any mark */
#endif

#ifndef JSD_WEAKER
#define JSD_WEAKER       2.0f       /* cost of a transmission that begins at any other strength than the loudest of late */
#endif
#ifndef JSD_BREAK
#define JSD_BREAK        8.0f       /* cost of a gap that ends the transmission before that, ... */
#endif
#ifndef JSD_BREAK_UNITS
#define JSD_BREAK_UNITS  3.0f       /* ... after this many dots: another station answers */
#endif
#ifndef JSD_BREAK_EARLY
#define JSD_BREAK_EARLY  2.5f       /* ... and for each dot it is shorter than this, so much more: a sender's own letter gap */
#endif
#define JSD_BREAK_LATE   5.0f
#ifndef JSD_NET
#define JSD_NET          20.0f      /* a new transmission can always begin, at this cost, whatever else was heard */
#endif
#ifndef JSD_IDLE_UNITS
#define JSD_IDLE_UNITS   16.0f      /* a gap this many dots long ends the transmission */
#endif

#ifndef JSD_SLOT_BITS
#define JSD_SLOT_BITS    15
#endif
#define JSD_SLOTS        (1 << JSD_SLOT_BITS)

#define STEP_MS          10.625f
#define NEG              (-1e30f)
#ifndef JSD_POOL
#define JSD_POOL         8192       /* characters and spaces a decoder can hold in all its hypotheses */
#endif
#ifdef JSD_LAB
#define JSD_KEEP         1024
#else
#define JSD_KEEP         80         /* of the text all hypotheses share, this many characters and spaces are kept */
#endif
#define JSD_FRESH        9000       /* segments that can start in one step */
#define LUB_WIDTH        0.08f
#define LMS              4096        /* language model states kept, a power of 2 */

/* duration classes: 0 dot, 1 dash, 2 element gap, 3 letter gap, 4 word gap */
static const float NOMINAL[5] = { 1.0f, 3.0f, 1.0f, 3.0f, 7.0f };
static const float SIDE[5] = { 1.0f, 1.0f, -1.0f, -1.0f, -1.0f };    /* a mark is longer by the weight, a gap shorter */
static const int8_t DEV[5] = { -1, JSD_RD, -1, JSD_RL, JSD_RW };      /* the class' own deviation */
static const float JMUL[5] = { 1.0f, 0.65f, 1.2f, 1.3f, 2.0f };      /* jitter of the log length relative to a dot's */
/* what follows a code, besides a letter gap (3) in a word and a word gap (4) at its end */
enum { CLS_RUN = -3, CLS_STRAY = -4 };                                /* a letter gap at its end, a word gap in it */
static float gapLp[4];                                                 /* log probabilities, given that the word ends or not */
#define LP_GO    gapLp[0]
#define LP_STRAY gapLp[1]
#define LP_RUN   gapLp[2]
#define LP_END   gapLp[3]
#define CI(i, j) ((i) >= (j) ? (i) * ((i) + 1) / 2 + (j) : (j) * ((j) + 1) / 2 + (i))

/* ---- tables, shared by every instance: built by jsd_new, only read after */
typedef struct { int16_t child[2], parent, chr; int8_t elem, depth; } Node;
static Node T[JSD_NODES];
static int nT;
static int8_t symOf[CHR_TABLE_LEN]; /* the language model's symbol of a code, -1 if it has none */
static float share[CHR_TABLE_LEN];  /* of several codes for one symbol; without a symbol, of all those */
static float logQ[1200];            /* log of the normal survival function at -4 + i / 100 */
static float lutLog[1025];          /* log2 mantissa table */
static float seedLu[JSD_SEEDS], seedLp[JSD_SEEDS];         /* dot lengths a transmission is tried at, and their prior */
static float luLeast, luMost;                              /* and between which one is learned */
static int ready;

static float flog(float x)          /* natural logarithm, relative error below 1e-4 */
{
    union { float f; uint32_t i; } u;
    int e, k;
    float m;
    u.f = x;
    e = (int)(u.i >> 23) - 127;
    u.i = (u.i & 0x7fffffu) | 0x3f800000u;
    m = (u.f - 1.0f) * 1024.0f;
    k = (int)m;
    return ((float)e + lutLog[k] + (lutLog[k + 1] - lutLog[k]) * (m - k)) * 0.69314718f;
}

/* cos and sin of |x| < 2, for the carrier's rotation in a step */
static void rot(float x, float *c, float *s)
{
    float q = x * x;
    *c = 1.0f - q * (0.5f - q * (1.0f / 24.0f - q * (1.0f / 720.0f - q * (1.0f / 40320.0f))));
    *s = x * (1.0f - q * (1.0f / 6.0f - q * (1.0f / 120.0f - q * (1.0f / 5040.0f))));
}

static float survival(float x)      /* log P(normal > x) */
{
    float p = (x + 4.0f) * 100.0f;
    int k;
    if (p <= 0.0f) return 0.0f;
    if (p >= 1198.0f) return logQ[1198] - (x - 7.98f) * 8.5f;
    k = (int)p;
    return logQ[k] + (logQ[k + 1] - logQ[k]) * (p - k);
}

static void build(void)
{
    float bySym[LNG_N] = { 0 }, others = 0.0f;
    int i, n;
    if (ready) return;
    lng_init();
    for (i = 0; i <= 1024; i++) lutLog[i] = (float)log2(1.0 + i / 1024.0);
    for (i = 0; i < 1200; i++) logQ[i] = (float)log(0.5 * erfc((-4.0 + i / 100.0) / sqrt(2.0)));
    LP_GO = logf(1.0f - JSD_STRAY); LP_STRAY = logf(JSD_STRAY); LP_RUN = logf(JSD_RUN_ON); LP_END = logf(1.0f - JSD_RUN_ON);
    nT = 1;
    T[0].child[0] = T[0].child[1] = -1; T[0].parent = -1; T[0].chr = -1; T[0].elem = -1; T[0].depth = 0;
    for (i = 0; i < chr_table_size(); i++) {
        const char *p = chr_table_pattern(i), *o = chr_table_out(i);
        int cur = 0;
        for (; *p; p++) {
            int e = *p == '-';
            if (T[cur].child[e] < 0) {
                n = nT++;
                T[n].child[0] = T[n].child[1] = -1;
                T[n].parent = (int16_t)cur; T[n].chr = -1; T[n].elem = (int8_t)e; T[n].depth = (int8_t)(T[cur].depth + 1);
                T[cur].child[e] = (int16_t)n;
            }
            cur = T[cur].child[e];
        }
        T[cur].chr = (int16_t)i;
        symOf[i] = (int8_t)(o[0] && !o[1] ? lng_symbol(o[0]) : -1);
        share[i] = (float)chr_table_weight(i);
        if (symOf[i] >= 0) bySym[symOf[i]] += share[i]; else others += share[i];
    }
    for (i = 0; i < chr_table_size(); i++) share[i] /= symOf[i] >= 0 ? bySym[symOf[i]] : others;
    {
        double lo = log(1200.0 / STEP_MS / JSD_WPM_MAX), hi = log(1200.0 / STEP_MS / JSD_WPM_MIN), z = 0.0;
        luLeast = (float)lo - JSD_WPM_OVER; luMost = (float)hi + 3.0f * JSD_WPM_OVER;
        for (i = 0; i < JSD_SEEDS; i++) {
            double lu = lo + (hi - lo) * i / (JSD_SEEDS - 1), x = (lu - log(1200.0 / STEP_MS / JSD_WPM0)) / JSD_WPM_SD;
            seedLu[i] = (float)lu;
            seedLp[i] = (float)(-0.5 * x * x);
            z += exp(seedLp[i]);
        }
        for (i = 0; i < JSD_SEEDS; i++) seedLp[i] -= (float)log(z);
    }
    ready = 1;
}

/* ---- decoder */
typedef struct {                    /* the language model after some text, laid out over the trie of codes */
    LngState state;
    float mass[JSD_NODES];          /* log P(one of the codes below the node comes next) */
    float code[JSD_NODES];          /* log P(the code at the node comes next), NEG if none */
    float end, pEnd;                /* log P(the word ends), and P */
    LngState next[JSD_NODES];       /* the state after the code at the node, -1: not looked up yet */
    LngState ended;                 /* ... and after the word's end */
    uint8_t used;
} Lm;

typedef struct {                    /* the best way into a segment starting now */
    float score, phi;
    uint64_t key;                   /* what the segment is and what was heard before it; two ways into the same are merged */
    int32_t src;
    int8_t cls;
} Slot;
#ifdef JSD_LAB
/* lab only: hypotheses whose codes are not a prefix of this sequence of table indices are dropped (spaces are free) */
int jsd_force[1024], jsd_nforce = 0;
static int forced(int depth, int chr) { return !jsd_nforce || (depth < jsd_nforce && jsd_force[depth] == chr); }
static int depth_of(const struct Jsd *d, int32_t h);
#endif

struct JsdShared {
    JsdTok *out;                    /* a step's new hypotheses, before the best are kept */
    Slot slot[JSD_SLOTS];           /* open addressing by key; all empty between steps */
    int32_t touched[JSD_SLOTS / 2];
    int nTouched;
    Lm *lm;                         /* [0]: the beginning of an over */
    int16_t lmFind[2 * LMS];        /* hash table of their states, -1: empty */
    int16_t lmFree[LMS];
    int nLmFree;
    Jsd *first;
};

struct Jsd {
    JsdShared *s;
    Jsd *next;
    JsdTok *cur;
    int n, cap, best;
    int most, few;                  /* no more than this many are kept, and beyond the beam no more than this with those in it */
    int near;                       /* so many are in the beam */
    double base;                    /* subtracted from every score so far */
    int32_t step;
    float rot0;                     /* carrier offset new transmissions start from */
    float hum;                      /* what louder noise than is known costs (hum_ll) */
    float gaps;                     /* how much better Morse explains the steps in which the key is up, leaky */
    float held;                     /* and how much better the steps of its transmissions than a carrier that nobody keys, leaky */
    JsdTok still;                   /* the same signal as such a carrier */
    JsdTok key[JSD_KEY_MAX];        /* the same signal as keying that is not Morse: hypotheses */
    int nKey;
    float keySum, sum;              /* log of the sum of its hypotheses' likelihoods over the best one's, and of those of cur */
    JsdNode *pool;
    int32_t freeHead, freeCount;
};

static void pool_clear(Jsd *d)
{
    int i;
    for (i = 0; i < JSD_POOL; i++) { d->pool[i].parent = i + 1 < JSD_POOL ? i + 1 : -1; d->pool[i].kids = 0; }
    d->freeHead = 0;
    d->freeCount = JSD_POOL;
}

/* frees the text no hypothesis holds any more, and of the text they all have in common all but the end */
static void pool_gc(Jsd *d)
{
    JsdNode *q = d->pool;
    int i, roots = 0;
    int32_t h, p, root = -1;
    for (i = 0; i < JSD_POOL; i++) q[i].kids = 0;
    for (i = 0; i < d->n; i++) {
        h = d->cur[i].hist;
        if (h < 0) { roots = 2; continue; }                    /* one without a text: nothing is common to all */
        p = q[h].kids;
        q[h].kids += 2;
        while (!p) {                                           /* the first time it is met */
            if (q[h].parent < 0) { root = h; roots++; break; }
            q[q[h].parent].kid = h;
            h = q[h].parent;
            p = q[h].kids++;
        }
    }
#ifndef JSD_LAB
    if (roots == 1) {
        for (h = root; q[h].kids == 1; h = q[h].kid) {}
        for (i = 0; i < JSD_KEEP && h >= 0; i++) h = q[h].parent;
        if (h >= 0) {
            p = q[h].parent;
            q[h].parent = -1;
            for (; p >= 0; p = q[p].parent) q[p].kids = 0;
        }
    }
#else
    (void)root;
#endif
    d->freeHead = -1;
    d->freeCount = 0;
    for (i = JSD_POOL - 1; i >= 0; i--)
        if (!q[i].kids) { q[i].parent = d->freeHead; d->freeHead = i; d->freeCount++; }
}

#ifdef JSD_LAB
static int depth_of(const Jsd *d, int32_t h)
{
    int n = 0;
    for (; h >= 0; h = d->pool[h].parent) n += d->pool[h].chr >= 0;
    return n;
}
#endif

static int32_t pool_new(Jsd *d, int32_t parent, int chr)      /* the caller has seen that one is free */
{
    int32_t i = d->freeHead;
    d->freeHead = d->pool[i].parent;
    d->freeCount--;
    d->pool[i].parent = parent;
    d->pool[i].chr = (int16_t)chr;
    d->pool[i].step = d->step;
    return i;
}

/* log likelihood of a finished mark's power given the sender's level, and the gain with which it changes that level */
static float amp_ll(const JsdTok *t, float p2, float noise, float len, float *gain, float *lp, float *fade)
{
    float first = t->lastMark < 0 ? JSD_AMP_FIRST : 0.0f;
    float own = 2.0f * noise / (len * expf(t->amp)), v = JSD_AMP_VAR + first + own, r;
    *lp = flog(p2 + 1e-3f * noise);
    r = *lp - t->amp;
    *fade = t->fade;
    if (t->lastMark >= 0) {
        float n = (float)(t->start - t->lastMark) + 0.5f * len, f = (r * r - v) / n;
        if (f < JSD_AMP_FADE_MIN) f = JSD_AMP_FADE_MIN;
        if (f > JSD_AMP_FADE_MAX) f = JSD_AMP_FADE_MAX;
        *fade += (f - *fade) / (JSD_AMP_FADE_N + 1.0f);
        v += t->fade * n;
    }
    *gain = (v - own - 0.6f * JSD_AMP_VAR) / v;
    r = r * r / v;
    return -0.5f * (r < 9.0f ? r : 9.0f + 0.5f * (r - 9.0f));
}

/* the key of a segment: its kind, its node in the trie, the speed, whether an over begins, and the language model's state but for how
 * far the text seems to be code groups: with that, hypotheses with the same text to go by crowd others out near the noise */
enum { KIND_MARK, KIND_EGAP, KIND_CGAP, KIND_IDLE };
static uint64_t key_of(int kind, int node, int lub, int first, LngState state)
{
    return (uint64_t)kind | (uint64_t)node << 2 | (uint64_t)lub << 10 | (uint64_t)first << 16
           | (uint64_t)(uint32_t)(state & LNG_TEXT) << 17;
}
#define KEY_WAY(anew, wide, brief, room) ((uint64_t)((anew) | (wide) << 2 | (brief) << 4 | (room) << 6) << 49)   /* and the sender's ways */
#define KEY_ANEW(k) ((int)((k) >> 49 & 3))
#define KEY_WIDE(k) ((int)((k) >> 51 & 3))
#define KEY_BRIEF(k) ((int)((k) >> 53 & 3))
#define KEY_ROOM(k) ((int)((k) >> 55 & 3))
#define KEY_KIND(k) ((int)((k) & 3))
#define KEY_NODE(k) ((int)((k) >> 2 & 255))

/* ---- the language model's states in use */
static uint32_t lm_hash(LngState s) { return ((uint32_t)s * 2654435761u) >> 7 & (2 * LMS - 1); }

static void lm_enter(JsdShared *d, int i)
{
    uint32_t h = lm_hash(d->lm[i].state);
    while (d->lmFind[h] >= 0) h = (h + 1) & (2 * LMS - 1);
    d->lmFind[h] = (int16_t)i;
}

/* the entry of a state, made if there is none yet; -1 if there is no room */
static int lm_of(JsdShared *d, LngState s)
{
    float p[LNG_N], m[JSD_NODES];
    uint32_t h;
    int i, n;
    Lm *e;
    for (h = lm_hash(s); d->lmFind[h] >= 0; h = (h + 1) & (2 * LMS - 1))
        if (d->lm[d->lmFind[h]].state == s) return d->lmFind[h];
    if (!d->nLmFree) return -1;
    i = d->lmFree[--d->nLmFree];
    e = &d->lm[i];
    e->state = s;
    e->ended = -1;
    lm_enter(d, i);
    lng_probs(s, p);
    for (n = 0; n < nT; n++) {
        int c = T[n].chr;
        m[n] = c < 0 ? 0.0f : symOf[c] >= 0 ? p[symOf[c]] * share[c] : JSD_PROSIGN_P * share[c];
        e->code[n] = c < 0 ? NEG : flog(m[n] + 1e-12f);
        e->next[n] = -1;
    }
    for (n = nT - 1; n > 0; n--) m[T[n].parent] += m[n];       /* children come after their parents */
    for (n = 0; n < nT; n++) e->mass[n] = flog(m[n] + 1e-12f);
    e->pEnd = p[LNG_END];
    e->end = flog(p[LNG_END] + 1e-6f);
    return i;
}

static void lm_clear(JsdShared *d)
{
    int i;
    memset(d->lmFind, -1, sizeof d->lmFind);
    for (i = 0; i < LMS; i++) d->lmFree[i] = (int16_t)(LMS - 1 - i);
    d->nLmFree = LMS;
    (void)lm_of(d, lng_start());
}

static void lm_gc(JsdShared *d)
{
    const Jsd *j;
    int i;
    for (i = 0; i < LMS; i++) d->lm[i].used = 0;
    d->lm[0].used = 1;
    for (j = d->first; j; j = j->next)
        for (i = 0; i < j->n; i++) d->lm[j->cur[i].lm].used = d->lm[j->cur[i].lmEnd].used = 1;
    memset(d->lmFind, -1, sizeof d->lmFind);
    d->nLmFree = 0;
    for (i = LMS - 1; i >= 0; i--)
        if (d->lm[i].used) lm_enter(d, i); else d->lmFree[d->nLmFree++] = (int16_t)i;
}

static LngState lm_ended(Lm *e)
{
    if (e->ended < 0) e->ended = lng_next(e->state, LNG_END);
    return e->ended;
}

/* the state after the code at a node */
static LngState lm_after(Lm *e, int node)
{
    if (e->next[node] < 0) {
        int sym = symOf[T[node].chr];
        e->next[node] = sym >= 0 ? lng_next(e->state, sym) : lng_start();
    }
    return e->next[node];
}

static void token_idle(JsdTok *t)
{
    memset(t, 0, sizeof *t);
    t->phase = JSD_IDLE;
    t->hist = -1;
    t->lm = t->lmEnd = 0;
    t->x[JSD_LU] = NEG;
    t->lastMark = -1;
    t->hum = NEG;
}

void jsd_reset(Jsd *d)
{
    pool_clear(d);
    token_idle(&d->cur[0]);
    d->n = 1;
    d->best = 0;
    d->base = 0.0;
    d->step = 0;
    d->gaps = d->held = d->keySum = d->sum = 0.0f;
    token_idle(&d->still);
    token_idle(&d->key[0]);
    d->nKey = 1;
}

void jsd_init_tables(void) { build(); }

JsdShared *jsd_shared_new(void)
{
    JsdShared *s = calloc(1, sizeof *s);
    int k;
    build();
    s->out = malloc((size_t)(JSD_MAX + JSD_FRESH) * sizeof(JsdTok));
    s->lm = malloc(LMS * sizeof(Lm));
    for (k = 0; k < JSD_SLOTS; k++) s->slot[k].score = NEG;
    lm_clear(s);
    return s;
}

void jsd_shared_free(JsdShared *s)
{
    if (!s) return;
    free(s->out); free(s->lm); free(s);
}

Jsd *jsd_new(JsdShared *s)
{
    Jsd *d = calloc(1, sizeof *d);
    d->s = s;
    d->most = JSD_MAX;
    d->few = JSD_FEW;
    d->hum = JSD_HUM;
    d->cap = 256;
    d->cur = malloc((size_t)d->cap * sizeof(JsdTok));
    d->pool = malloc(JSD_POOL * sizeof(JsdNode));
    d->next = s->first;
    s->first = d;
    jsd_reset(d);
    return d;
}

void jsd_free(Jsd *d)
{
    Jsd **p;
    if (!d) return;
    for (p = &d->s->first; *p != d; p = &(*p)->next) {}
    *p = d->next;
    free(d->cur); free(d->pool); free(d);
}

void jsd_set_rotation(Jsd *d, float w) { d->rot0 = w; }
void jsd_set_hum(Jsd *d, float cost) { d->hum = cost; }

static int lub_of(float lu)
{
    int b = (int)((lu - 0.4f) / LUB_WIDTH);                    /* 0.4: 75 WPM */
    return b < 0 ? 0 : (b >= JSD_LUB ? JSD_LUB - 1 : b);
}

/* the expected log length of class cls and its derivatives by the timing state */
static float expect(const JsdTok *t, int cls, float *h)
{
    float n = NOMINAL[cls] * (DEV[cls] >= 0 ? expf(t->x[DEV[cls]]) : 1.0f), m = n + SIDE[cls] * t->x[JSD_WT];
    int i;
    if (m < 0.3f) m = 0.3f;
    for (i = 0; i < JSD_NX; i++) h[i] = 0.0f;
    h[JSD_LU] = 1.0f;
    h[JSD_WT] = SIDE[cls] / m;
    if (DEV[cls] >= 0) h[DEV[cls]] = n / m;
    return t->x[JSD_LU] + flog(m);
}

/* C h, and h' C h */
static float spread(const JsdTok *t, const float *h, float *g)
{
    int i, j;
    float v = 0.0f;
    for (i = 0; i < JSD_NX; i++) {
        g[i] = 0.0f;
        for (j = 0; j < JSD_NX; j++) g[i] += t->C[CI(i, j)] * h[j];
        v += g[i] * h[i];
    }
    return v;
}

/* prepares the length model of a segment of class cls for token t */
static void model(const JsdTok *t, int cls, float quant, float *mu, float *is, float *lc)
{
    float h[JSD_NX], g[JSD_NX], m = expect(t, cls, h), v = spread(t, h, g) + t->jit * JMUL[cls] * JMUL[cls], e = expf(-m);
    v += quant * e * e;                                        /* the edges are known to a part of a step */
    *mu = m;
    *is = 1.0f / v;
    *lc = -0.5f * flog(6.2831853f * v) - m;                    /* density per step near the mean */
}

/* log density of a length (steps), which is log-normal */
static float len_ll(float loglen, float mu, float is, float lc)
{
    float x = loglen - mu, q = x * x * is;
    return lc - 0.5f * q - x;
}

/* a hypothesis' timing score once its segment has ended: against a length that could be anything from 1 to 100 steps, evenly
 * by its logarithm */
static float fitted(const JsdTok *t, float loglen, float len, int k)
{
    return t->fit * (1.0f - len / (len + JSD_FIT_STEPS)) + len_ll(loglen, t->mu[k], t->is[k], t->lc[k]) + loglen + 1.527f;
}

/* log probability of what the text becomes by a segment: a mark at a node after a gap of class cls, or the end of the code of
 * token t */
static float text_ll(const JsdShared *S, const JsdTok *t, int mark, int node, int cls)
{
    const Lm *L = &S->lm[t->lm];
    if (!mark) return L->code[t->node] - L->mass[t->node];
    if (cls == 2) return L->mass[node] - L->mass[t->node];
    if (cls == 4 || cls == CLS_RUN) return (cls == 4 ? LP_END : LP_RUN) + L->end + S->lm[t->lmEnd].mass[node];
    return (cls == 3 ? LP_GO : LP_STRAY) + L->mass[node];
}

/* learns a segment of class cls that lasted exp(loglen) steps */
static void learn(JsdTok *t, int cls, float loglen, float quant)
{
    float h[JSD_NX], g[JSD_NX], mu = expect(t, cls, h), e = expf(-mu), R = t->jit * JMUL[cls] * JMUL[cls] + quant * e * e;
    float is = 1.0f / (spread(t, h, g) + R), r = loglen - mu, r2;
    int i, j;
    if (r * r * is > 9.0f) r *= 3.0f / sqrtf(r * r * is);      /* an outlier moves it no more than a 3 sigma one */
    for (i = 0; i < JSD_NX; i++) {
        t->x[i] += g[i] * is * r;
        for (j = 0; j <= i; j++) t->C[CI(i, j)] -= g[i] * g[j] * is;
    }
    if (t->x[JSD_LU] < luLeast) t->x[JSD_LU] = luLeast;
    else if (t->x[JSD_LU] > luMost) t->x[JSD_LU] = luMost;
    t->C[CI(JSD_LU, JSD_LU)] += 0.0001f;
    t->C[CI(JSD_WT, JSD_WT)] += 0.0001f;
    t->C[CI(JSD_RD, JSD_RD)] += 0.0001f;
    t->C[CI(JSD_RL, JSD_RL)] += 0.0002f;
    t->C[CI(JSD_RW, JSD_RW)] += 0.0004f;
    if (cls < 3) {                                             /* the jitter of dots, dashes and element gaps */
        r2 = (r * r * R * is - quant * e * e) / (JMUL[cls] * JMUL[cls]);
        if (r2 < 0.0f) r2 = 0.0f;
        t->jit = (t->jit * t->nj + r2) / (t->nj + 1.0f);
        if (t->jit < JSD_JIT_MIN * JSD_JIT_MIN) t->jit = JSD_JIT_MIN * JSD_JIT_MIN;
        if (t->jit > JSD_JIT_MAX * JSD_JIT_MAX) t->jit = JSD_JIT_MAX * JSD_JIT_MAX;
        if (t->nj < 24.0f) t->nj += 1.0f;
    }
}

static void seed_timing(JsdTok *t, float lu)
{
    int k;
    float g = (float)((log(JSD_WPM_MAX / JSD_WPM_MIN)) / (JSD_SEEDS - 1));
    for (k = 0; k < JSD_NC; k++) t->C[k] = 0.0f;
    t->x[JSD_LU] = lu;
    t->x[JSD_WT] = t->x[JSD_RD] = 0.0f;
    t->x[JSD_RL] = JSD_RL_MEAN;
    t->x[JSD_RW] = JSD_RW_MEAN;
    t->C[CI(JSD_LU, JSD_LU)] = g * g / 8.0f;
    t->C[CI(JSD_WT, JSD_WT)] = JSD_WT_SD * JSD_WT_SD;
    t->C[CI(JSD_RD, JSD_RD)] = JSD_RD_SD * JSD_RD_SD;
    t->C[CI(JSD_RL, JSD_RL)] = JSD_RL_SD * JSD_RL_SD;
    t->C[CI(JSD_RW, JSD_RW)] = JSD_RW_SD * JSD_RW_SD;
    t->C[CI(JSD_RL, JSD_RW)] = JSD_RLW * JSD_RL_SD * JSD_RW_SD;
    t->jit = JSD_JIT0 * JSD_JIT0;
    t->nj = JSD_JIT_N;
}

static void propose(JsdShared *d, uint64_t key, float score, float phi, int32_t src, int cls)
{
    uint32_t h = (uint32_t)((key * 0x9E3779B97F4A7C15u) >> (64 - JSD_SLOT_BITS));
    Slot *s;
    for (s = &d->slot[h]; s->score > NEG / 2 && s->key != key; s = &d->slot[h]) h = (h + 1) & (JSD_SLOTS - 1);
    if (score <= s->score) return;
    if (s->score <= NEG / 2) {
        if (d->nTouched >= JSD_SLOTS / 2) return;
        d->touched[d->nTouched++] = (int32_t)h;
        s->key = key;
    }
    s->score = score; s->phi = phi; s->src = src; s->cls = (int8_t)cls;
}

/* moves a hypothesis' carrier on by one step. Fading is a carrier that wanders in the complex plane, with some inertia: it is
 * weak where it passes zero, and its phase turns over there */
static void carrier_step(JsdTok *t)
{
    const float a = 1.0f - JSD_FORGET, b = 1.0f - JSD_FADE_FORGET, more = JSD_FORGET * t->lev;
    float cs, sn, r, i, p0, p2;
    if (t->Pa == 0.0f) return;
    rot(t->w, &cs, &sn);
    t->hp += t->hw;
    r = t->dr * cs - t->di * sn; t->di = t->dr * sn + t->di * cs; t->dr = r;
    r = t->cr * cs - t->ci * sn; i = t->cr * sn + t->ci * cs;
    p0 = r * r + i * i;
    t->cr = a * (r + t->dr); t->ci = a * (i + t->di);
    p2 = t->cr * t->cr + t->ci * t->ci;
    t->dr *= b; t->di *= b;
    t->Pa = a * a * (t->Pa + 2.0f * t->Ca + t->Da) + more;
    t->Px = a * a * (t->Px + 2.0f * (t->Cx + t->Cw + t->Dw) + t->Dx + p2 * t->Vw) + more;
    t->Ca = a * b * (t->Ca + t->Da);
    t->Cx = a * b * (t->Cx + t->Dx + t->Dw);
    t->Cw = a * (t->Cw + t->Dw + p2 * t->Vw);
    t->Dw *= b;
    t->Da = b * b * t->Da + JSD_Q_FADE * t->quick * t->lev;
    t->Dx = b * b * t->Dx + JSD_Q_FADE * t->quick * t->lev;
    t->Vw += JSD_Q_ROT;
    if (t->Vw > 2.0f * JSD_ROT_SD * JSD_ROT_SD) {
        r = 2.0f * JSD_ROT_SD * JSD_ROT_SD / t->Vw;
        t->Vw *= r; t->Cw *= r; t->Dw *= r;
    }
    if (p0 * p2 > 0.0f) {                                      /* fading has turned the carrier: so do the variances */
        float x = r * t->ci - i * t->cr, m = x * x / (p0 * p2);
        if (m > 1e-4f) {
            if (m > 0.5f) m = 0.5f;
            r = m * (t->Px - t->Pa); t->Pa += r; t->Px -= r;
            r = m * (t->Dx - t->Da); t->Da += r; t->Dx -= r;
            r = m * (t->Cx - t->Ca); t->Ca += r; t->Cx -= r;
            t->Cw *= 1.0f - 2.0f * m; t->Dw *= 1.0f - 2.0f * m;
        }
    }
    if (t->Pa + t->Px > t->lev) {                              /* nothing is known any more but the sender's power */
        r = t->lev / (t->Pa + t->Px);
        t->Pa *= r; t->Px *= r; t->Ca *= r; t->Cx *= r; t->Cw *= r;
        r = sqrtf(r);
        t->cr *= r; t->ci *= r; t->Dw *= r;
    }
    p0 = 1e-6f * t->lev;                                       /* the changes of amplitude in between are not exact in these */
    if (!(t->Pa > p0)) { t->Pa = p0; t->Ca = 0.0f; }
    if (!(t->Px > p0)) { t->Px = p0; t->Cx = t->Cw = 0.0f; }
}

static float log_i0(float x)       /* of the modified Bessel function I0 */
{
    if (x < 1.5f) { float q = 0.25f * x * x; return q - 0.25f * q * q + 0.111f * q * q * q; }
    return x - 0.5f * flog(6.2831853f * x) + 0.125f / x;
}

/* r: how large the square of an error was over what was expected; part: of that, what was expected of the carrier's change */
static void learn_fading(JsdTok *t, float r, float part)
{
    t->quick *= 1.0f + JSD_LEARN * part * ((r < 12.0f ? r : 12.0f) - 1.0f);
    if (t->quick > JSD_QUICK_MAX) t->quick = JSD_QUICK_MAX;
    if (t->quick < 0.25f) t->quick = 0.25f;
}

/* the key is down for the whole step: returns the gain of log likelihood and learns the carrier; most: the power it may have
 * if it is not what it was at all */
static float carrier_ll(JsdTok *t, float zr, float zi, float z2, float noise, float most, float slip)
{
    float p2 = t->cr * t->cr + t->ci * t->ci, zz = zr * zr + zi * zi, h = 0.5f * (noise + JSD_MODEL * p2), Sa, Sx, ll, k, x, y;
    if (p2 > 1e-6f * noise) {
        float er = zr - t->cr, ei = zi - t->ci, ip = 1.0f / p2, cr = t->cr, ci = t->ci, q;
        float a = (er * cr + ei * ci) * ip, b = (ei * cr - er * ci) * ip;
        Sa = 1.0f / (t->Pa + h); Sx = 1.0f / (t->Px + h + slip * p2);
        q = 0.5f * p2 * (a * a * Sa + b * b * Sx);
        ll = 0.5f * flog(0.25f * noise * noise * Sa * Sx) - q + z2;
        if (q > JSD_RESET) {
            float s = noise + JSD_JUMP_VAR * p2, all = noise + most;
            float jump = flog(noise / s) - (zz + p2) / s + log_i0(2.0f * sqrtf(zz * p2) / s) + z2 - JSD_RESET;
            float lost = flog(noise / all) - zz / all + z2 - JSD_LOST;
            if (JSD_STEP > 0.0f && a > -1.0f) {                /* the amplitude alone: the phase stays, and so does the rest */
                float A = 1.0f + a, off = 0.5f * p2 * b * b, hx = t->Px * A * A + 0.5f * (noise + JSD_MODEL * zz);
                float step = flog(noise * 0.6266571f / JSD_STEP_WIDTH) - 0.5f * flog(zz * hx) - off / hx + z2 - JSD_STEP;
                if (step > ll && step > jump && step > lost && fabsf(flog(A)) < JSD_STEP_WIDTH) {
                    t->cr *= A; t->ci *= A;
                    t->Pa = 0.5f * (noise + JSD_MODEL * zz);
                    t->Px *= A * A; t->Cx *= A; t->Cw *= A * A; t->Dw *= A;
                    t->Ca = 0.0f;
                    t->dr = t->di = 0.0f;
                    return step;
                }
            }
            if (jump > ll || lost > ll) {
                t->Vw += 0.5f * JSD_ROT_SD * JSD_ROT_SD;
                learn_fading(t, 12.0f, 1.0f);
                t->Ca = t->Cx = t->Cw = t->Dw = t->dr = t->di = 0.0f;
                if (jump >= lost) {                            /* at the strength of the sample, as far as noise lets it tell */
                    float A = sqrtf(p2), z = sqrtf(zz) + 1e-15f;
                    x = (JSD_JUMP_VAR * p2) / s;
                    k = (A + x * (z - A)) / z;
                    t->Pa = 0.5f * x * noise;
                    t->Px = 0.5f * p2 * noise / (p2 + noise);
                } else {
                    k = most / all;
                    t->Pa = t->Px = 0.5f * k * noise;
                }
                t->cr = k * zr; t->ci = k * zi;
                t->hp = t->ahead;
                t->hw = 0.0f;
                return jump > lost ? jump : lost;
            }
        }
        learn_fading(t, q, 0.5f * (t->Pa * Sa + t->Px * Sx));
        k = t->Pa * Sa; x = t->Ca * Sa;
        t->Da -= x * t->Ca; t->Pa *= 1.0f - k; t->Ca *= 1.0f - k;
        k *= a; x *= a;
        t->cr += k * cr; t->ci += k * ci; t->dr += x * cr; t->di += x * ci;
        k = t->Px * Sx; x = t->Cx * Sx; y = t->Cw * Sx;
        t->hw += y * (t->ahead - t->hp);
        t->hp += k * (t->ahead - t->hp);
        t->Dx -= x * t->Cx; t->Dw -= x * t->Cw;
        t->Vw -= y * t->Cw * ip;
        t->Px *= 1.0f - k; t->Cx *= 1.0f - k; t->Cw *= 1.0f - k;
        if (t->Vw < 1e-7f) t->Vw = 1e-7f;
        k *= b; x *= b;
        t->cr -= k * ci; t->ci += k * cr; t->dr -= x * ci; t->di += x * cr;
        t->w += y * b;
        if (t->w > 1.2f) t->w = 1.2f; else if (t->w < -1.2f) t->w = -1.2f;
        return ll;
    }
    y = t->Pa + t->Px; x = 1.0f / (noise + y);                 /* the first sample of a sender */
    ll = flog(noise * x) - zz * x + z2;
    if (zz - noise > 0.5f * noise && zz - noise < y && t->lastMark < 0) {          /* it may be weaker than was thought */
        float s = zz - noise, own = flog(noise / zz) - 1.0f + z2 - JSD_WEAKER;
        if (own > ll) {
            ll = own;
            y = t->lev = s;
            t->amp = flog(s);
            t->Pa = t->Px = 0.5f * s;
            t->Da = t->Dx = s * (JSD_FADE_SD * JSD_FADE_SD);
            t->Ca = t->Cx = t->Cw = t->Dw = 0.0f;
            x = 1.0f / (noise + y);
        }
    }
    k = y * x;
    t->cr = k * zr; t->ci = k * zi;
    t->Pa *= 1.0f - k; t->Px *= 1.0f - k;
    t->hp = t->ahead;
    t->hw = 0.0f;
    return ll;
}

/* a mark has begun this part of a step before the end of its first one: what is yet to come of the swing in the middle of the next.
 * No swing is quite like the last one */
static void swing_again(JsdTok *t, float part)
{
    float v = JSD_CHIRP_VARY * t->swing;
    t->ahead = 0.755f - 0.325f * part;
    if (t->Vs < v * v) t->Vs = v * v;
}

static void turn_by(float *re, float *im, float angle)
{
    float cs = cosf(angle), sn = sinf(angle), r = *re * cs - *im * sn;
    *im = *re * sn + *im * cs;
    *re = r;
}

/* the carrier in a step that is an edge */
static void carrier_at_edge(const JsdTok *t, float *cr, float *ci)
{
    float off = t->swing * (t->phase == JSD_MARK ? t->ahead : JSD_CHIRP_EDGE);
    if (fabsf(off) > 0.05f) turn_by(cr, ci, -off);
}

/* the same for a sender whose key moves the oscillator: at the start of a mark the phase is off by the part of the swing that is yet
 * to come, and that is learned from every sample. The carrier is tracked as if the swing were known; what an error of it does to
 * the carrier's phase and rotation is known as well (hp, hw), and is put right as the swing becomes better known */
static float chirp_ll(JsdTok *t, float re, float im, float z2, float noise)
{
    float p2 = t->cr * t->cr + t->ci * t->ci, off = t->swing * t->ahead, slip = JSD_CHIRP_SLIP * off, ll = 0.0f, h = t->ahead - t->hp;
    slip *= slip;
    if (fabsf(off) > 0.02f) turn_by(&re, &im, off);
    if (p2 > 1e-6f * noise && t->Vs * h * h > 1e-5f) {
        float x = re * t->cr + im * t->ci, y = im * t->cr - re * t->ci, by = fabsf(y) < 0.2f * x ? y / x : atan2f(y, x);
        float own = (t->Px + 0.5f * (noise + JSD_MODEL * p2)) / p2 + slip, more = t->Vs * h * h, all = own + more, d;
        ll = 0.5f * by * by * more / (all * all);
        ll = -(ll < JSD_CHIRP ? ll : JSD_CHIRP) - 0.5f * flog(all / own);
        d = -t->Vs * h * by / all;
        if (t->swing + d > JSD_CHIRP_TOP) d = JSD_CHIRP_TOP - t->swing;
        else if (t->swing + d < -JSD_CHIRP_TOP) d = -JSD_CHIRP_TOP - t->swing;
        t->swing += d;
        t->Vs *= own / all;
        if (fabsf(d) > 0.005f) {
            turn_by(&re, &im, d * t->ahead);
            turn_by(&t->cr, &t->ci, d * t->hp);
            t->w += d * t->hw;
        }
    }
    ll += carrier_ll(t, re, im, z2, noise, t->lev, slip);
    t->ahead *= JSD_CHIRP_FALL;
    return ll;
}

/* a step later there is a little less of the echo */
static void echo_step(JsdTok *t)
{
    float c, s, x;
    rot(t->w, &c, &s);
    x = JSD_ECHO_LEFT * (t->er * c - t->ei * s);
    t->ei = JSD_ECHO_LEFT * (t->er * s + t->ei * c);
    t->er = x;
    t->Ve = JSD_ECHO_LEFT * JSD_ECHO_LEFT * t->Ve + JSD_ECHO_VAR * (t->er * t->er + t->ei * t->ei);
}

/* the key is up in a room: the tone is heard for a while yet. The gain of log likelihood if it is so */
static float echo_ll(JsdTok *t, float re, float im, float z2, float noise)
{
    float V, S, r, k, p2 = t->lr * t->lr + t->li * t->li;
    echo_step(t);
    if (t->miss > 0.0f) {                                      /* the first step after a mark */
        float c, s;
        rot(t->w, &c, &s);
        r = t->lr * c - t->li * s; t->li = t->lr * s + t->li * c; t->lr = r;
        t->er += t->gr * t->lr - t->gi * t->li;
        t->ei += t->gr * t->li + t->gi * t->lr;
        t->Ve += (t->Vg + JSD_ECHO_LEAST * JSD_ECHO_LEAST) * p2;
    }
    V = t->Ve + t->Ne;
    S = V + noise;
    re -= t->er; im -= t->ei;
    r = (re * re + im * im) / S;
    k = r < JSD_LOST ? V / S : 0.0f;
    t->er += k * re; t->ei += k * im;
    t->Ve = V * (1.0f - k);
    t->Ne *= JSD_ECHO_FALL;
    if (t->miss > 0.0f && r < JSD_LOST && p2 > 0.0f) {         /* which shows how strong it is, and at which phase */
        k = t->Vg * p2 / S;
        t->gr += k * (re * t->lr + im * t->li) / p2;
        t->gi += k * (im * t->lr - re * t->li) / p2;
        t->Vg *= 1.0f - k;
    }
    t->miss = 0.0f;
    return flog(noise / S) - (r < JSD_LOST ? r : JSD_LOST + flog(1.0f + r - JSD_LOST)) + z2;
}

/* a mark has ended in a room */
static void start_echo(JsdTok *o)
{
    o->lr = o->cr; o->li = o->ci;
    o->Ne = JSD_ECHO_NEW * o->lev;
    o->miss = 1.0f;
}

/* the key is down for the whole step: carrier_ll, but in a room the last mark may be heard still, and there is no echo of this one
 * yet */
static float mark_ll(JsdTok *t, float re, float im, float z2, float noise)
{
    float a, all;
    if (t->room != JSD_SPECIAL) return chirp_ll(t, re, im, z2, noise);
    echo_step(t);
    a = 1.0f / (1.0f - t->gr * t->miss);
    all = noise + t->Ve;
    t->miss *= JSD_ECHO_ATTACK;
    return carrier_ll(t, (re - t->er) * a, (im - t->ei) * a, 0.0f, all * a * a, t->lev, 0.0f) + flog(noise / all) + z2;
}

/* the key is up for the whole step: the gain of log likelihood if what is heard then is something else and weaker, such as
 * another station's mark or a click, that has begun or goes on */
static float quiet_ll(JsdTok *t, float re, float im, float z2, float noise)
{
    float zz = re * re + im * im, all, ll;
    if (t->room == JSD_SPECIAL) return echo_ll(t, re, im, z2, noise);
    if (JSD_QRM <= 0.0f || t->phase == JSD_IDLE || zz > JSD_QRM_LEVEL * t->lev) { t->busy = 0.0f; return 0.0f; }
    if (t->busy > 0.0f) {
        all = noise + t->busy;
        ll = flog(noise / all) - zz / all + z2;
        if (ll < 0.0f) { t->busy = 0.0f; return 0.0f; }        /* it is over */
        t->busy += JSD_QRM_IIR * ((zz > noise ? zz - noise : 0.0f) - t->busy);
        return ll;
    }
    if (z2 < JSD_QRM + 2.0f) return 0.0f;
    ll = z2 - 1.0f - flog(1.0f + z2) - JSD_QRM;
    if (ll <= 0.0f) return 0.0f;
    t->busy = zz;
    return ll;
}

/* there is no signal: the gain of log likelihood if the noise is louder than it is known to be, as when a receiver's gain goes
 * up in a pause and its filter hides that from the noise bins; t->hum: how much better, or worse, that is than its being as
 * known, in which case it can become louder at any time. Either way there are clicks in it, as from static or the keying of a
 * station outside the filter: any power at a price */
static float hum_ll(JsdTok *t, float zz, float z2, float noise, float cost)
{
    float all = t->busy > noise ? t->busy : noise, z = zz / all, click = JSD_CLICK + flog(1.0f + z), a, b;
    b = (t->hum > -cost ? t->hum : -cost) + flog(noise / all) - (z < click ? z : click) + z2;
    t->busy = all + JSD_HUM_IIR * ((z < JSD_CLICK ? zz : JSD_CLICK * all) - all);
    click = JSD_CLICK + flog(1.0f + z2);
    a = z2 > click ? z2 - click : 0.0f;
    t->hum = b < a ? b - a : 0.0f;
    return b > a ? b : a;
}

/* the part phi of an edge step during which the key was down, and its variance factor (1: nothing learned) */
static float edge_part(float zr, float zi, float cr, float ci, float p2, float noise, float P, float *quant)
{
    float v = noise * 0.5f + P * 0.17f + JSD_MODEL * p2, g, x;
    if (p2 <= 1e-20f) { *quant = 1.0f; return 0.5f; }
    g = (p2 / 12.0f) / (p2 / 12.0f + v);
    x = (zr * cr + zi * ci) / p2;
    x = 0.5f + g * (x - 0.5f);
    *quant = 1.0f - g;
    return x < 0.05f ? 0.05f : (x > 0.95f ? 0.95f : x);
}

/* log likelihood of an edge step, in which the key is down for a part of the step that may be anything from 0 to 1 */
static float edge_ll(float zr, float zi, float cr, float ci, float p2, float noise, float P)
{
    float S = noise + P * (1.0f / 3.0f) + JSD_MODEL * p2, r = p2 / S, er, ei, x, q, w, hi;
    if (p2 <= 0.0f) {                                          /* nothing is known but how strong it may be */
        x = zr * zr + zi * zi;
        w = x > noise ? x : noise;
        q = flog(noise / S) - x / S;
        hi = flog(noise / w) - x / w - JSD_WEAKER;
        return q > hi ? q : hi;
    }
    if (r < 0.5f) {                                            /* too weak to tell the part */
        er = zr - 0.5f * cr; ei = zi - 0.5f * ci;
        S += p2 * (1.0f / 12.0f);
        return flog(noise / S) - (er * er + ei * ei) / S;
    }
    x = (zr * cr + zi * ci) / p2;
    q = (zr * zr + zi * zi - x * x * p2) / S;                  /* off the carrier's phase */
    w = sqrtf(2.0f * r);
    if (x > 0.5f) x = 1.0f - x;                                /* it is symmetric; from here the near end is 0 */
    hi = x >= 0.0f ? expf(survival((x - 1.0f) * w)) - expf(survival(x * w))          /* P(-x w < normal < (1 - x) w) */
                   : expf(survival(-x * w)) * (1.0f - expf(survival((1.0f - x) * w) - survival(-x * w)));
    q = flog(noise / S) - q + 0.5f * flog(3.1415927f / r) + flog(hi + 1e-12f);
    if (JSD_ODD > 0.0f) {                                      /* no part of the carrier as it was, but no stronger */
        S = noise + P + 0.5f * p2;
        x = flog(noise / S) - (zr * zr + zi * zi) / S - JSD_ODD;
        if (x > q) return x;
    }
    return q;
}

#define Q1 (1.0f / 12.0f)

/* the first mark of a transmission begins: nothing is known of its carrier but how strong it may be */
static void new_carrier(JsdTok *o, float level)
{
    o->cr = o->ci = o->dr = o->di = o->Ca = o->Cx = o->Cw = o->Dw = 0.0f;
    o->lev = level;
    o->Pa = o->Px = 0.5f * level;
    o->Da = o->Dx = level * (JSD_FADE_SD * JSD_FADE_SD);
    o->loose = 1.0f;
    o->amp = flog(level);
    o->lastMark = -1;
}

/* the next mark starts at a phase of its own; its power is known */
static void forget_phase(JsdTok *o)
{
    o->cr = o->ci = o->dr = o->di = o->Ca = o->Cx = o->Cw = o->Dw = 0.0f;
    o->Pa = o->Px = 0.5f * o->lev;
    o->Da = o->Dx = o->lev * (JSD_FADE_SD * JSD_FADE_SD);
}

/* a sender whose dashes turn out to be short */
static void short_dashes(JsdTok *o)
{
    o->x[JSD_RD] += JSD_BRIEF_BY;
    o->C[CI(JSD_RD, JSD_RD)] += JSD_BRIEF_SD * JSD_BRIEF_SD;
}

/* a sender who turns out to set the letters apart: both kinds of gaps are longer by the same factor */
static void set_apart(JsdTok *o)
{
    const float v = JSD_WIDE_SD * JSD_WIDE_SD;
    o->x[JSD_RL] += JSD_WIDE_BY; o->x[JSD_RW] += JSD_WIDE_BY;
    o->C[CI(JSD_RL, JSD_RL)] += v; o->C[CI(JSD_RW, JSD_RW)] += v; o->C[CI(JSD_RL, JSD_RW)] += v;
}

static void new_sender(JsdTok *o, float w)
{
    o->anew = o->wide = o->brief = o->room = JSD_NOT_SETTLED;
    o->gr = JSD_ECHO; o->gi = 0.0f;
    o->Vg = JSD_ECHO_SD * JSD_ECHO_SD;
    o->er = o->ei = o->Ve = o->miss = o->lr = o->li = 0.0f;
    o->quick = 1.0f;
    o->fade = JSD_AMP_FADE;
    o->swing = o->ahead = o->hp = o->hw = 0.0f;
    o->Vs = JSD_CHIRP_SD * JSD_CHIRP_SD;
    o->w = w;
    o->Vw = JSD_ROT_SD * JSD_ROT_SD;
}

static void no_carrier(JsdTok *o)
{
    o->phase = JSD_IDLE;
    o->cr = o->ci = o->dr = o->di = o->Pa = o->Px = o->Ca = o->Cx = o->Cw = o->Dw = o->Da = o->Dx = 0.0f;
}

/* how little the estimate of the carrier says of the power of the mark that begins */
static float looseness(const JsdTok *o, float p2)
{
    return JSD_LOOSE < 0.0f ? 1.0f : (o->Pa + o->Px) / (o->Pa + o->Px + p2 + JSD_LOOSE * o->lev);
}

/* the mark of t has ended, after len steps */
static void learn_level(JsdTok *o, const JsdTok *t, float p2, float noise, float len, int32_t step)
{
    float g, lp, fd;
    (void)amp_ll(t, p2, noise, len, &g, &lp, &fd);
    o->amp += g * (lp - o->amp);
    o->lev = expf(o->amp);
    o->fade = fd;
    o->lastMark = step;
}

/* ---- keying that is not Morse: the same search over the same samples, with the same model of the carrier, but the lengths of
 * its marks and gaps know no dots and dashes. Either each kind has a mean length and a spread, both learned, or the key is that
 * of a data signal, which may change over at every bit. The part of JsdTok that is Morse's timing holds what is known of them */
enum { KEY_BROAD, KEY_DATA, KEY_WAYS };                        /* JsdTok.node */
enum { KEY_N = 0, KEY_BIT_N = 2 };                             /* in C[]: how many marks, gaps and either count */
enum { KEY_MEAN = 0, KEY_VAR = 2, KEY_LEN = 4 };               /* in x[]: mean and variance of log lengths, mean length */

static void key_seed(JsdTok *t, int way)
{
    int k;
    t->node = (int16_t)way;
    for (k = 0; k < 2; k++) { t->x[KEY_MEAN + k] = JSD_KEY_MEAN; t->x[KEY_VAR + k] = JSD_KEY_VAR; t->C[KEY_N + k] = 0.0f; }
    t->x[KEY_LEN] = 12.0f;
    t->C[KEY_BIT_N] = 1.0f;
}

/* prepares the length model of a mark (0) or a gap (1) */
static void key_model(JsdTok *t, int gap, float quant)
{
    if (t->node == KEY_BROAD) {
        float m = t->x[KEY_MEAN + gap], e = expf(-m);
        float v = t->x[KEY_VAR + gap] * (1.0f + 1.0f / (t->C[KEY_N + gap] + JSD_KEY_MEAN_N)) + quant * e * e;
        t->mu[0] = m;
        t->is[0] = 1.0f / v;
        t->lc[0] = -0.5f * flog(6.2831853f * v) - m;
    } else {                                                   /* mu: the least length, is: the rate after it, lc: the density there */
        float bit = t->x[KEY_LEN] / (JSD_KEY_FLOOR + 1.442695f), w = 0.5f + 0.1f * bit;
        t->mu[0] = JSD_KEY_FLOOR * bit;
        t->is[0] = 0.693147f / bit;
        t->mu[1] = 0.5f / (w * w);
        t->lc[0] = flog(t->is[0] / (1.0f + 1.2533f * w * t->is[0]));
    }
}

static float key_ll(const JsdTok *t, float len)
{
    float x = len - t->mu[0];
    if (t->node == KEY_BROAD) return len_ll(flog(len), t->mu[0], t->is[0], t->lc[0]);
    return t->lc[0] - (x > 0.0f ? x * t->is[0] : x * x * t->mu[1]);
}

static float key_survival(const JsdTok *t, float len)
{
    float x = len - t->mu[0];
    if (t->node == KEY_BROAD) return survival((flog(len) - t->mu[0]) * sqrtf(t->is[0]));
    return x > 0.0f ? -x * t->is[0] : 0.0f;
}

static void key_learn(JsdTok *t, int gap, float len)
{
    if (t->node == KEY_BROAD) {
        float n = t->C[KEY_N + gap], k = n + JSD_KEY_MEAN_N, r = flog(len) - t->x[KEY_MEAN + gap];
        t->x[KEY_VAR + gap] += (r * r * k / (k + 1.0f) - t->x[KEY_VAR + gap]) / (n + JSD_KEY_VAR_N + 1.0f);
        t->x[KEY_MEAN + gap] += r / (k + 1.0f);
        if (t->x[KEY_MEAN + gap] < JSD_KEY_LEAST) t->x[KEY_MEAN + gap] = JSD_KEY_LEAST;
        if (n < JSD_KEY_LEARN) t->C[KEY_N + gap] = n + 1.0f;
    } else {
        t->x[KEY_LEN] += (len - t->x[KEY_LEN]) / (t->C[KEY_BIT_N] + 1.0f);
        if (t->x[KEY_LEN] < JSD_KEY_LEAST_LEN) t->x[KEY_LEN] = JSD_KEY_LEAST_LEN;
        if (t->C[KEY_BIT_N] < JSD_KEY_LEARN) t->C[KEY_BIT_N] += 1.0f;
    }
}

static float log_add(float a, float b)
{
    float hi = a > b ? a : b, lo = a > b ? b : a;
    return lo < hi - 12.0f ? hi : hi + log1pf(expf(lo - hi));
}

typedef struct { float score, all, phi, quant, len, p2; int src; } KeyWay;    /* the best way into a segment, and all together */
static void key_propose(KeyWay *to, const KeyWay *w)
{
    float all = log_add(to->all, w->score);
    if (w->score > to->score) *to = *w;
    to->all = all;
}

/* one step of it: by how much its log likelihood ratio against "no signal" has changed. Unlike the search for the text, which
 * is after the best one, this sums over all hypotheses: where noise hides the edges, very many are about as good */
static float key_step(Jsd *d, float re, float im, float z2, float noise, float level)
{
    enum { TO_GAP, TO_MARK, TO_NEW, TO_AGAIN, TO };            /* the last two: a mark that begins a transmission, or a new carrier */
    KeyWay to[KEY_WAYS][TO], w = { NEG, NEG, 0.0f, 1.0f, 0.0f, 0.0f, 0 };
    JsdTok out[JSD_KEY_MAX + KEY_WAYS * TO + 1];
    float best = NEG, over = NEG, overAll = NEG, sum = 0.0f, floor_;
    int i, k, g, m = 0, last = 0;
    for (k = 0; k < KEY_WAYS; k++) for (g = 0; g < TO; g++) to[k][g] = w;
    for (i = 0; i < d->nKey; i++) {
        JsdTok *t = &d->key[i], *o = &out[m];
        float cr, ci, p2, P, le;
        w.src = i;
        carrier_step(t);
        cr = t->cr; ci = t->ci; P = t->Pa + t->Px;
        if (t->phase == JSD_IDLE) { cr = ci = 0.0f; P = level; }
        else carrier_at_edge(t, &cr, &ci);
        w.p2 = p2 = cr * cr + ci * ci;
        le = edge_ll(re, im, cr, ci, p2, noise, P) + z2;
        w.phi = edge_part(re, im, cr, ci, p2, noise, P, &w.quant);
        *o = *t;
        if (t->phase == JSD_IDLE) {
            w.score = t->score + JSD_START + le - 0.6931f * (t->start ? 2.0f : 1.0f);
            w.quant = 1.0f;
            for (k = 0; k < KEY_WAYS; k++) key_propose(&to[k][TO_NEW], &w);
            if (t->start) { w.score += 0.6931f; key_propose(&to[t->node][TO_AGAIN], &w); }
            o->score += hum_ll(o, re * re + im * im, z2, noise, d->hum);
            o->rank = o->score;
        } else {
            float lp, fd, gn, len;
            int mark = t->phase == JSD_MARK;
            w.len = (float)(d->step - t->start) - 1.0f + t->phi + (mark ? w.phi : 1.0f - w.phi);
            if (w.len > 0.5f) {
                w.score = t->score + le + key_ll(t, w.len) + (mark ? t->loose * amp_ll(t, p2, noise, w.len, &gn, &lp, &fd) : 0.0f);
                if (mark) w.phi = 1.0f - w.phi;
                key_propose(&to[t->node][mark ? TO_GAP : TO_MARK], &w);
                if (mark) {
                    overAll = log_add(overAll, w.score - JSD_KEY_END);
                    if (w.score - JSD_KEY_END > over) { over = w.score - JSD_KEY_END; last = i; }
                }
            }
            len = (float)(d->step - t->start) + t->phi;
            o->score += mark ? mark_ll(o, re, im, z2, noise) : quiet_ll(o, re, im, z2, noise);
            o->rank = o->score + key_survival(o, len);
            if (!mark && len > JSD_KEY_OVER) {
                overAll = log_add(overAll, o->rank);
                if (o->rank > over) { over = o->rank; last = i; }
            }
            if (len > (mark ? 200.0f : JSD_KEY_LONG)) continue;
        }
        if (o->rank > best) best = o->rank;
        m++;
    }
    for (k = 0; k < KEY_WAYS; k++) for (g = 0; g < TO; g++) {
        const JsdTok *t;
        JsdTok *o = &out[m];
        w = to[k][g];
        if (w.all < best - JSD_KEY_BEAM) continue;
        t = &d->key[w.src];
        *o = *t;
        o->score = o->rank = w.all;
        o->phi = w.phi;
        o->start = d->step;
        o->busy = 0.0f;
        o->phase = g == TO_GAP ? JSD_EGAP : JSD_MARK;
        if (g != TO_GAP) swing_again(o, w.phi);
        if (g >= TO_NEW) {
            if (g == TO_NEW) { key_seed(o, k); new_sender(o, d->rot0); }
            else if (t->phase == JSD_EGAP) key_learn(o, 1, w.len);
            new_carrier(o, level);
        } else {
            key_learn(o, g == TO_MARK, w.len);
            if (g == TO_GAP) {
                float least = JSD_KEY_WEAK * noise > JSD_KEY_WEAKER * level ? JSD_KEY_WEAK * noise : JSD_KEY_WEAKER * level;
                learn_level(o, t, w.p2, noise, w.len, d->step);
                if (o->lev < least) { o->lev = least; o->amp = flog(least); }
            }
            else o->loose = looseness(o, w.p2);
        }
        key_model(o, g == TO_GAP, 2.0f * Q1 * w.quant + 0.003f);
        if (o->rank > best) best = o->rank;
        m++;
    }
    if (!m || over > best - 3.0f * JSD_KEY_BEAM) {
        if (over > NEG / 2) { out[m] = d->key[last]; no_carrier(&out[m]); out[m].busy = 0.0f; out[m].hum = NEG; }
        else token_idle(&out[m]);
        out[m].score = out[m].rank = over > NEG / 2 ? overAll : 0.0f;
        if (out[m].rank > best) best = out[m].rank;
        m++;
    }
    for (floor_ = best - JSD_KEY_BEAM;; floor_ += 0.25f * (best - floor_)) {      /* the best of them, and one that waits */
        for (i = k = 0; i < m; i++) k += out[i].rank >= floor_;
        if (k < JSD_KEY_MAX) break;
    }
    for (i = d->nKey = 0, last = -1; i < m; i++) {
        if (out[i].rank < floor_ && (out[i].phase != JSD_IDLE || out[i].rank < best - 3.0f * JSD_KEY_BEAM)) continue;
        out[i].score -= best; out[i].rank -= best;
        sum += expf(out[i].rank);
        if (out[i].phase == JSD_IDLE) {
            if (last >= 0) {
                JsdTok *q = &d->key[last];
                float all = log_add(out[i].rank, q->rank);
                if (out[i].rank > q->rank) *q = out[i];
                q->score = q->rank = all;
                continue;
            }
            last = d->nKey;
        }
        d->key[d->nKey++] = out[i];
    }
    sum = logf(sum);
    best += sum - d->keySum;
    d->keySum = sum;
    return best;
}

/* the same for a carrier that is there all the time: the key is down in every step */
static float still_step(Jsd *d, float re, float im, float z2, float noise, float level)
{
    JsdTok *t = &d->still;
    if (t->phase == JSD_IDLE) { new_sender(t, d->rot0); new_carrier(t, level); t->phase = JSD_MARK; }
    carrier_step(t);
    return carrier_ll(t, re, im, z2, noise, t->lev, 0.0f);
}

/* the rank from which on the hypotheses are kept: those within the beam, but no more than most, and beyond it no more than
 * few with these, by a histogram of their ranks. Those farther than wide below the best have been dropped before */
static float keep_most(const JsdTok *t, int m, float best, float wide, int most, int few)
{
    enum { BINS = 512 };
    const float width = JSD_FAR / BINS;
    int hist[BINS] = { 0 }, n = 0, i, b;
    if (few > most) few = most;
    if (m <= few) return best - wide;
    for (i = 0; i < m; i++) {
        b = (int)((best - t[i].rank) / width);
        if (b < BINS) hist[b < 0 ? 0 : b]++;
    }
    for (b = 0; b < BINS && (float)b * width < wide && n + hist[b] <= ((float)b * width < JSD_BEAM ? most : few); b++) n += hist[b];
    return best - b * width;
}

/* the mark of hypothesis i ends in this step, with that score: an element's gap follows, or the letter ends as well. What is not
 * settled about the sender's ways is, one way and the other; heard: whether an echo would be; least: what has no better score will
 * not live */
static void end_mark(Jsd *d, int i, float s, float phi, int brief, int heard, float least)
{
    JsdShared *S = d->s;
    const JsdTok *t = &d->cur[i];
    Lm *L = &S->lm[t->lm];
    const Node *nd = &T[t->node];
    const int b = lub_of(t->x[JSD_LU]);
    int way;
    if (s <= least - 0.01f) return;                            /* what follows costs, but for rounding */
    for (way = 0; way < 4; way++) {
        const int a = way & 1 ? JSD_STARTS_ANEW : t->anew == JSD_NOT_SETTLED ? JSD_RUNS_ON : t->anew;
        const int r = way & 2 ? JSD_SPECIAL : t->room == JSD_NOT_SETTLED ? JSD_USUAL : t->room;
        const float sw = s - (way & 1 ? JSD_ANEW : 0.0f) - (way & 2 ? JSD_ROOM : 0.0f);
        if ((way & 1 && t->anew != JSD_NOT_SETTLED) || (way & 2 && (t->room == JSD_SPECIAL || !heard)) || sw <= least) continue;
        if (nd->child[0] >= 0 || nd->child[1] >= 0)
            propose(S, KEY_WAY(a, t->wide, brief, r) | key_of(KIND_EGAP, t->node, b, 0, L->state), sw, 1.0f - phi, i, 0);
#ifdef JSD_LAB
        if (nd->chr >= 0 && forced(depth_of(d, t->hist), nd->chr))
#else
        if (nd->chr >= 0)
#endif
        {
            const uint64_t key = key_of(KIND_CGAP, 0, b, 0, lm_after(L, t->node));
            const float sc = sw + L->code[t->node] - L->mass[t->node];
            if (sc <= least) continue;
            propose(S, KEY_WAY(a, t->wide == JSD_NOT_SETTLED ? JSD_USUAL : t->wide, brief, r) | key, sc, 1.0f - phi, i, 0);
            if (t->wide == JSD_NOT_SETTLED) propose(S, KEY_WAY(a, JSD_SPECIAL, brief, r) | key, sc - JSD_WIDE, 1.0f - phi, i, 0);
        }
    }
}

void jsd_step(Jsd *d, float re, float im, float noise, float level)
{
    int i, k, m = 0;
    const float beam = d->near < d->few ? JSD_FAR : JSD_BEAM;  /* what is farther below the best is dropped at once */
    float bestRank = NEG, z2 = (re * re + im * im) / noise, floor_, sum = 0.0f;
    JsdShared *S = d->s;
    JsdTok *out = S->out;

    if (d->freeCount < JSD_POOL / 4) pool_gc(d);
    if (S->nLmFree < LMS / 4) lm_gc(S);

    /* 1. every hypothesis: its segment goes on, or this step is the edge that ends it */
    for (i = 0; i < d->n; i++) {
        JsdTok *t = &d->cur[i];
        Lm *L = &S->lm[t->lm];
        const float least = bestRank - beam;                   /* what is to live must score more, as far as is known yet */
        const uint64_t ways = KEY_WAY(t->anew, t->wide, t->brief, t->room);
        float cr, ci, p2, P, le, quant, phi, len, ll;
        carrier_step(t);
        cr = t->cr; ci = t->ci; P = t->Pa + t->Px;
        if (t->phase == JSD_IDLE) { cr = ci = 0.0f; P = level; }
        else carrier_at_edge(t, &cr, &ci);
        p2 = cr * cr + ci * ci;
        le = edge_ll(re, im, cr, ci, p2, noise, P) + z2;
        phi = edge_part(re, im, cr, ci, p2, noise, P, &quant);

        if (t->phase == JSD_MARK) {
            len = (float)(d->step - t->start) - 1.0f + t->phi + phi;
            if (len > 0.6f) {
                const int loud = p2 > JSD_ROOM_HEARD * noise, unsettled = t->brief == JSD_NOT_SETTLED && T[t->node].elem;
                float s, g, lp, fd;
                ll = flog(len);
                s = t->score + le + t->loose * amp_ll(t, p2, noise, len, &g, &lp, &fd);
                end_mark(d, i, s + len_ll(ll, t->mu[0], t->is[0], t->lc[0]), phi, unsettled ? JSD_USUAL : t->brief, loud, least);
                if (unsettled) {
                    JsdTok o = *t;
                    short_dashes(&o);
                    model(&o, 1, 2.0f * Q1 * quant + 0.003f, &o.mu[0], &o.is[0], &o.lc[0]);
                    end_mark(d, i, s + len_ll(ll, o.mu[0], o.is[0], o.lc[0]) - JSD_BRIEF, phi, JSD_SPECIAL, loud, least);
                }
            }
            /* key down for the whole step */
            {
                JsdTok *o = &out[m];
                float gain;
                *o = *t;
                gain = mark_ll(o, re, im, z2, noise);
                o->score = t->score + gain;
                len = (float)(d->step - t->start) + t->phi;
                o->rank = o->score + survival((flog(len) - t->mu[0]) * sqrtf(t->is[0]));
                if (len < 200.0f && o->rank > bestRank - beam) {
                    if (o->rank > bestRank) bestRank = o->rank;
                    m++;
                }
            }
            continue;
        }
        /* key up: the mark that follows may start now */
        if (t->phase == JSD_IDLE) {
            float s = t->score + JSD_START + le;
            const int far = s <= least;                               /* no chance: the usual case while something is sent */
            if (!far && t->x[JSD_LU] > NEG / 2) {                     /* the sender heard before */
                int b = lub_of(t->x[JSD_LU]);
                for (k = 0; k < 2; k++) {
                    int c = T[0].child[k];
                    propose(S, ways | key_of(KIND_MARK, c, b, 1, L->state), s - 0.7f + L->mass[c], phi, i, 5);
                }
                s -= 0.7f;
            }
            for (k = 0; k < 2 * JSD_SEEDS && !far; k++) {
                int c = T[0].child[k & 1], b = lub_of(seedLu[k >> 1]);
                propose(S, KEY_WAY(JSD_NOT_SETTLED, JSD_NOT_SETTLED, JSD_NOT_SETTLED, JSD_NOT_SETTLED)
                           | key_of(KIND_MARK, c, b, 1, L->state),
                        s + seedLp[k >> 1] + L->mass[c], phi, i, 8 + (k >> 1));
            }
            out[m] = *t;
            out[m].score += hum_ll(&out[m], re * re + im * im, z2, noise, d->hum);
            out[m].rank = out[m].score;
            if (out[m].rank > bestRank) bestRank = out[m].rank;
            m++;
            continue;
        }
        len = (float)(d->step - t->start) - 1.0f + t->phi + 1.0f - phi;
        if (len > 0.5f) {
            int b = lub_of(t->x[JSD_LU]);
            ll = flog(len);
            if (t->phase == JSD_EGAP) {
                const float *Mx = L->mass;
                float s = t->score + le + len_ll(ll, t->mu[0], t->is[0], t->lc[0]) - Mx[t->node];
                for (k = 0; k < 2; k++) {
                    int c = T[t->node].child[k];
                    if (c < 0 || s + Mx[c] <= least) continue;
                    propose(S, ways | key_of(KIND_MARK, c, b, 0, L->state), s + Mx[c], phi, i, 2);
                }
            } else {
                const Lm *W = &S->lm[t->lmEnd];
                float s = t->score + le;
                float sl = s + len_ll(ll, t->mu[0], t->is[0], t->lc[0]);
                float sw = s + len_ll(ll, t->mu[1], t->is[1], t->lc[1]);
                float go = sl + LP_GO, stray = sw + LP_STRAY, run = sl + L->end + LP_RUN, end = sw + L->end + LP_END;
                const float *Ml = L->mass, *Mw = W->mass;
                for (k = 0; k < 2; k++) {
                    const int c = T[0].child[k];
                    const float on = (go > stray ? go : stray) + Ml[c], next = (end > run ? end : run) + Mw[c];
                    if (on > least)
                        propose(S, ways | key_of(KIND_MARK, c, b, 0, L->state), on, phi, i, go > stray ? 3 : CLS_STRAY);
                    if (next > least)
                        propose(S, ways | key_of(KIND_MARK, c, b, 0, W->state), next, phi, i, end > run ? 4 : CLS_RUN);
                }
            }
        }
        /* key up for the whole step */
        {
            JsdTok *o = &out[m];
            float x;
            len = (float)(d->step - t->start) + t->phi;
            ll = flog(len);
            *o = *t;
            o->score += quiet_ll(o, re, im, z2, noise);
            x = survival((ll - t->mu[0]) * sqrtf(t->is[0]));
            if (t->phase == JSD_CGAP) {
                float y = survival((ll - t->mu[1]) * sqrtf(t->is[1])), wide = (1.0f - L->pEnd) * JSD_STRAY + L->pEnd * (1.0f - JSD_RUN_ON);
                x = flog(0.95f * ((1.0f - wide) * expf(x) + wide * expf(y)) + 0.05f);
                y = len * expf(-t->x[JSD_LU]);
                if (t->wide == JSD_SPECIAL) y *= expf(JSD_RL_MEAN - t->x[JSD_RL]);
                if (y > JSD_IDLE_UNITS && len > 40.0f) {       /* the transmission is over */
                    propose(S, key_of(KIND_IDLE, 0, 0, 0, 0), o->score + x, 0.0f, i, 6);
                    continue;
                }
                if (y > JSD_BREAK_UNITS) {
                    float early = y < JSD_BREAK_LATE ? (JSD_BREAK_LATE - y) * JSD_BREAK_EARLY : 0.0f;
                    propose(S, key_of(KIND_IDLE, 0, 0, 0, 0), o->score + x - JSD_BREAK - early, 0.0f, i, 6);
                }
            }
            o->rank = o->score + x;
            if (o->rank > bestRank - beam) {
                if (o->rank > bestRank) bestRank = o->rank;
                m++;
            }
        }
    }

    /* 2. the segments that start at this step */
    for (k = 0; k < S->nTouched; k++)
        if (S->slot[S->touched[k]].score > bestRank) bestRank = S->slot[S->touched[k]].score;
    floor_ = bestRank - beam;
    for (k = 0; k < S->nTouched; k++) {
        Slot *s = &S->slot[S->touched[k]];
        int kind = KEY_KIND(s->key);
        /* one that needs a place in the history when there is none left is dropped */
        if (s->score > floor_ && m < JSD_MAX + JSD_FRESH && d->freeCount > 0) {
            const JsdTok *t = &d->cur[s->src];
            JsdTok *o = &out[m];
            float p2, quant, len;
            *o = *t;
            p2 = o->cr * o->cr + o->ci * o->ci;
            (void)edge_part(re, im, o->cr, o->ci, p2, noise, o->Pa + o->Px, &quant);
            if (s->cls >= 5) quant = 1.0f;
            quant = 2.0f * Q1 * quant + 0.003f;
            o->score = s->score;
            o->phi = s->phi;
            o->start = d->step;
            o->busy = 0.0f;
            if (kind == KIND_IDLE) {                                   /* idle: the text so far ends here */
                no_carrier(o);
                o->hum = NEG;
                o->lm = o->lmEnd = 0;
                o->rank = o->score;
                o->node = 0;
            } else if (kind == KIND_MARK) {                            /* a mark */
                int node = KEY_NODE(s->key);
                o->phase = JSD_MARK;
                if (o->room == JSD_SPECIAL) { echo_step(o); o->miss = JSD_ECHO_RISE; }
                swing_again(o, s->phi);
                if (s->cls >= 5) {                             /* the first of a transmission */
                    if (s->cls >= 8) {
                        seed_timing(o, seedLu[s->cls - 8]);
                        new_sender(o, d->rot0);
                    } else {
                        o->C[0] += 0.004f;
                    }
                    o->fit += text_ll(S, t, 1, node, 3) - JSD_FIT_START + (s->cls >= 8 ? seedLp[s->cls - 8] : 0.0f);
                    if (o->hist >= 0) o->hist = pool_new(d, o->hist, JSD_NEW);
                    new_carrier(o, level);
                } else {
                    int gap = abs(s->cls);
                    len = (float)(d->step - t->start) - 1.0f + t->phi + 1.0f - s->phi;
                    o->fit = fitted(t, flog(len), len, gap == 4) + text_ll(S, t, 1, node, s->cls);
                    learn(o, gap, flog(len), quant);
                    o->loose = looseness(o, p2);
                    if (gap == 4) o->hist = pool_new(d, o->hist, JSD_SPACE);
                    if (s->cls == 4 || s->cls == CLS_RUN) o->lm = t->lmEnd;
                }
                o->node = (int16_t)node;
                model(o, T[node].elem, quant, &o->mu[0], &o->is[0], &o->lc[0]);
                o->rank = o->score;
            } else {
                len = (float)(d->step - t->start) - 1.0f + t->phi + 1.0f - s->phi;
                learn_level(o, t, p2, noise, len, d->step);
                o->brief = (uint8_t)KEY_BRIEF(s->key);
                if (o->brief == JSD_SPECIAL && t->brief != JSD_SPECIAL) {
                    short_dashes(o);
                    model(o, 1, quant, &o->mu[0], &o->is[0], &o->lc[0]);
                }
                o->fit = fitted(o, flog(len), len, 0);
                learn(o, T[t->node].elem, flog(len), quant);
                o->room = (uint8_t)KEY_ROOM(s->key);
                if (o->room == JSD_SPECIAL) start_echo(o);
                o->anew = (uint8_t)KEY_ANEW(s->key);
                if (o->anew == JSD_STARTS_ANEW) forget_phase(o);
                o->wide = (uint8_t)KEY_WIDE(s->key);
                if (o->wide == JSD_SPECIAL && t->wide != JSD_SPECIAL) set_apart(o);
                if (kind == KIND_EGAP) {
                    o->phase = JSD_EGAP;
                    model(o, 2, quant, &o->mu[0], &o->is[0], &o->lc[0]);
                } else {
                    int chr = T[t->node].chr, a = lm_of(S, lm_after(&S->lm[t->lm], t->node));
                    int b = a < 0 ? -1 : lm_of(S, lm_ended(&S->lm[a]));
                    if (b < 0) { s->score = NEG; continue; }   /* no room for the text's state */
                    o->fit += text_ll(S, t, 0, 0, 0);
                    o->phase = JSD_CGAP;
                    o->hist = pool_new(d, t->hist, chr);
                    o->lm = (int16_t)a; o->lmEnd = (int16_t)b;
                    o->node = 0;
                    model(o, 3, quant, &o->mu[0], &o->is[0], &o->lc[0]);
                    model(o, 4, quant, &o->mu[1], &o->is[1], &o->lc[1]);
                }
                o->rank = o->score;
            }
            m++;
        }
        s->score = NEG;
    }
    S->nTouched = 0;

    /* 3. keep the best */
    if (!m) {                                                  /* a key that stays down is no code: wait for the next transmission */
        token_idle(&out[0]);
        out[0].hist = d->cur[d->best].hist;
        out[0].rank = bestRank = 0.0f;
        m = 1;
    }
    floor_ = keep_most(out, m, bestRank, beam, d->most, d->few);
    for (i = k = 0; i < m; i++) k += out[i].rank >= floor_;
    if (k + 1 > d->cap) {                                      /* 1: the way to begin anew, below */
        JsdTok *more = malloc((size_t)(k + k / 2 + 1) * sizeof(JsdTok));
        if (more) { free(d->cur); d->cur = more; d->cap = k + k / 2 + 1; }
        else floor_ = keep_most(out, m, bestRank, beam, d->cap, d->few);  /* no memory: with those there is room for */
    }
    d->best = d->near = 0;
    for (i = k = 0; i < m; i++) {
        if (out[i].rank < floor_ || k == d->cap) continue;
        d->cur[k] = out[i];
        d->cur[k].score -= bestRank;
        d->cur[k].rank -= bestRank;
        if (d->cur[k].rank > d->cur[d->best].rank) d->best = k;
        d->near += d->cur[k].rank > -JSD_BEAM;
        if (d->cur[k].rank > -8.0f) sum += expf(d->cur[k].rank);
        k++;
    }
    d->base += bestRank;
    for (i = 0; i < k; i++) if (d->cur[i].phase == JSD_IDLE) break;
    if (i == k && k < d->cap) {                                /* the search must not be left without a way to begin anew */
        d->cur[k] = d->cur[d->best];
        no_carrier(&d->cur[k]);
        d->cur[k].lm = d->cur[k].lmEnd = 0;
        d->cur[k].node = 0;
        d->cur[k].busy = 0.0f;
        d->cur[k].hum = NEG;
        d->cur[k].start = d->step;
        d->cur[k].score = d->cur[k].rank = -JSD_NET;
        k++;
    }
    d->n = k;
    {
        float other = key_step(d, re, im, z2, noise, level), still = still_step(d, re, im, z2, noise, level);
        const int a = d->cur[d->best].phase, b = d->key[0].phase;
        if (a != JSD_IDLE || b != JSD_IDLE) d->gaps -= d->gaps / JSD_FIT_STEPS;
        sum = logf(sum);
        if (a != JSD_MARK && b != JSD_MARK) d->gaps += bestRank + sum - d->sum - other;
        if (a != JSD_IDLE) d->held += bestRank + sum - d->sum - still - d->held / JSD_FIT_STEPS;
        d->sum = sum;
    }
    d->step++;
}

void jsd_finish(Jsd *d)
{
    int i, best = -1, chr = -1;
    float top = NEG;
    for (i = 0; i < d->n; i++) {
        const JsdTok *t = &d->cur[i];
        float s = t->rank, len = (float)(d->step - t->start) - 1.0f + t->phi;
        int c = T[t->node].chr;
        if (t->phase == JSD_MARK || t->phase == JSD_EGAP) s -= JSD_CUT;
        if (s > top) { top = s; best = i; chr = -1; }          /* a code cut short, or none begun */
        if (c < 0 || t->phase == JSD_CGAP || t->phase == JSD_IDLE || (t->phase == JSD_MARK && len < 0.6f)) continue;
        s += JSD_CUT;
#ifdef JSD_LAB
        if (!forced(depth_of(d, t->hist), c)) continue;
#endif
        s += d->s->lm[t->lm].code[t->node] - d->s->lm[t->lm].mass[t->node];
        if (t->phase == JSD_MARK) {                            /* the mark may have ended just when the input did */
            float ll = flog(len);
            s += len_ll(ll, t->mu[0], t->is[0], t->lc[0]) - survival((ll - t->mu[0]) * sqrtf(t->is[0]));
        }
        if (s > top) { top = s; best = i; chr = c; }
    }
    if (best < 0) return;
    d->best = best;
    if (chr < 0) return;
    if (!d->freeCount) pool_gc(d);
    if (d->freeCount) d->cur[best].hist = pool_new(d, d->cur[best].hist, chr);
}

#ifdef JSD_LAB
double jsd_edge_test(float p2, float P, const float *zr, const float *zi, int n)
{
    double a = 0;
    int i;
    for (i = 0; i < n; i++) a += exp(edge_ll(zr[i], zi[i], sqrtf(p2), 0.0f, p2, 1.0f, P) + zr[i] * zr[i] + zi[i] * zi[i]);
    return a / n;
}

#endif

int jsd_read(Jsd *d, JsdChar *out, int cap, int margins)
{
    const JsdTok *b = &d->cur[d->best];
    int32_t h, node[JSD_KEEP];
    float tol;
    int n = 0, i, k, after = b->phase == JSD_IDLE ? JSD_OVER : b->phase == JSD_CGAP ? JSD_OPEN : JSD_LETTER;
    if (cap > JSD_KEEP) cap = JSD_KEEP;
    for (h = b->hist; h >= 0 && n < cap; h = d->pool[h].parent) {
        const JsdNode *q = &d->pool[h];
        if (q->chr < 0) { after = q->chr == JSD_SPACE ? JSD_WORD : JSD_OVER; continue; }
        out[n].step = q->step;
        out[n].chr = q->chr;
        out[n].after = (uint8_t)after;
        out[n].margin = VAIL_CONF_MAX;
        node[n++] = h;
        after = JSD_LETTER;
    }
    tol = b->x[JSD_LU] > NEG / 2 ? expf(b->x[JSD_LU]) : 4.0f;
    for (k = 0; margins && k < d->n; k++) {                    /* newest first: what of it each of the others has too */
        const JsdTok *t = &d->cur[k];
        float gap = b->rank - t->rank;
        if (k == d->best) continue;
        for (i = 0, h = t->hist; i < n && h != node[i];) {
            const JsdNode *q = h >= 0 ? &d->pool[h] : NULL;
            float late = q ? (float)(q->step - out[i].step) : 0.0f;
            if (q && q->chr < 0) h = q->parent;
            else if (q && q->chr == out[i].chr && fabsf(late) <= tol) { i++; h = q->parent; }
            else if (q && late > 0.0f) h = q->parent;
            else { if (gap < out[i].margin) out[i].margin = gap; i++; }
        }
    }
    for (i = 0; i < n / 2; i++) { JsdChar c = out[i]; out[i] = out[n - 1 - i]; out[n - 1 - i] = c; }
    return n;
}

int32_t jsd_now(const Jsd *d) { return d->step; }
double jsd_evidence(const Jsd *d) { return d->base + d->cur[d->best].rank; }
float jsd_fit(const Jsd *d) { return d->cur[d->best].fit; }

static float part(float x) { return x < 0.0f ? 0.0f : x > 1.0f ? 1.0f : x; }

/* the timing score is too high now and then, where Morse's hypotheses put the edges where Morse wants them. Other keying, whose
 * hypotheses are free to put them anywhere, then explains the gaps better. While the key is down the two differ in what they
 * have learned of the carrier, which for a loud signal comes to far more than its timing and tells nothing of it. How likely
 * the speed is, both forget after the first seconds. A weak station's letters are never sure, so what is certain about it has to
 * be enough; and what is hardly better than a steady carrier is one */
float jsd_sure(const Jsd *d)
{
    const float usual = logf((float)(1200.0 / STEP_MS / JSD_WPM0)), lu = d->cur[d->best].x[JSD_LU];
    float x = lu > NEG / 2 ? (lu - usual) / (float)JSD_WPM_SD : 0.0f;
    float y = jsd_fit(d) - JSD_SURE_SPEED * x * x, gaps = JSD_SURE_GAPS * d->gaps, all;
    if (gaps < -JSD_SURE_GAPS_MOST) gaps = -JSD_SURE_GAPS_MOST;
    if (gaps > JSD_SURE_GAPS_MOST) gaps = JSD_SURE_GAPS_MOST;
    all = part((y - JSD_SURE_ALL_FIT) / JSD_SURE_ALL_OVER) * part(1.0f + d->gaps / JSD_SURE_ALL_GAPS)
          * part(d->held / JSD_SURE_ALL_HELD - 1.0f);
    return (y < JSD_SURE_FIT ? y : JSD_SURE_FIT) + gaps + JSD_SURE_ALL * all - JSD_SURE_STILL * part(1.0f - d->held / JSD_SURE_HELD);
}

int jsd_sending(const Jsd *d) { return d->cur[d->best].phase != JSD_IDLE; }
int jsd_active(const Jsd *d) { return d->n; }
void jsd_effort(Jsd *d, int most, int few)
{
    d->most = most < JSD_LEAST ? JSD_LEAST : most > JSD_MAX ? JSD_MAX : most;
    d->few = few < d->most ? few : d->most;
}

int jsd_wants(const Jsd *d) { return d->near > d->most * 3 / 4 ? JSD_MAX : d->near + d->near / 4; }

float jsd_dot(const Jsd *d)
{
    const JsdTok *t = &d->cur[d->best];
    return t->x[JSD_LU] > NEG / 2 ? expf(t->x[JSD_LU]) : 0.0f;
}

float jsd_wpm(const Jsd *d)
{
    float u = jsd_dot(d);
    return u > 0.0f ? 1200.0f / STEP_MS / u : 0.0f;
}

float jsd_power(const Jsd *d)
{
    const JsdTok *t = &d->cur[d->best];
    return t->lastMark >= 0 ? expf(t->amp) : 0.0f;
}

#ifdef JSD_LAB
#include <stdio.h>
void jsd_dump(const Jsd *d, void *file)
{
    const JsdTok *t = &d->cur[d->best];
    JsdChar c[JSD_KEEP];
    int i, n = jsd_read((Jsd *)d, c, 20, 0);
    fprintf(file, "step %d n=%d phase=%d node=%d start=%d", d->step, d->n, t->phase, t->node, t->start);
    fprintf(file, " score=%.2f rank=%.2f", t->score, t->rank);
    fprintf(file, " |c|2=%.4g P=%.4g w=%.4f", t->cr * t->cr + t->ci * t->ci, t->Pa + t->Px, t->w);
    fprintf(file, " u=%.2f sd=%.3f jit=%.3f a=%.2f,%.2f,%.2f,%.2f :", exp(t->x[JSD_LU]), sqrt(t->C[0]), sqrt(t->jit), t->x[1], t->x[2],
            t->x[3], t->x[4]);
    for (i = 0; i < n; i++) fprintf(file, " %s@%d%s", chr_table_out(c[i].chr), c[i].step, c[i].after >= JSD_WORD ? " _" : "");
    fputc('\n', file);
}
#endif
