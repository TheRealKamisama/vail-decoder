/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "band.h"
#include "pool.h"
#include "text.h"
#include "vail_internal.h"   /* struct vail_fe: the whole spectrum of the FFT the engine's front end ran */

/* An engine looks for new signals in bins 10..117 of its 128-bin slice. Slices start every 92 bins, so their search
 * ranges overlap by 16 bins (125 Hz). With audio, five slices from FFT bin 16 cover bins 26..501: 203-3914 Hz. */
#define AUDIO_ENGINES     5
#define AUDIO_SLICE_FIRST 16
#define SLICE_STEP  92
#define SEARCH_LO   10
#define SEARCH_HI   117
#define HZ_PER_BIN  7.8125
#define AUDIO_BINS  (FE_FFT_SIZE / 2)

/* The engines decode this many frames of I/Q at a time (85 ms), so that their threads meet a dozen times a second. */
#define IQ_BATCH    8
#define IQ_SPAN     0.96                    /* the part of an I/Q span searched by default: receivers roll off at the ends */
#define IQ_DITHER   1e-5f                   /* rms of the noise added to each of I and Q: -100 dBFS */

/* vail_channel_text reports a slice bin as 200 + bin * 7.8125 Hz. */
#define PITCH_TO_BIN(hz) ((int)lrint(((hz) - 200) / HZ_PER_BIN))

/* Whether a channel is a station of its own is judged from the last HISTORY_FRAMES (5.4 s) of spectrum, kept in blocks of
 * HISTORY_BLOCK frames so that one bin's history is a few cache lines per block rather than one per frame. */
#define HISTORY_FRAMES 512
#define HISTORY_BLOCK  8
#define HISTORY_BLOCKS (HISTORY_FRAMES / HISTORY_BLOCK)
#define CHECK_FRAMES   32                   /* how often a channel not yet judged is looked at */
#define CHECKS_TO_PASS 2

/* The engine re-decodes only the last 26 characters of a channel, so anything older is final. */
#define REVISABLE_CHARS  WRD_WINDOW_MAX

#define LINE_CHARS   60                     /* characters on a line, spaces not counted */
#define QUIET_FRAMES 376                    /* 4 s without new text ends a line */
#define DRAIN_FRAMES 377                    /* 4 s of silence lets the engines finish */
#define TEXT_CAP     (3 * MSG_CAPACITY + 8) /* a character renders to at most 3 bytes */
#define TWIN_BINS    2                      /* 16 Hz: in an overlap of slices, two engines hear one signal this close */
#define SHADOW_COVER 0.5                    /* a shadow is on for at least this part of the stronger channel's on-time */

/* A line is shown when the engine's confidence that its keying is Morse (a log-odds) is at least this, either as the line
 * prints or on average while its text came in (line_score). */
#define MIN_SCORE    1.0f

/* The engine forgets a channel's text when the channel retires, so each one is followed here. */
typedef struct {
    int engine, id;                         /* the channel: ids are only unique within one engine */
    int serial;                             /* this band's number for it */
    long born;                              /* frame it was first seen with text, for which of two twins is older */
    int bin;                                /* in the band's spectrum, so comparable between engines */
    int snr, wpm, state;
    float score;                            /* the engine's confidence that this is Morse, a log-odds */
    float scoreSum;                         /* the score summed over the polls since the unprinted text began, */
    int scoreFrames;                        /* ... and those polls */
    int hidden;                             /* not shown: outside the band, or not a station */
    int passed;                             /* checks passed; at CHECKS_TO_PASS it is a station */
    int seen;
    int len;
    int chars;                              /* characters in the text, spaces not counted */
    int printed;                            /* characters already printed, spaces not counted */
    long dropped;                           /* the engine's count when the text was last taken */
    long changed;                           /* frame of the last change to the text */
    long started;                           /* frame when the unprinted text began */
    char text[TEXT_CAP];
} track;

typedef struct { int engine, id, bin; } live_channel;

typedef struct {
    vail_api *api;
    int start;                              /* first bin of its slice in the band's spectrum */
} engine;

