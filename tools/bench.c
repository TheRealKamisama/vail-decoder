/* SPDX-License-Identifier: GPL-3.0-or-later */
/* bench — CPU time of the vail engine per hour of audio, and its memory. tools/bench.sh runs the standard cases.
 *
 *   bench [-n RUNS] FILE.wav [FILE.wav ...]   one engine (FE and API_FeedBins) on the files mixed together (8 kHz)
 *   bench [-n RUNS] -f FILE.wav               the FE alone
 *   bench [-n RUNS] -i SECONDS                one idle engine: SECONDS of noise spectra, no FE,
 *                                             as an I/Q skimmer feeds the slices where nothing is keyed
 *   bench -M [FILE.wav ...]                   bytes of an idle engine and of each new channel; with files, also those
 *                                             of an engine while it decodes them: on average, at most, at the end (glibc)
 *   -P with any of them                       the older decoder: powers only, API_Feed
 *
 * Prints the least user CPU time of RUNS runs (default 3), as seconds per hour of audio and as a multiple of real
 * time, and the most channels the engine had at once. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/vail.h"
#include "wav.h"
#if defined(__unix__) || defined(__APPLE__)
#include <sys/resource.h>
#endif
#if defined(__GLIBC__) && (__GLIBC__ > 2 || (__GLIBC__ == 2 && __GLIBC_MINOR__ >= 33))
#include <malloc.h>
#define HAVE_MALLINFO2 1
#endif

#define FRAME_S ((double)VAIL_HOP_SAMPLES / VAIL_SAMPLE_RATE)

static double user_seconds(void)
{
#if defined(__unix__) || defined(__APPLE__)
    struct rusage ru;
    getrusage(RUSAGE_SELF, &ru);
    return ru.ru_utime.tv_sec + 1e-6 * ru.ru_utime.tv_usec;
#else
    return (double)clock() / CLOCKS_PER_SEC;
#endif
}

static unsigned long long rng = 0x2545F4914F6CDD1DULL;
static double urand(void)
{
    rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17;
    return ((rng >> 11) + 0.5) * (1.0 / 9007199254740992.0);
}

static int powers;                              /* -P */

static void feed(vail_api *h, vail_fe *fe, const int16_t *block)
{
    float spec[VAIL_N_BINS];
    memcpy(spec, vail_fe_process(fe, block), sizeof spec);
    if (powers) API_Feed(h, spec);
    else API_FeedBins(h, vail_fe_bins(fe), vail_fe_outside(fe));
}

/* a frame of noise with mean power 1 in every bin, bins independent */
static void noise_frame(float *re_im, float *spec)
{
    int i;
    for (i = 0; i < VAIL_N_BINS; i++) {
        spec[i] = (float)-log(urand());
        if (!powers) {
            double a = 6.283185307179586 * urand(), r = sqrt(spec[i]);
            re_im[2 * i] = (float)(r * cos(a));
            re_im[2 * i + 1] = (float)(r * sin(a));
        }
    }
}

/* the files mixed sample by sample, clipped; NULL if one cannot be read or is not 8 kHz */
static int16_t *read_mix(char **paths, int n, long *len)
{
    int16_t *mix = NULL;
    long m = 0, i;
    int k;
    for (k = 0; k < n; k++) {
        long fn;
        int rate;
        int16_t *s = wav_read(paths[k], &fn, &rate);
        if (!s || rate != VAIL_SAMPLE_RATE) {
            fprintf(stderr, "bench: %s: %s\n", paths[k], s ? "not 8000 Hz" : "cannot read");
            free(s); free(mix);
            return NULL;
        }
        if (fn > m) {
            mix = realloc(mix, (size_t)fn * sizeof *mix);
            memset(mix + m, 0, (size_t)(fn - m) * sizeof *mix);
            m = fn;
        }
        for (i = 0; i < fn; i++) {
            long v = (long)mix[i] + s[i];
            mix[i] = (int16_t)(v > 32767 ? 32767 : (v < -32768 ? -32768 : v));
        }
        free(s);
    }
    *len = m;
    return mix;
}

/* one engine over the audio (or only the FE); returns the most channels at once */
static int run_audio(const int16_t *s, long n, int feOnly)
{
    vail_fe *fe = vail_fe_new();
    vail_api *h = feOnly ? NULL : API_New();
    volatile float sink = 0.0f;
    long pos;
    int most = 0;
    for (pos = 0; pos + VAIL_HOP_SAMPLES <= n; pos += VAIL_HOP_SAMPLES) {
        if (h) {
            int c;
            feed(h, fe, s + pos);
            c = vail_channel_count_all(h);
            if (c > most) most = c;
        } else {
            sink += vail_fe_process(fe, s + pos)[VAIL_N_BINS / 2];
        }
    }
    (void)sink;
    API_Free(h);
    vail_fe_free(fe);
    return most;
}

#define NOISE 4096                              /* frames of noise, made beforehand and used again and again: 44 s */

/* one engine fed frames of noise */
static int run_idle(float (*bins)[2 * VAIL_N_BINS], float (*spec)[VAIL_N_BINS], long frames)
{
    vail_api *h = API_New();
    long f;
    int most = 0;
    for (f = 0; f < frames; f++) {
        int c;
        if (powers) API_Feed(h, spec[f % NOISE]);
        else API_FeedBins(h, bins[f % NOISE], 0.0f);
        c = vail_channel_count_all(h);
        if (c > most) most = c;
    }
    API_Free(h);
    return most;
}

