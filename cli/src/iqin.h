/* SPDX-License-Identifier: GPL-3.0-or-later */
/* iqin — complex baseband (I/Q) from a recording, stdin or a sound device, at its own rate: interleaved I and Q floats at
 * full scale 1.0. */
#ifndef IQIN_H
#define IQIN_H

#include "audio.h"

typedef struct iqin iqin;

/* Whether a file looks like an I/Q recording: a 2-channel WAV or RF64 that an SDR program wrote (it has an `auxi` chunk,
 * or is RF64, or its name gives a frequency such as "14.040MHz" or "_14040000Hz"). 0 if it is not, or cannot be read. */
int iqin_file_is_iq(const char *path);

/* The centre frequency an I/Q file carries: SDR Console's or HDSDR/SDR#'s `auxi` chunk, else its name. 0 if neither. */
double iqin_file_center(const char *path);

/* Each returns NULL with a message on stderr on failure.
 * path:   a 2-channel WAV or RF64 file (I left, Q right), any rate.
 * stdin:  raw interleaved I/Q; raw->rate is required, raw->format AUDIO_U8 (rtl_sdr), AUDIO_S8, AUDIO_S16 or AUDIO_F32.
 * device: a 2-channel capture device (a sound-card SDR) at raw->rate. */
iqin *iqin_open_file(const char *path);
iqin *iqin_open_stdin(const audio_raw *raw);
iqin *iqin_open_device(const char *device, int rate);

double iqin_rate(const iqin *q);

/* Reads exactly n complex samples into iq (2n floats), at most IQIN_MAX_READ; AUDIO_OK, AUDIO_WAIT or AUDIO_END, as
 * audio_read. swap: I and Q are the other way round, so the spectrum is mirrored. */
#define IQIN_MAX_READ 65536
int iqin_read(iqin *q, float *iq, int n);
void iqin_swap(iqin *q, int swap);

const char *iqin_name(const iqin *q);
int  iqin_is_device(const iqin *q);
int  iqin_is_stream(const iqin *q);
int  iqin_failed(const iqin *q);
long iqin_lost_samples(const iqin *q);
double iqin_waiting(iqin *q);
void iqin_close(iqin *q);

#endif