struct band {
    int iq;
    double centerHz, binHz;
    int nBins;                              /* bins of the band's spectrum */
    int centerBin;                          /* I/Q: the bin at the centre frequency */
    vail_fe *fe;
    vail_iq *iqfe;
    engine *eng;
    int nEngines;
    int loBin, hiBin;
    long frame;                             /* frames the engines have decoded */
    uint32_t rng;
    float *history;                         /* [HISTORY_BLOCKS][nBins][HISTORY_BLOCK] powers */
    float *batch;                           /* spectra waiting for the engines, batchCap of them */
    int batchCap, batchFill;
    float *dithered;                        /* I/Q input with the dither added */
    int ditherCap;
    pool *pool;
    track **tracks;
    int nTracks, capTracks, nextSerial;
    live_channel *channels;                 /* every live channel of every engine, text or not */
    int nChannels, capChannels;
    float (*levelCache)[HISTORY_FRAMES];    /* per live channel, its levels this check, when asked for */
    float *peakCache;
    long *levelFrame;                       /* the frame its cache was made at */
    int capCache;
    int showAll;
    double shownLo, shownHi;                /* audio: the band asked for, in Hz */
    long hiddenLines;
    band_line_fn *onLine;
    void *ctx;
};

static double bin_hz(const band *b, int bin)
{
    if (b->iq) return b->centerHz + (bin - b->centerBin) * b->binHz;
    return bin * HZ_PER_BIN;
}

static int hz_bin(const band *b, double hz)
{
    if (b->iq) return (int)floor((hz - b->centerHz) / b->binHz + 0.5) + b->centerBin;
    return (int)floor(hz / HZ_PER_BIN + 0.5);
}

static void make_engines(band *b, int first, int count)
{
    int e;
    b->eng = calloc((size_t)(count > 0 ? count : 1), sizeof *b->eng);
    if (!b->eng) abort();
    for (e = 0; e < count; e++) {
        int start = first + e * SLICE_STEP;
        if (start > b->nBins - VAIL_N_BINS) start = b->nBins - VAIL_N_BINS;
        b->eng[e].start = start;
        if (start + SEARCH_HI < b->loBin || start + SEARCH_LO > b->hiBin) continue;   /* nothing to find there */
        b->eng[e].api = API_New();
        if (!b->eng[e].api) abort();
    }
    b->nEngines = count;
}

band *band_new(const band_setup *s, band_line_fn *onLine, void *ctx)
{
    band *b = calloc(1, sizeof *b);
    if (!b) return NULL;
    b->rng = 2463534242u;
    b->showAll = s->showAll;
    b->onLine = onLine;
    b->ctx = ctx;
    b->iq = s->iq;
    if (s->iq) {
        int first, count;
        b->iqfe = vail_iq_new(s->rate);
        if (!b->iqfe) { free(b); return NULL; }
        b->nBins = vail_iq_bins(b->iqfe);
        b->binHz = vail_iq_bin_hz(b->iqfe);
        b->centerBin = b->nBins / 2;
        b->centerHz = s->centerHz;
        if (s->loHz < s->hiHz) {
            b->loBin = hz_bin(b, s->loHz);
            b->hiBin = hz_bin(b, s->hiHz);
        } else {
            b->loBin = (int)ceil(b->centerBin - IQ_SPAN * b->nBins / 2);
            b->hiBin = (int)floor(b->centerBin + IQ_SPAN * b->nBins / 2);
        }
        if (b->loBin < SEARCH_LO) b->loBin = SEARCH_LO;
        if (b->hiBin > b->nBins - 1 - (VAIL_N_BINS - 1 - SEARCH_HI)) b->hiBin = b->nBins - 1 - (VAIL_N_BINS - 1 - SEARCH_HI);
        if (b->hiBin < b->loBin) b->hiBin = b->loBin;
        first = b->loBin - SEARCH_LO;
        count = (b->hiBin - SEARCH_HI - first + SLICE_STEP - 1) / SLICE_STEP + 1;
        if (count < 1) count = 1;
        make_engines(b, first, count);
        b->batchCap = IQ_BATCH;
        b->ditherCap = vail_iq_hop(b->iqfe) + 2;
        b->dithered = malloc((size_t)b->ditherCap * 2 * sizeof(float));
        if (!b->dithered) abort();
    } else {
        b->fe = vail_fe_new();
        if (!b->fe) abort();
        b->nBins = AUDIO_BINS;
        b->binHz = HZ_PER_BIN;
        b->loBin = (int)floor(s->loHz / HZ_PER_BIN);
        b->hiBin = (int)ceil(s->hiHz / HZ_PER_BIN);
        b->shownLo = s->loHz;
        b->shownHi = s->hiHz;
        make_engines(b, AUDIO_SLICE_FIRST, AUDIO_ENGINES);
        b->batchCap = 1;
    }
    b->history = calloc((size_t)HISTORY_FRAMES * (size_t)b->nBins, sizeof(float));
    b->batch = calloc((size_t)b->batchCap * (size_t)b->nBins, sizeof(float));
    if (!b->history || !b->batch) abort();
    b->pool = pool_new(s->threads);
    if (!b->pool) abort();
    return b;
}

