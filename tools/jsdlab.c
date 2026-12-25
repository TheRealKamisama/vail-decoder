/* SPDX-License-Identifier: GPL-3.0-or-later */
/* jsdlab — the joint decoder (src/jsd.c, src/jch.c) on a file without vail's channel handling, to measure and debug it.
 *
 *   jsdlab [-f HZ] [-v] [-r TEXT] [-t N] file.wav
 *
 * Decodes the few strongest keyed tones of the whole file (or HZ) and prints the text with the most evidence. -v: every
 * candidate; -r: allow only TEXT, to compare its score; -t: a line every N frames. Build with -DJSD_LAB. -N prints the noise estimate over the samples' true power, for a file of noise. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/vail.h"
#include "../src/vail_internal.h"
#include "../src/jch.h"
#include "wav.h"

#define NCAND 3
#define TAIL  6           /* frames of silence after the file, for FE's window to reach its end */

void jsd_dump(const Jsd *d, void *file);
extern int jsd_force[], jsd_nforce;

static void force_text(const char *t)
{
    for (; *t; t++) {
        int i, best = -1;
        for (i = 0; i < chr_table_size(); i++) {
            const char *o = chr_table_out(i);
            if (o[0] == *t && !o[1]) { best = i; break; }
        }
        if (best >= 0) jsd_force[jsd_nforce++] = best;
        else if (*t != ' ') fprintf(stderr, "no code for %c\n", *t);
    }
}

static void text_of(Jsd *d, char *out)
{
    static JsdChar c[1024];
    int i, n = jsd_read(d, c, 1024, 0);
    for (*out = 0, i = 0; i < n; i++) {
        strcat(out, chr_table_out(c[i].chr));
        if (c[i].after >= JSD_WORD && i < n - 1) strcat(out, " ");
    }
}

static int cmpf(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return x < y ? -1 : x > y; }

