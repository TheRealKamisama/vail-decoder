/* SPDX-License-Identifier: GPL-3.0-or-later */
/* JBM — the band manager of the joint decoder: finds the signals in the complex bins of the band, runs a decoder (jch.h) on
 * each and keeps its text (docs/joint-decoder.md). It takes BCM's place when the engine is fed with API_FeedBins, and keeps
 * its channels in BCM's table. */
#ifndef VAIL_JBM_H
#define VAIL_JBM_H

#include "vail_internal.h"
#include "jch.h"

typedef struct Jbm Jbm;

int jbm_init_tables(void);          /* 0: there is no memory for it */
Jbm *jbm_new(Bcm *b);               /* takes over the channels b has: those it was asked to follow before any input */
void jbm_free(Jbm *m);              /* after its channels */
void jbm_set_grid(Jbm *m, double firstHz, double binHz);
void jbm_on_frame(Jbm *m, const float *bins, float outside);
void jbm_finish(Jbm *m, int tail);  /* the input ended before the last tail frames, which were silence */
void jbm_effort(Jbm *m, int hypotheses);    /* 0: VAIL_EFFORT */
void jbm_share_effort(Jbm **ms, int n, int hypotheses);     /* likewise */
int jbm_held(const Jbm *m);         /* the hypotheses its channels held in the last frame, on which its time depends */
Channel *jbm_new_channel(Jbm *m, int bin);
void jbm_channel_free(Channel *c);

int jbm_near_left_out(const Jbm *m, int bin, int most);     /* where the signal is that has been left out (bcm_leave_out) nearest to a
                                     * bin, at most so many away; -1: there is none */
double jbm_bin(const Channel *c);   /* where its carrier is */
int jbm_is_decoding(const Channel *c);
int jbm_sending(const Channel *c);
int jbm_snr(const Channel *c);      /* key-down power over the noise in 2500 Hz, dB */
float jbm_wpm(const Channel *c);
float jbm_sure(const Channel *c);   /* that it is Morse: a log-odds in nats */
int32_t jbm_frame(const Channel *c, int32_t ordinal);   /* the frame in which the character with that elementOrdinal ended */

#endif