static int is_station(const track *t) { return !t->hidden && t->passed >= CHECKS_TO_PASS; }

/* Offset in s of its nth character, spaces not counted; its length if it has fewer. */
static int offset_of_char(const char *s, int len, int nth)
{
    int i;
    for (i = 0; i < len; i++) {
        if (s[i] == ' ') continue;
        if (nth-- == 0) break;
    }
    return i;
}

static int count_chars(const char *s, int len)
{
    int i, n = 0;
    for (i = 0; i < len; i++) n += s[i] != ' ';
    return n;
}

/* Whether an older channel of another engine is on the same signal, as in an overlap of slices. It is not final: when the
 * older one retires, as a drifting signal leaves its slice, this one carries on. */
static int has_older_twin(const band *b, const track *t)
{
    int i;
    for (i = 0; i < b->nTracks; i++) {
        const track *o = b->tracks[i];
        if (o == t || o->engine == t->engine || !o->seen || !is_station(o) || abs(o->bin - t->bin) > TWIN_BINS) continue;
        if (o->born < t->born || (o->born == t->born && o->serial < t->serial)) return 1;
    }
    return 0;
}

/* How far the unprinted text's keying is Morse: the score now, or its mean while that text came in, whichever is higher.
 * The mean keeps a line whose station was followed by other keying before the line printed; the score now keeps a
 * short message, during which the score is still rising. */
static float line_score(const track *t)
{
    float mean = t->scoreFrames ? t->scoreSum / t->scoreFrames : t->score;
    return mean > t->score ? mean : t->score;
}

/* Prints up to LINE_CHARS characters of the unprinted text, ending at the end of a word if it can. */
static void print_line(band *b, track *t)
{
    char line[TEXT_TIDY_SIZE(TEXT_CAP)];
    int from = offset_of_char(t->text, t->len, t->printed), to = from, n = 0, end;
    while (to < t->len && n < LINE_CHARS) n += t->text[to++] != ' ';
    if (to < t->len && t->text[to] != ' ') {
        int word = to;
        while (word > from && t->text[word - 1] != ' ') word--;
        if (word > from) to = word;
    }
    for (end = to; end > from && t->text[end - 1] == ' '; end--) {}
    if (is_station(t) && end > from && !has_older_twin(b, t)) {
        if (b->showAll || line_score(t) >= MIN_SCORE) {
            band_line out;
            text_tidy(t->text + from, end - from, line);
            out.frame = t->started;
            out.channel = t->serial;
            out.hz = bin_hz(b, t->bin);
            out.snr = t->snr;
            out.wpm = t->wpm;
            out.score = line_score(t);
            out.text = line;
            b->onLine(b->ctx, &out);
        } else {
            b->hiddenLines++;
        }
    }
    t->printed += count_chars(t->text + from, to - from);
    t->started = b->frame;
    t->scoreSum = 0.0f;
    t->scoreFrames = 0;
}

