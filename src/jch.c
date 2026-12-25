/* SPDX-License-Identifier: GPL-3.0-or-later */
/* JCH — a channel's front end for the joint decoder (see jch.h).
 *
 * The bins of a frame are the same 128 ms of input seen through FE's window at frequencies 7.8 Hz apart, so a weighted sum
 * of those around the carrier is the input seen through another window: here a root raised cosine pulse as long as a frame,
 * which gives samples whose noise is white from frame to frame and shuts out signals more than about 80 Hz away. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "vail_internal.h"
#include "jch.h"

#ifndef JCH_ROLL
#define JCH_ROLL       0.6         /* the pulse's roll-off */
#endif
#ifndef JCH_LINE_HZ
#define JCH_LINE_HZ    6.0f        /* the carrier's expected move between two estimates */
#endif
#ifndef JCH_LINE_IIR
#define JCH_LINE_IIR   0.05f
#endif
#ifndef JCH_LINE_ELSE
#define JCH_LINE_ELSE  0.2f        /* a line that is stronger by more than this is the carrier wherever it is, ... */
#endif
#ifndef JCH_LINE_ELSE0
#define JCH_LINE_ELSE0 0.5f        /* ... at first by more than this: the channel may have begun at a sideband of the keying, ... */
#endif
#ifndef JCH_LINE_FAR
#define JCH_LINE_FAR   22.0f       /* ... up to this far away, Hz */
#endif
#ifndef JCH_OTHER_PAUSE
#define JCH_OTHER_PAUSE 12         /* after so many frames without a signal another station may begin, on another pitch: ... */
#endif
#define JCH_OTHER_LEAST 14         /* ... so many frames of it must have been heard, ... */
#ifndef JCH_OTHER_MIN
#define JCH_OTHER_MIN  30.0f       /* ... its line must be this many times the noise in their spectrum, ... */
#endif
#ifndef JCH_OTHER_PART
#define JCH_OTHER_PART 0.3f        /* ... and there must be less than this part of it on the old pitch */
#endif
#define JCH_OTHER_AWAY 2.0f        /* nearer than this, Hz, the usual estimate follows it */
#ifndef JCH_FOUND_PART
#define JCH_FOUND_PART 0.03f       /* a line weaker than this part of the signal a channel was made for is not that ... */
#endif
#define JCH_FOUND_BINS 1.5         /* ... if it is farther away than this */
#ifndef JCH_LINE_MIN
#define JCH_LINE_MIN   10.0f       /* a line this many times the noise in the spectrum is the carrier */
#endif
#ifndef JCH_CRASH
#define JCH_CRASH      1.0f        /* how much of a crash heard over the whole band counts in a channel's noise */
#endif
#ifndef JCH_CRASH_MIN
#define JCH_CRASH_MIN  1.6f        /* a band no higher than this above its usual level is not a crash */
#endif
#ifndef JCH_CRASH_SIDE
#define JCH_CRASH_SIDE 3.0f        /* nor is there more of one than this times what the noise bins show in that frame: in a band
                                      without any noise, a signal's own key clicks are far above the usual level */
#endif
#define JCH_CRASH_TOP  1e-4f       /* the usual level of a bin is at least this part of the highest power in the frame */
#ifndef JCH_FLOOR
#define JCH_FLOOR      1e-5f       /* the noise is at least this part of the level: ... */
#endif
#ifndef JCH_OWN_Q
#define JCH_OWN_Q      0.6f        /* the lower quartile of the samples' powers over the noise power */
#endif
#ifndef JCH_ASIDE
#define JCH_ASIDE      30.0f       /* what the bins beside the signal hold is not in its samples if, in the frames in which it is loud
                                      there, a quarter of them are this much weaker: of noise it would be 3.5 */
#endif
#define JCH_ASIDE_LEAST 8          /* at least so many frames tell that */
#ifndef JCH_HUM
#define JCH_HUM        16.0f       /* cost, in nats, of noise in a pause that is louder than the noise bins say ... */
#endif
#ifndef JCH_HUM_NARROW
#define JCH_HUM_NARROW 2.0f        /* ... and when the receiver's filter leaves them outside, so that they do not tell */
#endif
#define JCH_NARROW_IIR 0.02f       /* how fast that is noticed */
#define JCH_TURN_IIR   0.02f       /* how fast it is learned whether the phase is turned over between symbols (turn_over) */
#define JCH_TURN_PART  0.25f       /* samples of this part of the level tell their phase */
#define JCH_LOUD_IIR   0.005f      /* while it is sending */
#define JCH_LOUD_REST  0.0005f     /* and while it is not */
#define JCH_PROOF_IIR  0.0035f
#define JCH_LATE_IIR   0.02f
#define JCH_NOISE_HALF 36          /* frames to each side the noise is averaged over ... */
#define JCH_NOISE_LEAST 16         /* ... or further back, until this many tell it */
#define JCH_NOISE_IN   8           /* noise bins: this far from the carrier ... */
#define JCH_NOISE_OUT  17          /* ... to this far */
#define JCH_LINE_EVERY 4           /* frames between two estimates of the carrier's frequency */
#define JCH_LINE_EDGE  5.0         /* bins from the ends of the band up to which a carrier is followed */
#define JCH_LINE_BACK  110         /* frames they look back from the frame being decoded */
#ifndef JCH_SHARP
#define JCH_SHARP      0.85f       /* a line with this part of the power it would have if all samples were in phase is sharp enough. ... */
#endif
#ifndef JCH_SLOPE
#define JCH_SLOPE      8e-4f       /* ... If not, it may drift: steps, rad per frame and frame (1.1 Hz a second), to find that ... */
#endif
#ifndef JCH_SLOPE_MOST
#define JCH_SLOPE_MOST 1.6e-2f     /* ... up to this. The next one is taken ... */
#endif
#ifndef JCH_SLOPE_PART
#define JCH_SLOPE_PART 0.05f       /* ... if the line's amplitude is higher with it by this part ... */
#endif
#ifndef JCH_SLOPE_MIN
#define JCH_SLOPE_MIN  1.0f        /* ... and this many times the noise's in the spectrum, and one farther away ... */
#endif
#ifndef JCH_SLOPE_ELSE
#define JCH_SLOPE_ELSE 0.2f        /* ... if it is by this part ... */
#endif
#ifndef JCH_SLOPE_ELSE_MIN
#define JCH_SLOPE_ELSE_MIN 2.0f    /* ... and so many times the noise's ... */
#endif
#ifndef JCH_SLOPE_LOOKS
#define JCH_SLOPE_LOOKS 4          /* ... so many looks in a row: noise, or marks with a phase of their own each, soon tell otherwise. ... */
#endif
#ifndef JCH_SLOPE_TRIES
#define JCH_SLOPE_TRIES 4          /* ... So many are tried at a look */
#endif
#ifndef JCH_SLOPE_REST
#define JCH_SLOPE_REST 0.95f       /* ... what is left of it from one look to the next while nothing is heard */
#endif
#define JCH_FFT        256
#define JCH_SUB        64          /* steps per bin of the weights' table */
#define JCH_S          4
#ifndef JCH_MIRROR
#define JCH_MIRROR     1           /* 0: neighbours are only kept out by the filter */
#endif
#ifndef JCH_EDGE
#define JCH_EDGE       2.0f        /* the most that is in a sample of a neighbour's key going down or up, x what a sudden step has there */
#endif
#define JCH_EDGE_AT    3.0         /* that is measured this many bins beside the neighbour */
#ifndef JCH_UNEVEN
#define JCH_UNEVEN     0.01f       /* part of a neighbour's power in a sample that is not foreseen */
#endif
#ifndef JCH_UNLIKE
#define JCH_UNLIKE     4.0f        /* what is this much stronger in the mirror image than in the sample is not in the sample */
#endif
#define JCH_KEEP_OFF   2.5         /* nor any this near one ... */
#define JCH_THERE      4.0f        /* ... of which this much over the noise is heard */
#ifndef JCH_SKIRT
#define JCH_SKIRT      0.25f       /* a bin tells nothing of the noise in a frame in which neighbours add more than this to it */
#endif

