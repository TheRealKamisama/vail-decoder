/* SPDX-License-Identifier: GPL-3.0-or-later */
/* JSD — joint sequence decoder: one search over text, speed, element timing and the carrier's amplitude, phase and
 * frequency (docs/joint-decoder.md).
 *
 * Input is one complex baseband sample of the channel per step (key down: a slowly varying complex amplitude; key up:
 * noise only) with the noise power of that sample. Every hypothesis is a path through the code trie that carries its own
 * dot length, dash and gap ratios, timing jitter and carrier estimate, all learned from the elements on its own path, so
 * there is no separate phase in which the speed is acquired. */
#ifndef VAIL_JSD_H
#define VAIL_JSD_H

#include <stdint.h>

#define JSD_NODES     81            /* CVD's trie: 64 codes */
#define JSD_LUB       34            /* bins of the logarithm of the dot length, for recombination */

/* the timing state: log of the steps per unit; weight, by which every mark is longer and every gap shorter, in units; log
 * deviations of dash, letter gap and word gap from 3, 3 and 7 units */
enum { JSD_LU, JSD_WT, JSD_RD, JSD_RL, JSD_RW, JSD_NX };
#define JSD_NC (JSD_NX * (JSD_NX + 1) / 2)

typedef struct {
    float score;                    /* log likelihood ratio against "no signal", priors included, without the running
                                     * segment's duration */
    float rank;                     /* score with the running segment's survival probability: what the beam compares */
    float cr, ci, dr, di, w;        /* carrier: the complex amplitude expected, its change per step (fading), its rotation */
    float Pa, Da, Ca;               /* variances of the first two and their covariance along the carrier ... */
    float Px, Dx, Cx;               /* ... and across it */
    float Vw, Cw, Dw;               /* variance of the rotation, and its covariances with the last two, x the amplitude */
    float lev, loose;               /* exp(amp); how little the carrier's estimate said of the running mark's power, 0 to 1 */
    float x[JSD_NX], C[JSD_NC];     /* timing (JSD_LU..) and the lower triangle of its covariance */
    float jit, nj;                  /* element jitter variance, its weight in elements */
    float amp, fade;                /* log of the marks' power, and the variance it gains per step */
    float fit;                      /* how much better Morse explains its lengths than lengths at random would, leaky */
    float phi;                      /* part of the running segment's first step that belongs to it */
    float mu[2], is[2], lc[2];      /* running segment: log mean, inverse variance, log norm; [1] = word gap */
    int32_t start, hist, lastMark;  /* start: of the running segment; lastMark: the step the last finished mark ended */
    int16_t node;                   /* in the trie of codes */
    int16_t lm, lmEnd;              /* the language model after the text so far; if the word ends here as well (JSD_CGAP) */
    uint8_t phase;                  /* JSD_MARK .. */
    uint8_t anew;                   /* JSD_RUNS_ON .. */
    uint8_t wide, brief, room;      /* JSD_USUAL .. */
    float quick;                    /* how fast the carrier fades, times JSD_Q_FADE: learned from how well it is foreseen */
    float busy;                     /* power of something else that is heard while the key is up, 0: there is none; in JSD_IDLE
                                     * the level of the noise if it is louder than known, ... */
    float hum;                      /* ... and how much better that explains it, at most 0 */
    float er, ei, Ve, Ne;           /* the echo that is heard of the last mark, its variance, and what that gains in a step */
    float gr, gi, Vg;               /* what the first step after a mark has of it, over the mark's carrier, and the variance */
    float lr, li;                   /* that carrier */
    float miss;                     /* the part of that by which the mark that is sent is weaker yet; in that first step 1, then 0 */
    float swing, Vs;                /* chirp: how far the carrier's phase swings after the key goes down, rad, and the variance */
    float ahead;                    /* the part of the swing that is yet to come */
    float hp, hw;                   /* by how much phase and rotation of the carrier are wrong for each rad the swing is wrong */
} JsdTok;

enum { JSD_MARK, JSD_EGAP, JSD_CGAP, JSD_IDLE };
/* the carrier's phase from one mark to the next: a transmitter's runs on, a keyed oscillator's or a program's may start anew
 * with every mark. That is settled when the first mark of a sender ends */