static void print_all(band *b, track *t)
{
    while (t->printed < count_chars(t->text, t->len)) print_line(b, t);
}

/* dropped: the characters the engine has shifted out of the front of this channel's text so far. */
static void track_update(band *b, track *t, const char *text, int len, long dropped)
{
    int gone = (int)(dropped - t->dropped);
    if (!gone && len == t->len && !memcmp(text, t->text, (size_t)len)) return;
    t->dropped = dropped;
    t->printed -= gone;
    if (t->printed < 0) t->printed = 0;
    if (t->printed >= count_chars(t->text, t->len) - gone) t->started = b->frame;   /* new text */
    memcpy(t->text, text, (size_t)len + 1);
    t->len = len;
    t->chars = count_chars(text, len);
    t->changed = b->frame;
}

static track *find_track(const band *b, int engine, int id)
{
    int i;
    for (i = 0; i < b->nTracks; i++)
        if (b->tracks[i]->id == id && b->tracks[i]->engine == engine) return b->tracks[i];
    return NULL;
}

static track *new_track(band *b, int engine, int id, int bin)
{
    track *t = calloc(1, sizeof *t);
    if (!t) abort();
    t->engine = engine;
    t->id = id;
    t->serial = ++b->nextSerial;
    t->born = b->frame;
    t->bin = bin;
    t->hidden = bin < b->loBin || bin > b->hiBin;
    t->started = t->changed = b->frame;
    if (b->nTracks == b->capTracks) {
        b->capTracks = b->capTracks ? 2 * b->capTracks : 16;
        b->tracks = realloc(b->tracks, (size_t)b->capTracks * sizeof *b->tracks);
        if (!b->tracks) abort();
    }
    b->tracks[b->nTracks++] = t;
    return t;
}

static void poll_channels(band *b)
{
    char text[TEXT_CAP];
    int e, i;
    for (i = 0; i < b->nTracks; i++) b->tracks[i]->seen = 0;
    b->nChannels = 0;
    for (e = 0; e < b->nEngines; e++) {
        vail_api *api = b->eng[e].api;
        int n;
        if (!api) continue;
        n = vail_channel_count_all(api);
        for (i = 0; i < n; i++) {
            int hz, id, len = vail_channel_text(api, i, text, sizeof text, &hz, &id);
            int bin = b->eng[e].start + PITCH_TO_BIN(hz);
            track *t;
            if (b->nChannels == b->capChannels) {
                b->capChannels = b->capChannels ? 2 * b->capChannels : 32;
                b->channels = realloc(b->channels, (size_t)b->capChannels * sizeof *b->channels);
                if (!b->channels) abort();
            }
            b->channels[b->nChannels].engine = e;
            b->channels[b->nChannels].id = id;
            b->channels[b->nChannels].bin = bin;
            b->nChannels++;
            if (len <= 0) continue;                    /* still learning the sender's timing */
            t = find_track(b, e, id);
            if (!t) {
                t = new_track(b, e, id, bin);
                t->dropped = vail_channel_dropped(api, i);
            }
            t->bin = bin;
            t->seen = 1;
            vail_channel_stats(api, i, &t->snr, &t->wpm, &t->state);
            vail_channel_confidence(api, i, &t->score);
            track_update(b, t, text, len, vail_channel_dropped(api, i));
            if (t->printed < t->chars) {
                t->scoreSum += t->score;
                t->scoreFrames++;
            }
        }
    }
}

static float *history_frame(const band *b, long frame, int bin)
{
    return b->history + ((size_t)((frame / HISTORY_BLOCK) % HISTORY_BLOCKS) * (size_t)b->nBins + (size_t)bin)
                        * HISTORY_BLOCK + (size_t)(frame % HISTORY_BLOCK);
}

