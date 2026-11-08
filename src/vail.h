/* SPDX-License-Identifier: GPL-3.0-or-later */
/* vail — real-time CW (Morse) decoding core. Public host interface (cleanroom/09-host-interface.md). */
#ifndef VAIL_H
#define VAIL_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define VAIL_VERSION       "0.2.0"   /* the engine's version; hosts built separately can ask with vail_version() */

#define VAIL_N_BINS        128   /* Spectrum length */
#define VAIL_HOP_SAMPLES   85    /* new samples per frame @ 8000 Hz */
#define VAIL_SAMPLE_RATE   8000

#define API_NOT_AVAILABLE  (-1)

enum {
    API_STATE_NONE = 0,
    API_STATE_PAUSE = 1,
    API_STATE_DECODING = 2,
    API_STATE_LOCKED_PAUSE = 3,
    API_STATE_LOCKED_DECODING = 4
};

const char *vail_version(void);

/* Threads: the engine starts none, and one instance (a vail_api or a vail_fe) must only be used by one thread at a time.
 * Separate instances may run on separate threads at once: they share only lookup tables, built by the first API_New (the
 * FE's also by the first vail_fe_new) and never written after. So let the first API_New return before any other thread
 * uses the engine, for example by creating the instances, or just one, before starting the threads. Channel ids are
 * counted per instance. The debug traces of vail_internal.h (vail_trace, vail_elems) are shared by all instances. */

/* Spectrum front end (FE, 02). */
typedef struct vail_fe vail_fe;
vail_fe *vail_fe_new(void);
void vail_fe_free(vail_fe *fe);
/* Consumes exactly VAIL_HOP_SAMPLES samples, returns a pointer to the reused 128-bin Spectrum. */
const float *vail_fe_process(vail_fe *fe, const int16_t *samples);

/* I/Q front end (an extension): the power spectrum of complex baseband, I + jQ at full scale 1.0, at any sample rate of
 * 8000 Hz or more, in FE's bins and frames. It has the same window over the same 128 ms and the same scale, so any
 * VAIL_N_BINS consecutive bins of it can be given to API_Feed: a host covers a wide span with one engine per slice. An
 * engine looks for new signals in bins 10..117 of its slice, so slices that start every 92 bins overlap by 16 and miss
 * nothing; a signal in an overlap is heard by two engines. The bins are rate / vail_iq_bins apart: 7.8125 Hz when the rate
 * divided by 7.8125 is a product of 2, 3 and 5 (8000, 48000, 96000, 192000, 250000, 2048000 and 2400000 Hz all are), else
 * the nearest such size is used and they are a little further apart or closer. A frame is 10.625 ms of input, as in FE,
 * rounded to whole samples with the remainder carried over, so vail_iq_hop can differ by one from frame to frame. */
typedef struct vail_iq vail_iq;
vail_iq *vail_iq_new(double sampleRate);   /* NULL below 8000 Hz, or without memory */
void vail_iq_free(vail_iq *q);
int vail_iq_bins(const vail_iq *q);        /* bins across the span: the FFT size */
double vail_iq_bin_hz(const vail_iq *q);   /* Hz between bins */
int vail_iq_hop(const vail_iq *q);         /* complex samples the next vail_iq_process takes */
/* Consumes vail_iq_hop(q) complex samples, interleaved I, Q; non-finite ones count as 0. Returns the reused spectrum:
 * vail_iq_bins(q) powers in order of frequency, bin k at (k - vail_iq_bins(q) / 2) * vail_iq_bin_hz(q) from the centre. */
const float *vail_iq_process(vail_iq *q, const float *iq);

/* Host-visible character object (09 §2.10). confidence (an extension) says how sure the decoder was of this character:
 * how much more likely, as a log-odds in nats, the text it chose is than the best text that has another character here
 * or none, given what was heard up to three and a half dots (at least 0.2 s) after the character ended: before it is
 * committed, while the alternatives are still open. Around 0 it nearly chose otherwise, or chose otherwise then; it is capped at
 * VAIL_CONF_MAX, which spaces and characters with no doubt at all get. A host can fade a character by it.
 * lowSnr is 1 where confidence is below a default threshold, for hosts that want one bit. Both are fixed once the
 * character is first given out; a revised character comes back with its own. */
