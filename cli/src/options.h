/* SPDX-License-Identifier: GPL-3.0-or-later */
/* options — what the command line asked for. */
#ifndef OPTIONS_H
#define OPTIONS_H

#include "audio.h"

typedef struct {
    const char *path;                        /* a file, "-" for stdin, or NULL for a sound device */
    const char *device;
    const char *recordPath;
    double lo, hi;                           /* --band: Hz of audio, or kHz of I/Q; lo >= hi if not given */
    int bandGiven;
    int iq;                                  /* the input is complex baseband: I and Q */
    double center;                           /* --center, Hz; 0 if not given */
    int swapIq;
    int threads;                             /* 0: as many as there are processors */
    int channel;                             /* counting from 1; 0 mixes all of them */
    double seconds;                          /* stop after this much audio; 0: at the end of it */
    audio_raw raw;
    int rateGiven;
    int view, plain, json, all;
    int list, help, version;
} options;

/* Returns 1 if the options can be used. If not, it has said why on stderr, and the exit status is 2. */
int options_parse(int argc, char **argv, options *o);

/* Once it is known what the input is: checks what only makes sense for it, and fills in its defaults. 0 if the options
 * cannot be used, with the reason said; the exit status is then 2. */
int options_set_iq(options *o);
int options_set_audio(options *o);

void options_print_help(void);

#endif