/* The power around a bin over the history, oldest first, and its peak. */
static float levels(const band *b, int bin, float *out)
{
    float peak = 0;
    long first = b->frame - HISTORY_FRAMES + 1;
    int t;
    if (bin < 1) bin = 1;
    if (bin > b->nBins - 2) bin = b->nBins - 2;
    for (t = 0; t < HISTORY_FRAMES; t++) {
        long f = first + t;
        float v = 0;
        if (f >= 1) {
            const float *p = history_frame(b, f, bin - 1);
            v = p[0];
            if (p[HISTORY_BLOCK] > v) v = p[HISTORY_BLOCK];
            if (p[2 * HISTORY_BLOCK] > v) v = p[2 * HISTORY_BLOCK];
        }
        out[t] = v;
        if (v > peak) peak = v;
    }
    return peak;
}

/* The levels of live channel c, made once per check. */
static const float *channel_levels(band *b, int c, float *peak)
{
    if (b->levelFrame[c] != b->frame) {
        b->peakCache[c] = levels(b, b->channels[c].bin, b->levelCache[c]);
        b->levelFrame[c] = b->frame;
    }
    *peak = b->peakCache[c];
    return b->levelCache[c];
}

static int cmp_float(const void *x, const void *y)
{
    float a = *(const float *)x, c = *(const float *)y;
    return (a > c) - (a < c);
}

/* A station keys whatever other stations are doing. What only carries energy while a stronger channel is
 * on, and does whenever that channel is on, is that channel's sidelobe, key click, harmonic, image or
 * intermodulation, or the same signal seen by the next engine. Both ways matter: a wide band has stronger
 * signals that are on most of the time, such as FT8, inside whose transmissions any station's keying falls.
 * Returns -1 for a shadow, 1 for a station, 0 if there is too little to go on. */
static int judge(band *b, const track *t)
{
    enum { MIN_ON_FRAMES = 12 };
    static float mine[HISTORY_FRAMES], sorted[HISTORY_FRAMES];
    float peak = levels(b, t->bin, mine), on;
    int c, k, onFrames = 0;
    memcpy(sorted, mine, sizeof sorted);
    qsort(sorted, HISTORY_FRAMES, sizeof(float), cmp_float);
    on = sorted[HISTORY_FRAMES / 2] * 8;                 /* well clear of this bin's noise */
    if (on < peak / 100) on = peak / 100;
    for (k = 0; k < HISTORY_FRAMES; k++) onFrames += mine[k] > on;
    if (onFrames < MIN_ON_FRAMES) return 0;
    for (c = 0; c < b->nChannels; c++) {
        const track *o;
        const float *other;
        float otherPeak;
        int both = 0, otherOn = 0;
        if (b->channels[c].id == t->id && b->channels[c].engine == t->engine) continue;
        o = find_track(b, b->channels[c].engine, b->channels[c].id);
        if (o && o->hidden) continue;
        other = channel_levels(b, c, &otherPeak);
        if (otherPeak < peak) continue;
        if (otherPeak == peak) {                         /* the same power: the older of the two stays */
            if (!o || o->born > t->born || (o->born == t->born && o->serial > t->serial)) continue;
        }
        for (k = 0; k < HISTORY_FRAMES; k++) {
            int isOn = other[k] > otherPeak / 32;
            otherOn += isOn;
            both += isOn && mine[k] > on;
        }
        if (otherOn < HISTORY_FRAMES * 9 / 10 && both >= onFrames * 9 / 10 && both >= otherOn * SHADOW_COVER) return -1;
    }
    return 1;
}

static void settle(band *b, int check)
{
    int i;
    if (check && b->nChannels > b->capCache) {
        b->capCache = b->nChannels + 16;
        b->levelCache = realloc(b->levelCache, (size_t)b->capCache * sizeof *b->levelCache);
        b->peakCache = realloc(b->peakCache, (size_t)b->capCache * sizeof *b->peakCache);
        b->levelFrame = realloc(b->levelFrame, (size_t)b->capCache * sizeof *b->levelFrame);
        if (!b->levelCache || !b->peakCache || !b->levelFrame) abort();
    }
    if (check)
        for (i = 0; i < b->nChannels; i++) b->levelFrame[i] = -1;
    for (i = b->nTracks - 1; i >= 0; i--) {
        track *t = b->tracks[i];
        if (!t->seen) {                                /* the channel retired, with its text */
            print_all(b, t);
            free(t);
            b->tracks[i] = b->tracks[--b->nTracks];
            continue;
        }
        if (!t->hidden && t->passed < CHECKS_TO_PASS && check) {
            int verdict = judge(b, t);
            if (verdict < 0) t->hidden = 1;
            else t->passed += verdict;
        }
        while (is_station(t) && count_chars(t->text, t->len) - REVISABLE_CHARS - t->printed >= LINE_CHARS)
            print_line(b, t);
        if (is_station(t) && b->frame - t->changed >= QUIET_FRAMES) print_all(b, t);
    }
}