#ifdef HAVE_MALLINFO2
static long heap_bytes(void) { const struct mallinfo2 m = mallinfo2(); return (long)(m.uordblks + m.hblkhd); }

static void memory(char **paths, int npaths)
{
    vail_api *h;
    long base, idle, before;
    int k, created = 0;
    float spec[VAIL_N_BINS], bins[2 * VAIL_N_BINS];
    h = API_New();                                   /* the first instance and channel build the shared tables */
    noise_frame(bins, spec);
    if (!powers) API_FeedBins(h, bins, 0.0f);
    API_PitchLock(h, 700);
    API_Free(h);
    base = heap_bytes();
    h = API_New();
    for (k = 0; k < VAIL_N_BINS; k++) spec[k] = 1.0f;
    if (powers) API_Feed(h, spec);                   /* the first frame makes what an engine needs */
    else API_FeedBins(h, bins, 0.0f);
    before = heap_bytes();
    idle = before - base;
    for (k = 0; k < 8; k++) {                        /* a pin makes a channel, the next call unpins it */
        API_PitchLock(h, 300 + 100 * k);
        created++;
        API_PitchLock(h, 300 + 100 * k);
    }
    printf("idle engine        %8ld bytes\n", idle);
    printf("new channel        %8ld bytes\n", (heap_bytes() - before) / created);
    API_Free(h);
    if (npaths > 0) {
        long n, pos, live = 0, most = 0, looks = 0;
        int16_t *s = read_mix(paths, npaths, &n);
        vail_fe *fe = vail_fe_new();
        double sum = 0.0;
        int nc;
        if (!s) return;
        base = heap_bytes();
        h = API_New();
        for (pos = 0; pos + VAIL_HOP_SAMPLES <= n; pos += VAIL_HOP_SAMPLES) {
            feed(h, fe, s + pos);
            if (pos / VAIL_HOP_SAMPLES % 16) continue;
            live = heap_bytes() - base;
            sum += (double)live;
            looks++;
            if (live > most) most = live;
        }
        nc = vail_channel_count_all(h);
        printf("on average         %8.0f bytes\n", looks ? sum / (double)looks : 0.0);
        printf("at most            %8ld bytes\n", most);
        printf("end of file        %8ld bytes, %d channels: %ld bytes per channel\n", heap_bytes() - base, nc,
               nc ? (heap_bytes() - base - idle) / nc : 0L);
        API_Free(h);
        vail_fe_free(fe);
        free(s);
    }
}
#endif

int main(int argc, char **argv)
{
    int runs = 3, feOnly = 0, mem = 0, i, r, most = 0;
    double idleSeconds = 0.0, best = 1e30, audio;
    char **paths = NULL;
    int npaths = 0;
    int16_t *s = NULL;
    long n = 0;

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-n") && i + 1 < argc) runs = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-f")) feOnly = 1;
        else if (!strcmp(argv[i], "-i") && i + 1 < argc) idleSeconds = atof(argv[++i]);
        else if (!strcmp(argv[i], "-M")) mem = 1;
        else if (!strcmp(argv[i], "-P")) powers = 1;
        else { paths = argv + i; npaths = argc - i; break; }
    }
    if (mem) {
#ifdef HAVE_MALLINFO2
        memory(paths, npaths);
        return 0;
#else
        fprintf(stderr, "bench: -M needs glibc 2.33 or later\n");
        return 2;
#endif
    }
    if (idleSeconds <= 0.0 && npaths == 0) {
        fprintf(stderr, "usage: bench [-P] [-n RUNS] [-f] FILE.wav [FILE.wav ...] | bench [-P] [-n RUNS] -i SECONDS | bench [-P] -M [FILE.wav]\n");
        return 2;
    }
    if (idleSeconds > 0.0) {
        long frames = (long)(idleSeconds / FRAME_S), f;
        float (*bins)[2 * VAIL_N_BINS] = calloc(NOISE, sizeof *bins), (*spec)[VAIL_N_BINS] = calloc(NOISE, sizeof *spec);
        if (!bins || !spec) return 1;
        for (f = 0; f < NOISE; f++) noise_frame(bins[f], spec[f]);
        audio = frames * FRAME_S;
        for (r = 0; r < runs; r++) {
            double t0 = user_seconds();
            most = run_idle(bins, spec, frames);
            if (user_seconds() - t0 < best) best = user_seconds() - t0;
        }
        free(bins);
        free(spec);
    } else {
        s = read_mix(paths, npaths, &n);
        if (!s) return 1;
        audio = (double)(n / VAIL_HOP_SAMPLES) * FRAME_S;
        for (r = 0; r < runs; r++) {
            double t0 = user_seconds();
            most = run_audio(s, n, feOnly);
            if (user_seconds() - t0 < best) best = user_seconds() - t0;
        }
        free(s);
    }
    if (best < 1e-9) best = 1e-9;
    printf("%8.1f s audio  %8.3f s CPU  %8.2f s per audio hour  %8.0fx real time  %3d channels at most\n", audio, best,
           best * 3600.0 / audio, audio / best, most);
    return 0;
}