static float weight[(JCH_J + 1) * JCH_SUB + 1];
static float same[(JCH_S + 1) * JCH_SUB + 1];       /* weights that give FE's bin at a frequency between the bins */
static float response[(JCH_J + 26) * JCH_SUB + 1];  /* FE's response to a tone that far from a bin, in steps of 1 / JCH_SUB */
static float through[(JCH_J + 12) * JCH_SUB + 1];   /* what a steady tone that far away leaves in a sample, over its own bin */
static double noiseCorr[2 * JCH_J + 1];             /* correlation of the noise in two bins that far apart */
static float noiseGain;            /* noise power of a sample over that of a bin */
static float edgeBin, edgeSample;  /* power of a sudden step of a tone a bin away in a bin and in a sample, over the tone's in its bin */
static float fftC[JCH_FFT / 2], fftS[JCH_FFT / 2];
static int ready;

static double window_at(int n)     /* FE's window n samples from its centre */
{
    double x = FE_TWO_PI * n / FE_FFT_SIZE, d = FE_TWO_PI * FE_WINDOW_CUTOFF * n;
    return (0.42 + 0.5 * cos(x) + 0.08 * cos(2 * x)) * (n == 0 ? 1.0 : sin(d) / d);
}

static double pulse(double t)      /* root raised cosine, t in frames */
{
    double b = JCH_ROLL, q = 4 * b * t;
    if (fabs(t) < 1e-9) return 1 - b + 4 * b / 3.14159265358979;
    if (fabs(fabs(q) - 1) < 1e-6)
        return b / sqrt(2.0) * ((1 + 2 / 3.14159265358979) * sin(3.14159265358979 / (4 * b)) +
                                (1 - 2 / 3.14159265358979) * cos(3.14159265358979 / (4 * b)));
    return (sin(3.14159265358979 * t * (1 - b)) + q * cos(3.14159265358979 * t * (1 + b))) / (3.14159265358979 * t * (1 - q * q));
}

void jch_init_tables(void)
{
    enum { HALF = 200 };           /* samples; FE's window reaches 0 at 217 */
    static double g[HALF + 1];
    double sw = 0, sp = 0, norm = 0;
    int i, n, k;
    if (ready) return;
    for (n = 0; n <= HALF; n++) {
        double edge = n < 140 ? 1.0 : 0.5 + 0.5 * cos(3.14159265358979 * (n - 140) / (HALF - 140));
        g[n] = pulse((double)n / FE_HOP_SAMPLES) * edge / window_at(n);
        norm += (n ? 2 : 1) * g[n] * window_at(n);
    }
    for (i = 0; i <= (JCH_J + 1) * JCH_SUB; i++) {
        double v = 0, nu = (double)i / JCH_SUB, taper = nu < JCH_J - 2 ? 1.0 : 0.5 + 0.5 * cos(3.14159265358979 * (nu - (JCH_J - 2)) / 3.0);
        for (n = 0; n <= HALF; n++) v += (n ? 2 : 1) * g[n] * cos(FE_TWO_PI * nu * n / FE_FFT_SIZE);
        weight[i] = (float)(v / norm * taper);
    }
    for (i = 0; i <= (JCH_S + 1) * JCH_SUB; i++) {             /* 1 over the whole of FE's window, and then down to 0 */
        double v = 0, nu = (double)i / JCH_SUB, taper = nu < JCH_S ? 1.0 : JCH_S + 1 - nu;
        for (n = 0; n <= FE_FFT_SIZE / 2 + 295; n++) {
            double g = n < 217 ? 1.0 : 0.5 + 0.5 * cos(3.14159265358979 * (n - 217) / 590.0);
            v += (n ? 2 : 1) * g * cos(FE_TWO_PI * nu * n / FE_FFT_SIZE);
        }
        same[i] = (float)(v / FE_FFT_SIZE * taper);
    }
    for (n = -FE_FFT_SIZE / 2 + 1; n < FE_FFT_SIZE / 2; n++) {
        double w = window_at(n), v = weight[0];
        for (k = 1; k <= JCH_J; k++) v += 2 * weight[k * JCH_SUB] * cos(FE_TWO_PI * k * n / FE_FFT_SIZE);
        sw += w * w;
        sp += w * w * v * v;
    }
    noiseGain = (float)(sp / sw);
    for (sw = 0, n = -FE_FFT_SIZE / 2 + 1; n < FE_FFT_SIZE / 2; n++) sw += window_at(n);
    edgeBin = (float)(pow(FE_FFT_SIZE / (FE_TWO_PI * sw), 2.0));
    edgeSample = (float)(pow(FE_FFT_SIZE * g[0] / (FE_TWO_PI * norm), 2.0) * pow(FE_FFT_SIZE / sw, 2.0));
    for (i = 0; i <= (JCH_J + 26) * JCH_SUB; i++) {
        double v = 0, all = 0;
        for (n = -FE_FFT_SIZE / 2 + 1; n < FE_FFT_SIZE / 2; n++) {
            double w = window_at(n);
            v += w * cos(FE_TWO_PI * i / JCH_SUB * n / FE_FFT_SIZE);
            all += w;
        }
        response[i] = (float)(v / all);
    }
    for (i = 0; i <= (JCH_J + 12) * JCH_SUB; i++) {
        double v = 0;
        for (k = -JCH_J; k <= JCH_J; k++) v += weight[abs(k) * JCH_SUB] * response[abs(k * JCH_SUB - i)];
        through[i] = (float)v;
    }
    for (i = 0; i <= 2 * JCH_J; i++) {
        double v = 0;
        for (n = -FE_FFT_SIZE / 2 + 1; n < FE_FFT_SIZE / 2; n++) {
            double w = window_at(n);
            v += w * w * cos(FE_TWO_PI * i * n / FE_FFT_SIZE);
        }
        noiseCorr[i] = v / sw;
    }
    for (i = 0; i < JCH_FFT / 2; i++) {
        fftC[i] = (float)cos(FE_TWO_PI * i / JCH_FFT);
        fftS[i] = (float)-sin(FE_TWO_PI * i / JCH_FFT);
    }
    ready = 1;
}

