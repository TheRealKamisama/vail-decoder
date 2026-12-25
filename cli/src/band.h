/* SPDX-License-Identifier: GPL-3.0-or-later */
/* band — every CW signal in the audio passband, or in the span of an I/Q receiver, as settled lines of text.
 *
 * One FFT covers the band: 0-4 kHz of 8 kHz audio, or the whole span of complex baseband. Overlapping slices of its
 * spectrum each feed their own vail engine, which is how one engine's 1 kHz view becomes the whole band. This module
 * does no I/O. */
#ifndef BAND_H
#define BAND_H

#include <stddef.h>
#include <stdint.h>
#include "vail.h"

#define BAND_MIN_HZ 200
#define BAND_MAX_HZ 3900
#define BAND_LIVE_TEXT 320                   /* the bytes of a signal's newest text that are kept for showing */
#define BAND_FREQ_TEXT 16                    /* room for a frequency as band_freq_text writes it */

typedef struct band band;

typedef struct {
    int iq;                                  /* 0: 8 kHz audio, band_feed; 1: complex baseband, band_feed_iq */
    double rate;                             /* I/Q: samples per second */
    double centerHz;                         /* I/Q: the frequency of the middle of the span, or 0 if it is not known */
    double loHz, hiHz;                       /* signals outside are not shown: audio pitch, or I/Q frequency (an offset
                                                from the middle when the centre is not known); lo >= hi: the whole span */
    int showAll;                             /* show text whose keying does not fit Morse too */
    int threads;                             /* engines decoding at once; 1 or less: all in the caller */
} band_setup;

/* A finished piece of text. `frame` is when it started; one frame is 10.625 ms. */
typedef struct {
    long frame;
    int channel;                             /* lines with the same number came from one channel of an engine */
    double hz;                               /* audio: the pitch; I/Q: the frequency */
    int snr, wpm;
    float score;                             /* how far the line's keying is Morse, a log-odds: the larger of the score as
                                                it printed and its mean while its text came in */
    const char *text;
    const unsigned char *types;              /* what each byte of text is part of: VAIL_WORD_CALL for a callsign, ... */
} band_line;

typedef void band_line_fn(void *ctx, const band_line *line);

/* A signal being heard. */
typedef struct {
    double hz;
    int snr, wpm;
    float score;
    int decoding;                            /* else it has paused */
    char text[BAND_LIVE_TEXT];               /* its newest text, which may still change */
    unsigned char types[BAND_LIVE_TEXT];     /* as band_line.types, but the newest word is VAIL_WORD_GENERIC: the
                                                engine's class for it is a guess until another word follows */
} band_signal;

band *band_new(const band_setup *setup, band_line_fn *onLine, void *ctx);
void  band_free(band *b);

int   band_hop(const band *b);               /* samples the next band_feed or band_feed_iq takes */

/* Decodes one frame of 8 kHz audio, VAIL_HOP_SAMPLES samples; calls onLine for anything that became final. */
void  band_feed(band *b, const int16_t *samples);

/* Decodes one frame of complex baseband: band_hop(b) samples, interleaved I and Q, full scale 1.0. The engines decode a
 * few frames at a time, so text can come up to 85 ms later than with audio. */
void  band_feed_iq(band *b, const float *iq);

/* How much of the work they may do as a rule the engines do from now on, 1 to 0: less loses the weakest signals first. */
void  band_effort(band *b, double share);

/* Feeds enough silence to finish what is in flight, then calls onLine for everything left. */
void  band_finish(band *b);

/* Writes up to max signals to out, lowest frequency first, and returns how many. With unprintedOnly, only those with text
 * that has not been printed yet, and only that text. */
int   band_signals(const band *b, band_signal *out, int max, int unprintedOnly);

long  band_hidden_lines(const band *b);      /* lines left out because their keying did not fit Morse */
long  band_frame(const band *b);
int   band_engines(const band *b);

/* A frequency as this band shows it: a pitch in Hz ("  650"), or kHz with two decimals ("21011.07"). */
const char *band_freq_text(const band *b, double hz, char out[BAND_FREQ_TEXT]);
int   band_freq_width(const band *b);        /* the characters band_freq_text writes */
const char *band_freq_unit(const band *b);   /* "Hz" or "kHz" */
void  band_range(const band *b, double *loHz, double *hiHz);   /* where signals are shown, as band_line.hz */
int   band_is_iq(const band *b);

#endif