typedef struct {
    uint8_t ch;
    int32_t wordType;
    uint8_t lowSnr;
    float confidence;
} vail_char;

#define VAIL_CONF_MAX      50.0f

/* What a word is, as WRD reads it, in vail_char.wordType: any word, a dictionary word, a signal report such as 5NN, a
 * prosign word such as DE or TEST, QRL, or a callsign. Spaces between words are VAIL_WORD_GENERIC. */
enum {
    VAIL_WORD_GENERIC = 0,
    VAIL_WORD_DICT = 1,
    VAIL_WORD_REPORT = 2,
    VAIL_WORD_PROSIGN = 3,
    VAIL_WORD_QRL = 4,
    VAIL_WORD_CALL = 5
};

typedef struct vail_api vail_api;   /* opaque handle H */

vail_api *API_New(void);
void API_Free(vail_api *h);
int  API_Feed(vail_api *h, float *spectrum);   /* spectrum: VAIL_N_BINS values, non-finite values are zeroed in place */
int  API_State(const vail_api *h);
int  API_Pitch(const vail_api *h);
void API_PitchLock(vail_api *h, int hz);
int  API_Snr(const vail_api *h);
int  API_Wpm(const vail_api *h);
int  API_ChannelCount(const vail_api *h);
int  API_CharCount(const vail_api *h);
vail_char API_CharAt(const vail_api *h, int i);
int  API_DeleteCount(const vail_api *h);
int  API_ModeGet(const vail_api *h);
void API_ModeSet(vail_api *h, int v);

/* Extensions for tools (not part of the 09 surface): full message text of the current channel
 * (characters plus materialised spaces), and of every channel. Return the string length. */
int vail_current_text(const vail_api *h, char *buf, int cap);
int vail_channel_count_all(const vail_api *h);
/* id: the channel's number, 1, 2, ... in the order this instance created its channels; another instance has its own. */
int vail_channel_text(const vail_api *h, int idx, char *buf, int cap, int *pitchHz, int *id);
/* That channel's text as vail_channel_text gives it, as one vail_char for each of its bytes, spaces included, so that a
 * host can show what each word is, such as a callsign (VAIL_WORD_CALL), and how sure the decoder was of each character.
 * A word's class can change as more text comes in,
 * as its letters can. Given room for cap records it stops where vail_channel_text stops given cap bytes, so the two
 * match one for one. Returns how many it wrote, or -1 if there is no such channel. */
int vail_channel_chars(const vail_api *h, int idx, vail_char *out, int cap);
/* How many characters that channel's text has dropped from its front so far, as a full message does. A host that
 * follows the text moves its position back by the increase; repeating text makes this impossible to tell from the
 * text itself. */
long vail_channel_dropped(const vail_api *h, int idx);
/* That channel's numbers, as API_Snr, API_Wpm and API_State give them for the current channel. Returns 0 if there is
 * no such channel. Any pointer may be NULL. */
int vail_channel_stats(const vail_api *h, int idx, int *snrDb, int *wpm, int *state);
/* How far that channel's keying is Morse, as a log-odds in nats: how much better Morse timing (dashes and letter gaps of
 * three dots, word gaps of seven) explains its recent marks and gaps than the best keying that is not Morse, which is the
 * same rhythm with no such structure, or random bits. It starts at 0 with the channel, moves only while the channel has a
 * carrier, and forgets over about 10 s of that, so it follows a change of sender. Morse passes 1 within a second or two
 * of keying and 10 within a few seconds; speech, music, RTTY and other data seldom reach 1. Decoding does not depend on
 * it. It is 0 in a build without SPD_TUNE_MORSE. Returns 0 if there is no such channel; evidence may be NULL. */
int vail_channel_confidence(const vail_api *h, int idx, float *evidence);

#ifdef __cplusplus
}
#endif
#endif