static void fft(JchCpx *x)         /* in place, JCH_FFT points */
{
    int i, j, k, len;
    for (i = 1, j = 0; i < JCH_FFT; i++) {
        int bit = JCH_FFT >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) { JchCpx t = x[i]; x[i] = x[j]; x[j] = t; }
    }
    for (len = 2; len <= JCH_FFT; len <<= 1) {
        int step = JCH_FFT / len;
        for (i = 0; i < JCH_FFT; i += len)
            for (k = 0; k < len / 2; k++) {
                JchCpx *a = x + i + k, *b = a + len / 2;
                float c = fftC[k * step], s = fftS[k * step], r = b->re * c - b->im * s, m = b->re * s + b->im * c;
                b->re = a->re - r; b->im = a->im - m;
                a->re += r; a->im += m;
            }
    }
}

void jch_init(Jch *c, JsdShared *s, double bin, double firstBin, double turn, float found)
{
    jch_init_tables();
    memset(c, 0, sizeof *c);
    c->bin = c->foundBin = bin;
    c->found = found;
    c->firstBin = firstBin;
    c->turn = turn;
    c->jsd = jsd_new(s);
}

void jch_free(Jch *c) { jsd_free(c->jsd); }

static float weight_at(double x)
{
    int i = (int)(fabs(x) * JCH_SUB + 0.5);
    return i <= (JCH_J + 1) * JCH_SUB ? weight[i] : 0.0f;
}

static double response_at(double x)
{
    int i = (int)(fabs(x) * JCH_SUB + 0.5);
    return i <= (JCH_J + 26) * JCH_SUB ? response[i] : 0.0;
}

static float through_at(double x)
{
    int i = (int)(fabs(x) * JCH_SUB + 0.5);
    return i <= (JCH_J + 12) * JCH_SUB ? through[i] : 0.0f;
}

/* the weights for a channel with neighbours: they change the sample's noise and what is left of the neighbours in it as
 * little as they can from the usual ones: the least of (a - a0)' M (a - a0) + a' Q a, with M the covariance of the noise in
 * the bins and Q that of the neighbours' signals, whose keying is some bins wide */
static void shape(Jch *c)
{
    enum { N = 2 * JCH_J + 1, F = 7 };
    static const double off[F] = { -2.4, -1.6, -0.8, 0.0, 0.8, 1.6, 2.4 }, part[F] = { 0.03, 0.15, 0.6, 1.0, 0.6, 0.15, 0.03 };
    double M[N][N], b[N], a0[N], sum = 0.0, was = 0.0, now = 0.0, gain = 0.0, gain0 = 0.0;
    int k0 = (int)floor(c->bin + 0.5), i, j, k, f;
    if (!c->nNear || c->mirror) return;
    for (f = 0; f < F; f++) sum += part[f] * response_at(off[f]) * response_at(off[f]);
    for (i = 0; i < N; i++) {
        a0[i] = weight_at(k0 + i - JCH_J - c->bin);
        for (j = 0; j < N; j++) M[i][j] = noiseCorr[abs(i - j)] + (i == j ? 1e-4 : 0.0);
    }
    for (i = 0; i < N; i++) {
        b[i] = 0.0;
        for (j = 0; j < N; j++) b[i] += M[i][j] * a0[j];
        was += a0[i] * b[i];
    }
    for (k = 0; k < c->nNear; k++)
        for (f = 0; f < F && fabs(c->nearBin[k] - c->bin) <= JCH_REACH; f++) {
            double r[N], p = c->nearPower[k] * part[f] / sum;
            for (i = 0; i < N; i++) r[i] = response_at(k0 + i - JCH_J - c->nearBin[k] - off[f]);
            for (i = 0; i < N; i++) for (j = 0; j < N; j++) M[i][j] += p * r[i] * r[j];
        }
    for (i = 0; i < N; i++)                                    /* by Cholesky's method */
        for (j = 0; j <= i; j++) {
            double s = M[i][j];
            for (k = 0; k < j; k++) s -= M[i][k] * M[j][k];
            M[i][j] = i == j ? sqrt(s > 1e-12 ? s : 1e-12) : s / M[j][j];
        }
    for (i = 0; i < N; i++) { for (k = 0; k < i; k++) b[i] -= M[i][k] * b[k]; b[i] /= M[i][i]; }
    for (i = N - 1; i >= 0; i--) { for (k = i + 1; k < N; k++) b[i] -= M[k][i] * b[k]; b[i] /= M[i][i]; }
    for (i = 0; i < N; i++) {
        double r = response_at(k0 + i - JCH_J - c->bin);
        gain0 += a0[i] * r;
        gain += b[i] * r;
    }
    gain = gain0 / gain;                                       /* the signal itself keeps its strength */
    for (i = 0; i < N; i++) {
        c->w[i] = (float)(b[i] *= gain);
        for (j = 0; j < i; j++) now += 2.0 * b[i] * b[j] * noiseCorr[i - j];
        now += b[i] * b[i];
    }
    c->wNoise = (float)(now / was);
    for (k = 0; k < c->nNear; k++) {
        double r = 0.0;
        for (i = 0; i < N; i++) r += b[i] * response_at(k0 + i - JCH_J - c->nearBin[k]);
        c->nearThrough[k] = (float)r;
    }
}

float jch_skirt(float power, double away)
{
    double r = response_at(away), q = fabs(away) < 1.0 ? 1.0 : away;
    return power * (float)(r * r + 0.3 * edgeBin / (q * q));   /* 0.3: the part of the frames that have an edge */
}

void jch_near(Jch *c, int n, const double *bin, const float *power, const uint8_t *image)
{
    int i, k, mirror = JCH_MIRROR, old = n == c->nNear;
    for (i = 0; i < n; i++) if (!image[i] && fabs(bin[i] - c->bin) <= JCH_REACH) mirror = 0;
    if (mirror || c->mirror) old = 0;
    for (i = 0; i < n && old; i++)
        if (fabs(bin[i] - c->nearBin[i]) > 0.1 || power[i] > 1.6f * c->nearPower[i] || power[i] < 0.6f * c->nearPower[i]) old = 0;
    if (old) return;
    if (!c->nNear) c->nearFrom = c->t;
    for (i = 0; i < n; i++) {                                  /* one that has come in */
        for (k = 0; k < c->nNear && fabs(bin[i] - c->nearBin[k]) > 1.5; k++) ;
        if (k == c->nNear && fabs(bin[i] - c->bin) < JCH_BEYOND) c->nearFrom = c->t;
    }
    c->mirror = mirror;
    for (i = 0; i < n; i++) {
        c->nearThrough[i] = through_at(bin[i] - c->bin);
        c->nearBin[i] = bin[i]; c->nearPower[i] = power[i]; c->nearImage[i] = image[i];
    }
    c->nNear = n;
    shape(c);
}