int main(int argc, char **argv)
{
    const char *path = NULL;
    double force = 0, cand[NCAND], bestEv = -1e30;
    int verbose = 0, trace = 0, noiseTest = 0, i, rate, nc = 0, k;
    long n, m, t;
    int16_t *s, blk[FE_HOP_SAMPLES];
    float *pw, *bins, *crash;
    JchBand *band = calloc(1, sizeof *band);
    vail_fe *fe = vail_fe_new();
    char *bestText = calloc(1, 8192), *text = malloc(8192);
    JsdShared *shared = jsd_shared_new();

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-f") && i + 1 < argc) force = atof(argv[++i]);
        else if (!strcmp(argv[i], "-v")) verbose = 1;
        else if (!strcmp(argv[i], "-N")) noiseTest = 1;
        else if (!strcmp(argv[i], "-r") && i + 1 < argc) force_text(argv[++i]);
        else if (!strcmp(argv[i], "-t") && i + 1 < argc) trace = atoi(argv[++i]);
        else path = argv[i];
    }
    s = path ? wav_read(path, &n, &rate) : NULL;
    if (!s) { fprintf(stderr, "usage: %s [-f HZ] [-v] file.wav\n", argv[0]); return 1; }
    if (rate != VAIL_SAMPLE_RATE) {
        long mm = (long)((double)n * VAIL_SAMPLE_RATE / rate);
        int16_t *x = malloc((size_t)(mm + 1) * sizeof(int16_t));
        for (t = 0; t < mm; t++) {
            double p = (double)t * rate / VAIL_SAMPLE_RATE;
            long q = (long)p;
            x[t] = (int16_t)lrint(s[q] + ((q + 1 < n ? s[q + 1] : s[q]) - s[q]) * (p - q));
        }
        s = x; n = mm;
    }
    m = n / FE_HOP_SAMPLES + TAIL;                             /* the window's centre is 6 frames back */
    pw = malloc((size_t)m * N_BINS * sizeof(float));
    bins = malloc((size_t)m * 2 * N_BINS * sizeof(float));
    crash = malloc((size_t)m * sizeof(float));
    for (t = 0; t < m; t++) {
        for (i = 0; i < FE_HOP_SAMPLES; i++) blk[i] = t * FE_HOP_SAMPLES + i < n ? s[t * FE_HOP_SAMPLES + i] : 0;
        memcpy(pw + t * N_BINS, vail_fe_process(fe, blk), N_BINS * sizeof(float));
        memcpy(bins + t * 2 * N_BINS, vail_fe_bins(fe), 2 * N_BINS * sizeof(float));
        crash[t] = jch_band(band, pw + t * N_BINS);
        if (noiseTest && crash[t] > 1.0f) printf("crash %ld %.1f\n", t, crash[t]);
    }
    if (force > 0) cand[nc++] = (force - 203.125) / 7.8125;
    else {                                                     /* bins whose power swings most */
        double c[N_BINS];
        float *col = malloc((size_t)m * sizeof(float)), q[N_BINS], nf;
        for (i = 0; i < N_BINS; i++) {
            for (t = 6; t < m; t++) col[t - 6] = pw[t * N_BINS + i];
            qsort(col, (size_t)(m - 6), sizeof(float), cmpf);
            c[i] = col[(long)((m - 6) * 0.85)] - col[(m - 6) / 4];
            q[i] = (float)c[i];
        }
        qsort(q, N_BINS, sizeof(float), cmpf);
        nf = q[N_BINS / 2];
        while (nc < NCAND) {
            int b = -1;
            for (i = 8; i < N_BINS - 1; i++) if (c[i] > 0 && (b < 0 || c[i] > c[b])) b = i;
            if (b < 0 || (nc && c[b] < 1.5 * nf)) break;
            cand[nc++] = b;
            for (i = b - 5; i <= b + 5; i++) if (i >= 0 && i < N_BINS) c[i] = -1;
        }
    }
    for (k = 0; k < nc; k++) {
        Jch *c = malloc(sizeof *c);
        double ev, sumN = 0, sumP = 0, most = 0;
        long act = 0;
        jch_init(c, shared, cand[k], FE_BIN_FIRST, (double)FE_HOP_SAMPLES / FE_FFT_SIZE, 0.0f);
        for (t = 0; t < m; t++) {
            jch_frame(c, bins + t * 2 * N_BINS, pw + t * N_BINS, crash[t], VAIL_TUNE_POWER_FLOOR);
            act += jsd_active(c->jsd);
            most += c->z2;
            if (jsd_evidence(c->jsd) > most + 1.0) { fprintf(stderr, "frame %ld: more evidence than energy, %.1f > %.1f\n", t, jsd_evidence(c->jsd), most); return 3; }
            if (noiseTest && t > 60 && t < m) {
                const JchCpx *y = &c->y[(c->t - 1) & (JCH_RING - 1)];
                sumN += 0.5 * (c->nl[(c->t - 1) & (JCH_RING - 1)] + c->nr[(c->t - 1) & (JCH_RING - 1)]);
                sumP += y->re * y->re + y->im * y->im;
            }
            if (trace && t % trace == 0) { fprintf(stderr, "frame %ld bin %.2f line %.3f/%.3f ev=%.1f ", t, c->bin, c->line, c->lineNow, jsd_evidence(c->jsd)); jsd_dump(c->jsd, stderr); }
        }
        jch_finish(c, TAIL);
        if (noiseTest) printf("bin %.0f: noise estimate / true power = %.3f\n", cand[k], sumN / sumP);
        ev = c->energy;
        text_of(c->jsd, text);
        if (verbose) fprintf(stderr, "%8.2f Hz  evidence %9.1f  energy %9.3g  %4.1f wpm  %5ld hyp/step  %s\n", 203.125 + 7.8125 * jch_bin(c), jsd_evidence(c->jsd), ev,
                             jsd_wpm(c->jsd), act / m, text);
        if (ev > bestEv) { bestEv = ev; strcpy(bestText, text); }
        jch_free(c);
        free(c);
    }
    if (!noiseTest) puts(bestText);
    return 0;
}