enum { JSD_RUNS_ON, JSD_STARTS_ANEW, JSD_NOT_SETTLED };
/* the gaps after letters and words: as is usual, or wider, the letters set apart for a learner (settled when the first letter of
 * a sender ends). And the dashes: as is usual, or much shorter (settled when the first of them ends). And the room it is heard
 * in, if there is one between a loudspeaker and the microphone: with an echo after every mark (a sender may be found to have
 * that at the end of any mark) */
enum { JSD_USUAL, JSD_SPECIAL };

typedef struct {
    int32_t parent, step;           /* step: end of the code; for a space, the start of the next mark */
    int32_t kid;                    /* while the history is gone through: one that has it as parent */
    int16_t chr;                    /* table index, JSD_SPACE or JSD_NEW: what follows the parent's code */
    int16_t kids;                   /* and how many do, a hypothesis that ends here counting as two */
} JsdNode;
enum { JSD_SPACE = -1, JSD_NEW = -2 };   /* a space, a new transmission */

/* what a character of the text is followed by, as far as is known: nothing yet, another character, a space, or the end of
 * the transmission */
enum { JSD_OPEN, JSD_LETTER, JSD_WORD, JSD_OVER };

typedef struct {
    int32_t step;                   /* the step its code ended */
    int16_t chr;                    /* index into the code table */
    uint8_t after;                  /* JSD_OPEN .. */
    float margin;                   /* nats by which this text is better than the best one without this character */
} JsdChar;

typedef struct Jsd Jsd;
typedef struct JsdShared JsdShared; /* working memory and the language model's states: one for all the decoders of an engine,
                                     * which take turns */

void jsd_init_tables(void);
JsdShared *jsd_shared_new(void);
void jsd_shared_free(JsdShared *s);     /* after its decoders */
Jsd *jsd_new(JsdShared *s);
void jsd_free(Jsd *d);
void jsd_reset(Jsd *d);
/* one step: baseband sample, its noise power (E|n|^2), and the typical key-down power near this step */
void jsd_step(Jsd *d, float re, float im, float noise, float level);
/* the input has ended: chooses the text of the recording as it stands, a code that its end cut short left out */
void jsd_finish(Jsd *d);
void jsd_set_rotation(Jsd *d, float w);               /* expected carrier offset, rad per step */
void jsd_set_hum(Jsd *d, float cost);                 /* what it costs, in nats, that a pause is louder than its noise power says */
/* the best hypothesis' text: its last characters, at most cap, oldest first; returns how many. Margins only if asked for */
int jsd_read(Jsd *d, JsdChar *out, int cap, int margins);
int32_t jsd_now(const Jsd *d);                        /* the steps so far */
double jsd_evidence(const Jsd *d);                    /* its log likelihood ratio against "no signal" */
float jsd_fit(const Jsd *d);                          /* its timing's and text's, against segments of any length */
/* how sure it is, from the timing and the text of the last 10 s, that it is Morse and no other keying: about 0 where one is as
 * likely as the other */
float jsd_sure(const Jsd *d);
float jsd_dot(const Jsd *d);                          /* the sender's dot length in steps, 0 if there is none yet */
float jsd_wpm(const Jsd *d);
float jsd_power(const Jsd *d);                        /* the sender's key-down power, 0 if there is none yet */
int jsd_sending(const Jsd *d);                        /* whether a transmission is going on */
#define JSD_MOST 1000000                              /* no limit but its own */
int jsd_active(const Jsd *d);                         /* hypotheses held, on which its time depends */
int jsd_wants(const Jsd *d);                          /* and how many it would hold, as far as is known */
#ifndef JSD_FEW
#define JSD_FEW  150
#endif
/* it is to hold at most so many. Of a clear signal few are likely enough to be kept, and then there is room for others, up to few with
 * these: JSD_FEW is as good as more */
void jsd_effort(Jsd *d, int most, int few);
#ifdef JSD_LAB
extern int jsd_force[1024], jsd_nforce;               /* decode this sequence of codes only (spaces are free) */
void jsd_dump(const Jsd *d, void *file);
#endif

#endif