void jch_beyond(Jch *c, int n, const double *bin)
{
    memcpy(c->beyondBin, bin, (size_t)n * sizeof *bin);
    c->nBeyond = n;
}

/* noise power of a sample from the bins of one side: the mean of the lower half, which a signal there cannot raise much. Where
 * neighbours add more than most to a bin, by reach, it is left out, and the others' mean is taken. If too few are left, all tell
 * it when the neighbours add little to what is in them now: most is from the noise so far, which may have been much less. -1:
 * they do not tell */
static float side(const float *power, const float *reach, float most, int from, int to)
{
    float v[JCH_NOISE_OUT - JCH_NOISE_IN + 1], all[JCH_NOISE_OUT - JCH_NOISE_IN + 1], sum = 0.0f, by = 0.0f;
    int n = 0, m = 0, i, k;
    if (from < 0) from = 0;
    if (to > N_BINS - 1) to = N_BINS - 1;
    for (i = from; i <= to; i++) {
        float x = power[i];
        if (reach && reach[i] > 1e29f) continue;
        for (k = m++; k > 0 && all[k - 1] > x; k--) all[k] = all[k - 1];
        all[k] = x;
        if (reach) by += reach[i];
        if (reach && reach[i] > most) continue;
        for (k = n++; k > 0 && v[k - 1] > x; k--) v[k] = v[k - 1];
        v[k] = x;
    }
    if (n >= 4 && n <= to - from) {
        for (i = 0; i < n; i++) sum += v[i];
        return sum / (float)n * noiseGain;
    }
    if (m < 4) return -1.0f;
    k = m / 2;
    for (i = 0; i < k; i++) sum += all[i];
    sum *= 2.11f / (float)k;                                   /* from white noise */
    return n < 4 && by > JCH_SKIRT * sum * (float)m ? -1.0f : sum * noiseGain;
}

#define LEV_STEP 0.125f            /* nats per step of the scale of c->lev, which starts at 1e-12 */

static int lev_of(float p)
{
    float v = (logf(p + 1e-12f) + 27.631f) * (1.0f / LEV_STEP);
    return v < 0.0f ? 0 : (v > 255.0f ? 255 : (int)v);
}

static float power_of(int lev) { return expf(((float)lev + 0.5f) * LEV_STEP - 27.631f); }

/* the power that part q of the channel's recent samples are below */
static float quantile(const Jch *c, float q)
{
    int i, n = 0, want = (int)(q * (float)c->nh) + 1;
    for (i = 0; i < 255; i++) if ((n += c->hist[i]) >= want) break;
    return power_of(i);
}

/* the power that a quarter of its samples are below in those of the frames from a to b in which a side has at least that much
 * noise; -1: there are too few */
static float quiet_quarter(const Jch *c, long a, long b, float loud)
{
    const int R = JCH_RING - 1;
    uint8_t count[256] = { 0 };
    int i, k = 0, n = 0;
    if (a < 0) a = 0;
    if (b > c->t - 1) b = c->t - 1;
    for (; a <= b; a++) if (c->nl[a & R] >= loud || c->nr[a & R] >= loud) { count[c->lev[a & R]]++; k++; }
    if (k < JCH_ASIDE_LEAST) return -1.0f;
    for (i = 0; i < 255; i++) if ((n += count[i]) > k / 4) break;
    return power_of(i);
}

/* a side's mean noise from frame a to b, or further back if too few of these tell it */
static float side_noise(const Jch *c, const float *ring, long a, long b)
{
    float sum = 0.0f;
    long first = c->t - JCH_RING + 1;
    int n = 0;
    if (first < 0) first = 0;
    for (; b >= first && (b >= a || n < JCH_NOISE_LEAST); b--)
        if (ring[b & (JCH_RING - 1)] >= 0.0f) { sum += ring[b & (JCH_RING - 1)]; n++; }
    return n ? sum / (float)n : -1.0f;
}

/* the noise power of a sample from frame a to b, as the bins beside the signal tell it. When there is a signal in these that is
 * not known yet, the channel's own samples stay quiet while it is loud */
static float noise_beside(const Jch *c, long a, long b)
{
    float l = side_noise(c, c->nl, a, b), r = side_noise(c, c->nr, a, b);
    float s = l < 0.0f ? r : (r < 0.0f ? l : (l * l + r * r) / (l + r + 1e-30f));   /* between two unlike sides, nearer to the higher */
    if (s > JCH_ASIDE * quantile(c, 0.25f)) {
        float most = JCH_ASIDE * quiet_quarter(c, a, b, 0.5f * s);
        if (most >= 0.0f && s > most) s = most;
    }
    return s;
}

/* the same near frame d, of which the frames up to b are there */
static float noise_around(const Jch *c, long d, long b)
{
    return noise_beside(c, d - JCH_NOISE_HALF, b < d + JCH_NOISE_HALF ? b : d + JCH_NOISE_HALF);
}

/* the same, but from the quiet part of the channel's own samples if that is louder, because the receiver's filter is narrower
 * than the space between those bins: they are key up at least a third of the time. In digital silence there are only rounding
 * errors, in which no signal is to be found: there it is the least there can be */
static float noise_near(const Jch *c, long d, long b)
{
    float s = noise_around(c, d, b), own = quantile(c, 0.25f) * (1.0f / JCH_OWN_Q);
    if (s < own) s = own;
    return s > c->least ? s : c->least;
}

/* whether the line at that place of the spectrum, in steps of it from c->bin, is another station's */
static int is_near(const Jch *c, float at, float away)
{
    int j;
    for (j = 0; j < c->nNear; j++) if (fabsf((float)((c->nearBin[j] - c->bin) * c->turn * JCH_FFT) - at) < away) return 1;
    return 0;
}

/* whether the line there, with that power over the square of the samples' weights, can be the signal the channel was made for */
static int is_found(const Jch *c, float at, float power)
{
    return power >= JCH_FOUND_PART * c->found || fabs(c->bin + at / (c->turn * JCH_FFT) - c->foundBin) <= JCH_FOUND_BINS;
}

/* whether the line there is far enough inside the band for its keying and the noise beside it to be told */
static int is_inside(const Jch *c, float at)
{
    double bin = c->bin + at / (c->turn * JCH_FFT);
    return bin >= JCH_LINE_EDGE && bin <= N_BINS - 1 - JCH_LINE_EDGE;
}

/* the spectrum of these n samples as they would be if the carrier did not drift: of the slope that is here, frame number mid keeps
 * its phase and frequency */