static uint32_t next_random(band *b)                    /* xorshift32 */
{
    b->rng ^= b->rng << 13;
    b->rng ^= b->rng >> 17;
    b->rng ^= b->rng << 5;
    return b->rng;
}

/* A little noise, far below any receiver's own. Perfectly clean audio has no noise floor at all, and then
 * the engine reads the faintest residues of a signal's keying as more signals. */
static void add_dither(band *b, const int16_t *in, int16_t *out)
{
    int i;
    for (i = 0; i < VAIL_HOP_SAMPLES; i++) {
        int sum = 0, k, v;
        for (k = 0; k < 4; k++) sum += (int)(next_random(b) & 7) - 3;   /* the sum of four is near enough Gaussian */
        v = in[i] + sum;
        out[i] = (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
    }
}

static void feed_engine(void *ctx, int e)
{
    band *b = ctx;
    vail_api *api = b->eng[e].api;
    int f;
    if (!api) return;
    for (f = 0; f < b->batchFill; f++) API_Feed(api, b->batch + (size_t)f * (size_t)b->nBins + (size_t)b->eng[e].start);
}

/* Hands the spectra waiting in the batch to the engines, keeps them for judging, and takes what became of the text. */
static void run_batch(band *b)
{
    long first = b->frame + 1;
    int f, k, check;
    if (!b->batchFill) return;
    for (f = 0; f < b->batchFill; f++) {
        const float *p = b->batch + (size_t)f * (size_t)b->nBins;
        float *h = history_frame(b, first + f, 0);
        for (k = 0; k < b->nBins; k++) h[(size_t)k * HISTORY_BLOCK] = p[k];
    }
    pool_run(b->pool, b->nEngines, feed_engine, b);
    check = (first + b->batchFill - 1) / CHECK_FRAMES != (first - 1) / CHECK_FRAMES;
    b->frame += b->batchFill;
    b->batchFill = 0;
    poll_channels(b);
    settle(b, check);
}

void band_feed(band *b, const int16_t *samples)
{
    int16_t dithered[VAIL_HOP_SAMPLES];
    float *power = b->batch + (size_t)b->batchFill * (size_t)b->nBins;
    int k;
    add_dither(b, samples, dithered);
    vail_fe_process(b->fe, dithered);
    for (k = 0; k < AUDIO_SLICE_FIRST; k++) power[k] = 0.0f;
    for (k = AUDIO_SLICE_FIRST; k < AUDIO_BINS; k++) {
        double re = b->fe->work[2 * k], im = b->fe->work[2 * k + 1];
        double p = (re * re + im * im) * FE_POWER_SCALE;
        power[k] = isfinite(p) ? (float)p : 0.0f;
    }
    if (++b->batchFill == b->batchCap) run_batch(b);
}

/* Uniform noise of the given rms: cheap, and as good as Gaussian at a level this far below everything else. */
static float dither_sample(band *b)
{
    return (float)((int32_t)next_random(b)) * (IQ_DITHER * 1.7320508f / 2147483648.0f);
}

void band_feed_iq(band *b, const float *iq)
{
    int n = vail_iq_hop(b->iqfe), i;
    if (n > b->ditherCap) {
        b->ditherCap = n;
        b->dithered = realloc(b->dithered, (size_t)n * 2 * sizeof(float));
        if (!b->dithered) abort();
    }
    for (i = 0; i < 2 * n; i++) b->dithered[i] = (iq ? iq[i] : 0.0f) + dither_sample(b);
    memcpy(b->batch + (size_t)b->batchFill * (size_t)b->nBins, vail_iq_process(b->iqfe, b->dithered),
           (size_t)b->nBins * sizeof(float));
    if (++b->batchFill == b->batchCap) run_batch(b);
}

int band_hop(const band *b) { return b->iq ? vail_iq_hop(b->iqfe) : VAIL_HOP_SAMPLES; }

void band_finish(band *b)
{
    static const int16_t silence[VAIL_HOP_SAMPLES];
    int i;
    for (i = 0; i < DRAIN_FRAMES; i++) {
        if (b->iq) band_feed_iq(b, NULL);
        else band_feed(b, silence);
    }
    run_batch(b);
    for (i = 0; i < b->nTracks; i++) print_all(b, b->tracks[i]);
}

int band_signals(const band *b, band_signal *out, int max, int unprintedOnly)
{
    char tidy[TEXT_TIDY_SIZE(TEXT_CAP)];
    int i, n = 0;
    for (i = 0; i < b->nTracks && n < max; i++) {
        const track *t = b->tracks[i];
        const char *text;
        band_signal s;
        int j, from = 0, len;
        if (!is_station(t) || has_older_twin(b, t)) continue;
        if (!b->showAll && line_score(t) < MIN_SCORE) continue;
        if (unprintedOnly) {
            if (t->printed >= count_chars(t->text, t->len)) continue;
            from = offset_of_char(t->text, t->len, t->printed);
        }
        len = text_tidy(t->text + from, t->len - from, tidy);
        text = len < BAND_LIVE_TEXT ? tidy : tidy + len - (BAND_LIVE_TEXT - 1);
        s.hz = bin_hz(b, t->bin);
        s.snr = t->snr;
        s.wpm = t->wpm;
        s.score = line_score(t);
        s.decoding = t->state == API_STATE_DECODING || t->state == API_STATE_LOCKED_DECODING;
        memcpy(s.text, text, strlen(text) + 1);
        for (j = n++; j > 0 && out[j - 1].hz > s.hz; j--) out[j] = out[j - 1];
        out[j] = s;
    }
    return n;
}

long band_hidden_lines(const band *b) { return b->hiddenLines; }
long band_frame(const band *b) { return b->frame + b->batchFill; }
int  band_engines(const band *b) { return b->nEngines; }

const char *band_freq_text(const band *b, double hz, char out[BAND_FREQ_TEXT])
{
    if (b->iq) snprintf(out, BAND_FREQ_TEXT, "%*.2f", band_freq_width(b), hz / 1000.0);
    else snprintf(out, BAND_FREQ_TEXT, "%5d", (int)lrint(hz));
    return out;
}

int band_freq_width(const band *b)
{
    double top;
    char tmp[32];
    if (!b->iq) return 5;
    top = fabs(b->centerHz) + b->nBins * b->binHz / 2;   /* the widest a frequency here can be, with its sign */
    return snprintf(tmp, sizeof tmp, "%.2f", (b->centerHz ? top : -top) / 1000.0);
}

const char *band_freq_unit(const band *b) { return b->iq ? "kHz" : "Hz"; }

void band_range(const band *b, double *loHz, double *hiHz)
{
    *loHz = b->iq ? bin_hz(b, b->loBin) : b->shownLo;
    *hiHz = b->iq ? bin_hz(b, b->hiBin) : b->shownHi;
}

int band_is_iq(const band *b) { return b->iq; }

void band_free(band *b)
{
    int e, i;
    if (!b) return;
    for (i = 0; i < b->nTracks; i++) free(b->tracks[i]);
    free(b->tracks);
    free(b->channels);
    free(b->levelCache);
    free(b->peakCache);
    free(b->levelFrame);
    free(b->history);
    free(b->batch);
    free(b->dithered);
    for (e = 0; e < b->nEngines; e++) API_Free(b->eng[e].api);
    free(b->eng);
    pool_free(b->pool);
    vail_fe_free(b->fe);
    vail_iq_free(b->iqfe);
    free(b);
}