static void bent_spectrum(JchCpx *x, const JchCpx *y, int n, int mid, float slope)
{
    const float co = cosf(slope), si = -sinf(slope);
    float wr = 1.0f, wi = 0.0f, vr = cosf(0.5f * slope), vi = -sinf(0.5f * slope), t;
    int k, i;
    for (k = 0; k <= mid || mid + k < n; k++) {                /* w: the turn of the samples k away, -slope k^2 / 2 */
        for (i = mid - k; i <= mid + k; i += k ? 2 * k : 1) {
            if (i < 0 || i >= n) continue;
            x[i].re = y[i].re * wr - y[i].im * wi;
            x[i].im = y[i].re * wi + y[i].im * wr;
        }
        t = wr * vr - wi * vi; wi = wr * vi + wi * vr; wr = t;
        t = vr * co - vi * si; vi = vr * si + vi * co; vr = t;
    }
    memset(x + n, 0, (size_t)(JCH_FFT - n) * sizeof *x);
    fft(x);
}

static float power_at(const JchCpx *x, int i) { i &= JCH_FFT - 1; return x[i].re * x[i].re + x[i].im * x[i].im; }

typedef struct { float at, power, best, slope; } Line;   /* its place in steps of the spectrum, its power, that times its chance */

static Line best_line(const JchCpx *y, int n, int mid, float slope, const float *chance)
{
    JchCpx x[JCH_FFT];
    Line q = { 0.0f, 0.0f, -1.0f, slope };
    float l, r, m;
    int i, k = 0;
    bent_spectrum(x, y, n, mid, slope);
    for (i = 0; i < JCH_FFT; i++) {
        float p = power_at(x, i) * chance[i];
        if (p > q.best) { q.best = p; k = i; }
    }
    l = sqrtf(power_at(x, k - 1) * chance[(k - 1) & (JCH_FFT - 1)]); r = sqrtf(power_at(x, k + 1) * chance[(k + 1) & (JCH_FFT - 1)]);
    m = l - 2.0f * sqrtf(q.best) + r;
    q.at = (float)(k < JCH_FFT / 2 ? k : k - JCH_FFT) + (m < 0.0f ? 0.5f * (l - r) / m : 0.0f);
    q.power = power_at(x, k);
    return q;
}

/* whether the amplitude of line o, with another slope than q, is higher by that part and that much. Its chance does not count here:
 * of a mark or two every slope makes the same line, and it would be taken for having that where it was expected; and with the wrong
 * slope so far, that is far from where the right one has it */
static int is_sharper(const Line *o, const Line *q, float part, float much)
{
    return sqrtf(o->power) > sqrtf(q->power) * (1.0f + part) + much;
}

/* the carrier's offset from c->bin at frame d, from the spectrum of the samples near it, and how fast it drifts: with the right
 * slope the line is sharpest. If it is not sharp one next to that so far is tried at every look, and some farther away, all in turn */
static void find_line(Jch *c, long d)
{
    JchCpx y[JCH_LINE_BACK + JCH_LOOK + 1];
    float chance[JCH_FFT], noise, all, prev = c->lineNow * JCH_FFT / (float)FE_TWO_PI, h1 = 0.0f, h2 = 0.0f, in = 0.0f;
    const float sd = JCH_LINE_HZ * (1.0f + (float)(c->quiet < 300 ? c->quiet : 300) / 100.0f) *
                     (float)(JCH_FFT * FE_HOP_SAMPLES / (double)FE_SAMPLE_RATE);
    const float far = JCH_LINE_FAR * (float)(JCH_FFT * FE_HOP_SAMPLES / (double)FE_SAMPLE_RATE), other = d ? JCH_LINE_ELSE : JCH_LINE_ELSE0;
    long a = d - JCH_LINE_BACK, b = c->t - 1, u;
    int i, n, mid;
    Line q, o;
    if (a < c->turned) a = c->turned;                          /* what was heard before was another station */
    n = (int)(b - a) + 1;
    mid = (int)(d - a);
    for (u = a; u <= b; u++) {
        const float h = u <= d ? 1.0f - 0.8f * (float)(d - u) / JCH_LINE_BACK : 1.0f - 0.8f * (float)(u - d) / (float)(JCH_LOOK + 1);
        y[u - a].re = c->y[u & (JCH_RING - 1)].re * h;
        y[u - a].im = c->y[u & (JCH_RING - 1)].im * h;
        h1 += h; h2 += h * h;
        in += sqrtf(y[u - a].re * y[u - a].re + y[u - a].im * y[u - a].im);
    }
    for (i = 0; i < JCH_FFT; i++) {
        float at = (float)(i < JCH_FFT / 2 ? i : i - JCH_FFT), f = at - prev;
        chance[i] = expf(-0.5f * f * f / (sd * sd));
        if (chance[i] < other && fabsf(f) < far && !is_near(c, at, fabsf(f))) chance[i] = other;
        if (!is_inside(c, at)) chance[i] = 0.0f;
    }
    if (c->found > 0.0f) {                                     /* what cannot be the signal the channel was made for */
        JchCpx x[JCH_FFT];
        bent_spectrum(x, y, n, mid, c->slope);
        for (i = 0; i < JCH_FFT; i++)
            if (!is_found(c, (float)(i < JCH_FFT / 2 ? i : i - JCH_FFT), power_at(x, i) / (h1 * h1))) chance[i] = 0.0f;
    }
    q = best_line(y, n, mid, c->slope, chance);
    noise = noise_near(c, d, b);
    all = noise_beside(c, a, b);                               /* there may have been more of it before, or be soon */
    noise = (all > noise ? all : noise) * h2;
    if (q.best <= JCH_LINE_MIN * noise) {                      /* nothing there */
        c->quiet += JCH_LINE_EVERY;
        c->slope *= JCH_SLOPE_REST;
        return;
    }
    c->quiet = 0;
    if (d > 0 && q.power < JCH_SHARP * in * in) {
        const int most = (int)(JCH_SLOPE_MOST / JCH_SLOPE + 0.5f);     /* steps */
        const float amp = sqrtf(noise);
        float s = c->slope + (++c->looks & 1 ? JCH_SLOPE : -JCH_SLOPE);
        Line p = { 0.0f, 0.0f, 0.0f, 0.0f };                   /* the best of those farther away */
        if (fabsf(s) <= JCH_SLOPE_MOST) {
            const int less = fabsf(s) < fabsf(c->slope);       /* it takes more to say that there is a slope than that there is less */
            o = best_line(y, n, mid, s, chance);
            if (is_sharper(&o, &q, less ? 0.0f : JCH_SLOPE_PART, less ? 0.0f : JCH_SLOPE_MIN * amp)) q = o;
        }
        for (i = c->wins ? -1 : 0; i < JCH_SLOPE_TRIES && most; i++) {     /* -1: the one that was better at the last look */
            if (i >= 0) {
                s = (float)(2 * c->tried - most) * JCH_SLOPE;
                c->tried = (c->tried + 1) % (most + 1);
                if (c->wins && s == c->other) continue;
            } else s = c->other;
            if (fabsf(s - c->slope) < 1.5f * JCH_SLOPE) { if (i < 0) c->wins = 0; continue; }
            o = best_line(y, n, mid, s, chance);
            if (!is_sharper(&o, &q, JCH_SLOPE_ELSE, JCH_SLOPE_ELSE_MIN * amp)) { if (i < 0) c->wins = 0; }
            else if (i < 0) { c->wins++; p = o; }
            else if (!c->wins || o.power > p.power) { c->wins = 1; c->other = s; p = o; }
        }
        if (c->wins >= JCH_SLOPE_LOOKS) { q = p; c->wins = 0; }
        c->slope = q.slope;
    } else c->wins = 0;
    if (q.power >= JCH_FOUND_PART * c->found * h1 * h1) c->found = 0.0f;
    c->lineNow = q.at * (float)FE_TWO_PI / JCH_FFT;
}

/* another station may answer, on another pitch. When the first mark after a pause is about to be decoded, the spectrum of what
 * has been heard since tells where it is, and the channel turns to it at once */
static void other_line(Jch *c, long d)
{
    const int R = JCH_RING - 1;
    const float hz = (float)(JCH_FFT * FE_HOP_SAMPLES / (double)FE_SAMPLE_RATE), prev = c->line * JCH_FFT / (float)FE_TWO_PI;
    long s = d + 2, u;                                         /* the frame in which it may begin */
    float noise, quiet, best = 0.0f, here = 0.0f, off = 0.0f, n;
    JchCpx x[JCH_FFT];
    int i, k = 0;
    if (s < JCH_OTHER_PAUSE + 2 || c->t - s < JCH_OTHER_LEAST) return;
    noise = noise_near(c, d, c->t - 1);
    if (c->p3[(s + 1) & R] < 6.0f * noise || c->p3[s & R] < 3.0f * noise) return;
    quiet = 0.1f * c->p3[(s + 1) & R];
    if (quiet < 3.5f * noise) quiet = 3.5f * noise;
    for (u = s - JCH_OTHER_PAUSE - 1; u < s - 1; u++) if (c->p3[u & R] > quiet) return;
    memset(x, 0, sizeof x);
    for (u = s - 1; u < c->t; u++) x[u - s + 1] = c->y[u & R];
    n = (float)(c->t - s + 1);
    fft(x);
    for (i = 0; i < JCH_FFT; i++) {
        float at = (float)(i < JCH_FFT / 2 ? i : i - JCH_FFT), f = fabsf(at - prev), p = x[i].re * x[i].re + x[i].im * x[i].im;
        if (f < JCH_OTHER_AWAY * hz && p > here) here = p;
        if (f < JCH_LINE_FAR * hz && p > best && is_inside(c, at) && !is_near(c, at, f)) { best = p; k = i; }
    }
    if (best < JCH_OTHER_MIN * noise * n || here > JCH_OTHER_PART * best) return;
    if (c->found > 0.0f && !is_found(c, (float)(k < JCH_FFT / 2 ? k : k - JCH_FFT), best / (n * n))) return;
    {
        const JchCpx *a = &x[(k + JCH_FFT - 1) % JCH_FFT], *b = &x[(k + 1) % JCH_FFT];
        float l = sqrtf(a->re * a->re + a->im * a->im), r = sqrtf(b->re * b->re + b->im * b->im), q = l - 2 * sqrtf(best) + r;
        if (q < 0.0f) off = 0.5f * (l - r) / q;
    }
    c->line = c->lineNow = ((float)(k < JCH_FFT / 2 ? k : k - JCH_FFT) + off) * (float)FE_TWO_PI / JCH_FFT;
    c->slope = 0.0f;
    c->turned = d;
}

/* turns the ring to another frequency, so that the pulse stays on the carrier; frame d is the next to be decoded, and what
 * the decoder sees of it must not jump in phase */
static void recentre(Jch *c, long d)
{
    double shift = floor(c->line / (FE_TWO_PI * c->turn) * JCH_SUB + 0.5) / JCH_SUB, w = -FE_TWO_PI * c->turn * shift;
    int i;
    for (i = 0; i < JCH_RING && i < c->t; i++) {                /* the newest keeps its phase */
        JchCpx *y = &c->y[(c->t - 1 - i) & (JCH_RING - 1)], q = *y;
        double a = -w * i, co = cos(a), si = sin(a);
        y->re = (float)(q.re * co - q.im * si);
        y->im = (float)(q.re * si + q.im * co);
    }
    c->bin += shift;
    shape(c);
    c->line += (float)w;
    c->lineNow += (float)w;
    c->fine -= w * (double)(c->t - d);
}

double jch_bin(const Jch *c) { return c->bin + c->line / (FE_TWO_PI * c->turn); }

/* takes the sample of frame d into the means of the turns */
static void turn_over(Jch *c, long d, float re, float im, float top)
{
    JchCpx *was = &c->was[d % JCH_TURN], u;
    float p = re * re + im * im, a;
    int strong = p > JCH_TURN_PART * top;
    if (strong && (was->re != 0.0f || was->im != 0.0f)) {
        a = 1.0f / sqrtf(p);
        u.re = (re * was->re + im * was->im) * a;
        u.im = (im * was->re - re * was->im) * a;
        c->once.re += JCH_TURN_IIR * (u.re - c->once.re);
        c->once.im += JCH_TURN_IIR * (u.im - c->once.im);
        c->twice.re += JCH_TURN_IIR * (u.re * u.re - u.im * u.im - c->twice.re);
        c->twice.im += JCH_TURN_IIR * (2.0f * u.re * u.im - c->twice.im);
    }
    a = strong ? 1.0f / sqrtf(p) : 0.0f;
    was->re = re * a;
    was->im = im * a;
}

float jch_turning(const Jch *c)
{
    float x = sqrtf(c->twice.re * c->twice.re + c->twice.im * c->twice.im) - sqrtf(c->once.re * c->once.re + c->once.im * c->once.im);
    return x > 0.0f ? x : 0.0f;
}

static void decode(Jch *c, long d)
{
    const int R = JCH_RING - 1;
    long a = d - JCH_LEVEL_BACK, b = c->t - 1, u;
    float top = 0.0f, noise = noise_near(c, d, c->t - 1), quiet, peak, co, si;
    JchCpx q;
    double ph;
    c->lineNow += c->slope;
    c->line += c->slope;
    if (d == 0) {                                               /* the first estimate, from all there is */
        c->lineNow = 0.0f;
        find_line(c, d);
        c->line = c->lineNow;
        recentre(c, d);
    } else {
        if (d % JCH_LINE_EVERY == 0) find_line(c, d);
        other_line(c, d);
        if (fabs(c->line) > FE_TWO_PI * c->turn * 0.5) recentre(c, d);
    }
    q = c->y[d & R];
    if (a < 0) a = 0;
    for (u = a; u <= b; u++) if (c->p3[u & R] > top) top = c->p3[u & R];
    quiet = noise;
    if (c->crash[d & R] > 1.0f) {
        float l = c->nl[d & R], r = c->nr[d & R], x = noise * c->crash[d & R];
        if (l < 0.0f || (r >= 0.0f && r < l)) l = r;
        if (l >= 0.0f && x > JCH_CRASH_SIDE * l) x = JCH_CRASH_SIDE * l;
        if (x > noise) noise = x;
    }
    noise *= c->more[d & R];
    if (noise < JCH_FLOOR * top) noise = JCH_FLOOR * top;
    if (noise < c->least) noise = c->least;
    peak = top;
    top -= noise;
    if (top < noise) top = noise;
    c->line += JCH_LINE_IIR * (c->lineNow - c->line);
    c->fine += c->line;
    if (c->fine > FE_TWO_PI) c->fine -= FE_TWO_PI; else if (c->fine < -FE_TWO_PI) c->fine += FE_TWO_PI;
    ph = -c->fine;
    co = (float)cos(ph); si = (float)sin(ph);
    c->narrow += JCH_NARROW_IIR * ((noise_around(c, d, c->t - 1) < quiet ? 1.0f : 0.0f) - c->narrow);
    jsd_set_hum(c->jsd, JCH_HUM + (JCH_HUM_NARROW - JCH_HUM) * c->narrow);
    jsd_step(c->jsd, q.re * co - q.im * si, q.re * si + q.im * co, noise, top);
    c->z2 = (q.re * q.re + q.im * q.im) / noise;
    turn_over(c, d, q.re * co - q.im * si, q.re * si + q.im * co, peak);
    {
        double ev = jsd_evidence(c->jsd), gain = ev - c->lastEv;
        float p = jsd_power(c->jsd);
        c->energy += gain * quiet;
        if (jsd_sending(c->jsd)) {
            float n = 1.0f / (float)++c->sent;
            c->loud += (n > JCH_LOUD_IIR ? n : JCH_LOUD_IIR) * ((float)gain * quiet - c->loud);
        } else {
            c->loud -= JCH_LOUD_REST * c->loud;
        }
        c->proof += (float)gain - c->proof * JCH_PROOF_IIR;
        c->late += (float)gain - c->late * JCH_LATE_IIR;
        c->lastEv = ev;
        if (p > 0.0f && jsd_sending(c->jsd)) c->snr = c->snr > 0.0f ? c->snr + 0.03f * (p / quiet - c->snr) : p / quiet;
    }
}

float jch_band(JchBand *b, const float *power)
{
    float v[N_BINS], f, a = b->t < 32 ? 1.0f / (float)(b->t + 1) : 1.0f / 32.0f;
    float top = 0.0f;
    int i, n = 0;
    for (i = 0; i < N_BINS; i++) if (power[i] > top) top = power[i];
    for (i = 0; i < N_BINS; i++) {
        float u = b->usual[i], p = power[i];
        if (u > VAIL_TUNE_POWER_FLOOR) v[n++] = p / (u > JCH_CRASH_TOP * top ? u : JCH_CRASH_TOP * top);
        if (b->t > 8 && p > 4.0f * u) p = 4.0f * u;             /* a crash or a mark does not become usual at once */
        b->usual[i] = u + a * (p - u) + VAIL_TUNE_POWER_FLOOR * 1e-3f;
    }
    b->t++;
    if (n < N_BINS / 2 || b->t < 8) return 1.0f;
    f = filt_select(v, n, n / 2) * (1.0f / 0.69f);              /* 0.69: the median of an exponential distribution */
    return f > JCH_CRASH_MIN ? 1.0f + JCH_CRASH * (f - 1.0f) : 1.0f;
}

/* a channel's sample at a frequency in bins, with the usual weights or those given */
static JchCpx sample_at(const float *bins, double at, const float *w)
{
    int k0 = (int)floor(at + 0.5), j;
    JchCpx y = { 0.0f, 0.0f };
    for (j = -JCH_J; j <= JCH_J; j++) {
        int k = k0 + j;
        float x;
        if (k < 0 || k >= N_BINS) continue;
        x = w ? w[j + JCH_J] : weight_at(k - at);
        y.re += x * bins[2 * k]; y.im += x * bins[2 * k + 1];
    }
    return y;
}

/* FE's bin at a frequency between the bins */
static JchCpx bin_at(const float *bins, double at)
{
    int k0 = (int)floor(at + 0.5), k;
    JchCpx x = { 0.0f, 0.0f };
    for (k = k0 - JCH_S; k <= k0 + JCH_S; k++) {
        int q = (int)(fabs(k - at) * JCH_SUB + 0.5);
        if (k < 0 || k >= N_BINS || q > (JCH_S + 1) * JCH_SUB) continue;
        x.re += same[q] * bins[2 * k]; x.im += same[q] * bins[2 * k + 1];
    }
    return x;
}

/* takes a signal out of *y: what its carrier leaves there while its key is down, which is known, steady x its bin s; and its
 * keying. The sidebands of a keyed carrier are mirror images of each other: what is on one side of the signal is in the
 * sample as far on its other side, image, too, but for the noise there; their power is at most that, and what is more in the image
 * is something else. Returns how far that and what stays raise the noise, over the usual */
static float take_off(JchCpx *y, JchCpx s, JchCpx image, float steady, float most, float noise)
{
    float ps = s.re * s.re + s.im * s.im, more = JCH_UNEVEN * steady * steady * ps / noise, x, rest = noise, g, ur, ui;
    y->re -= steady * s.re; y->im -= steady * s.im;
    image.re -= steady * s.re; image.im -= steady * s.im;
    x = image.re * image.re + image.im * image.im - noise;
    if (x > most) { rest += x - most; x = most; }
    if (x <= 0.0f || ps <= 0.0f) return more;
    if (x > JCH_UNLIKE * (y->re * y->re + y->im * y->im + noise)) return more + x / noise;     /* another's: there is no such thing here */
    g = x / (x + rest);
    ur = (s.re * s.re - s.im * s.im) / ps; ui = 2.0f * s.re * s.im / ps;    /* twice the carrier's phase */
    y->re -= g * (ur * image.re + ui * image.im);
    y->im -= g * (ui * image.re - ur * image.im);
    return more + (g * g * rest + ((1.0f - g) * (1.0f - g) + JCH_UNEVEN) * x) / noise;
}

/* how strong a step a signal's key makes in this frame, as the power a tone of that amplitude has in its bin: from what there is
 * on both sides of the signal but its carrier. s: its bin; noise: in a bin */
static float step_of(const float *bins, double at, JchCpx s, float noise)
{
    float r = (float)response_at(JCH_EDGE_AT), low = 0.0f;
    int i;
    for (i = -1; i <= 1; i += 2) {
        JchCpx x = bin_at(bins, at + i * JCH_EDGE_AT);
        float a = x.re - r * s.re, b = x.im - r * s.im, p = a * a + b * b - noise;
        if (i < 0 || p < low) low = p;
    }
    return low > 0.0f ? low * (float)(JCH_EDGE_AT * JCH_EDGE_AT) / edgeBin : 0.0f;
}

void jch_beside(const Jch *c, const float *bins, int first, int last, float *out)
{
    double at = jch_bin(c);
    JchCpx s = bin_at(bins, at);
    float noise = c->noiseNow / noiseGain, step;
    int k;
    if (noise <= 0.0f) return;
    step = JCH_EDGE * edgeBin * step_of(bins, at, s, noise);
    for (k = first; k <= last; k++) {
        double d = k - at;
        JchCpx y;
        if (k < 0 || k >= N_BINS || fabs(d) < 1.0) continue;
        y.re = bins[2 * k]; y.im = bins[2 * k + 1];
        (void)take_off(&y, s, bin_at(bins, at - d), (float)response_at(d), step / (float)(d * d), noise);
        out[k] = y.re * y.re + y.im * y.im;
    }
}

void jch_frame(Jch *c, const float *bins, const float *power, float crash, float least)
{
    const int R = JCH_RING - 1;
    long t = c->t, d;
    int k0 = (int)floor(c->bin + 0.5), j;
    float nl, nr, most = JCH_SKIRT * c->noiseNow / noiseGain, reach[N_BINS], step[JCH_NEAR], add = 1.0f;
    JchCpx y, s[JCH_NEAR];
    {
        double co, si;
        for (j = 0; j < c->nNear + c->nBeyond; j++) {
            const double at = j < c->nNear ? c->nearBin[j] : c->beyondBin[j - c->nNear];
            const float hum = c->noiseNow / noiseGain;
            const JchCpx z = bin_at(bins, at);
            float ps, edge = step_of(bins, at, z, hum);
            int k, side;
            if (j < c->nNear) { s[j] = z; step[j] = edge; }
            /* noise alone must not tell which bins are left out, or those that stay are the lower ones */
            ps = z.re * z.re + z.im * z.im;
            if (ps < JCH_THERE * hum) ps = 0.0f;
            edge = edge * edgeBin > JCH_THERE * hum ? JCH_EDGE * edgeBin * edge : 0.0f;
            for (side = -1; side <= 1; side += 2)
                for (k = JCH_NOISE_IN; k <= JCH_NOISE_OUT; k++) {
                    int i = k0 + side * k;
                    double r = response_at(i - at), d = fabs(i - at);
                    if (i < 0 || i >= N_BINS) continue;
                    if (!j) reach[i] = 0.0f;
                    reach[i] += d < JCH_KEEP_OFF ? 1e30f : (float)(r * r) * ps + edge / (float)(d * d);
                }
        }
        y = sample_at(bins, c->bin, c->nNear && !c->mirror ? c->w : NULL);
        nl = side(power, j && most > 0.0f ? reach : NULL, most, k0 - JCH_NOISE_OUT, k0 - JCH_NOISE_IN);
        nr = side(power, j && most > 0.0f ? reach : NULL, most, k0 + JCH_NOISE_IN, k0 + JCH_NOISE_OUT);
        if (c->nNear && !c->mirror) { if (nl > 0.0f) nl *= c->wNoise; if (nr > 0.0f) nr *= c->wNoise; }
        c->nl[t & R] = nl; c->nr[t & R] = nr;
        c->noiseNow = noise_near(c, t, t);
        if (c->nNear && c->noiseNow > 0.0f) {
            float more = 0.0f;
            for (j = 0; j < c->nNear; j++) {
                float d = (float)(c->nearBin[j] - c->bin), e = edgeSample * step[j] / (d * d);
                if (c->mirror && c->nearImage[j]) {
                    more += take_off(&y, s[j], sample_at(bins, c->bin + 2.0 * d, NULL), c->nearThrough[j], JCH_EDGE * e, c->noiseNow);
                } else {                                       /* what it leaves at an edge can only be reckoned with */
                    float a = c->nearThrough[j] * s[j].re, b = c->nearThrough[j] * s[j].im;
                    y.re -= a; y.im -= b;
                    more += (JCH_UNEVEN * (a * a + b * b) + e) / c->noiseNow;
                }
            }
            add = 1.0f + more;
        }
        c->phase += FE_TWO_PI * c->turn * (c->firstBin + c->bin);
        c->phase -= FE_TWO_PI * floor(c->phase / FE_TWO_PI);
        co = cos(c->phase); si = -sin(c->phase);
        c->y[t & R].re = (float)(y.re * co - y.im * si);
        c->y[t & R].im = (float)(y.re * si + y.im * co);
    }
    c->crash[t & R] = crash;
    c->more[t & R] = add;
    c->least = least * noiseGain;
    {   /* power over three frames, for the frame before */
        const JchCpx *p = &c->y[(t - 1) & R], *q = &c->y[t & R], *o = &c->y[(t - 2) & R];
        float s = q->re * q->re + q->im * q->im;
        c->p3[t & R] = s;
        if (t > 0) { s += p->re * p->re + p->im * p->im; c->p3[(t - 1) & R] = s / 2; }
        if (t > 1) c->p3[(t - 1) & R] = (s + o->re * o->re + o->im * o->im) / 3;
    }
    if (c->nh == JCH_LEVEL_BACK + JCH_LOOK) c->hist[c->lev[(t - c->nh) & R]]--; else c->nh++;
    c->lev[t & R] = (uint8_t)lev_of(c->y[t & R].re * c->y[t & R].re + c->y[t & R].im * c->y[t & R].im);
    c->hist[c->lev[t & R]]++;
    c->t = ++t;
    d = t - 1 - JCH_LOOK;
    if (d >= 0) decode(c, d);
}

void jch_silence(Jch *c, int from, int to)
{
    const int R = JCH_RING - 1;
    long u = c->t - 1 - from;
    for (u = u < 0 ? 0 : u; u <= c->t - 1 - to; u++) {
        c->y[u & R].re = c->y[u & R].im = 0.0f;
        c->p3[u & R] = 0.0f;
    }
}

void jch_finish(Jch *c, int tail)
{
    const int R = JCH_RING - 1;
    long d = c->t - JCH_LOOK, u, from = c->t - tail;
    /* the window of these frames reaches past the end, and the cut there is a click in every bin beside the signal */
    for (u = from < 1 ? 1 : from; u < c->t; u++) {
        c->nl[u & R] = c->nl[(u - 1) & R]; c->nr[u & R] = c->nr[(u - 1) & R];
        c->crash[u & R] = c->more[u & R] = 1.0f;
    }
    for (d = d < 0 ? 0 : d; d < c->t; d++) decode(c, d);
    jsd_finish(c->jsd);
}
