/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Conformance checks from cleanroom/13-conformance.md, plus primitive cross-checks. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vail_internal.h"
#include "jbm.h"
#include "lng.h"

static int failures = 0, checks = 0;
#define CHECK(cond, ...) do { checks++; if (!(cond)) { failures++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)
#define NEAR(a, b, tol) (fabs((double)(a) - (double)(b)) <= (tol))

static int fe_peak_for_tone(double hz)
{
    vail_fe *fe = vail_fe_new();
    int16_t blk[FE_HOP_SAMPLES];
    const float *sp = NULL;
    long t = 0;
    int f, j, best = 0;
    for (f = 0; f < 20; f++) {
        int k;
        for (k = 0; k < FE_HOP_SAMPLES; k++, t++) blk[k] = (int16_t)lrint(10000 * sin(2 * M_PI * hz * t / 8000.0));
        sp = vail_fe_process(fe, blk);
    }
    for (j = 1; j < N_BINS; j++) if (sp[j] > sp[best]) best = j;
    for (j = 0; j < N_BINS; j++) CHECK(isfinite(sp[j]), "non-finite FE output");
    vail_fe_free(fe);
    return best;
}

static void test_fe(void)
{
    CHECK(fe_peak_for_tone(800) == 76, "800 Hz peak at %d, want 76", fe_peak_for_tone(800));
    CHECK(fe_peak_for_tone(1000) == 102, "1000 Hz peak at %d, want 102", fe_peak_for_tone(1000));
    CHECK(fe_peak_for_tone(600) == 51, "600 Hz peak at %d, want 51", fe_peak_for_tone(600));
}

static void test_primitives(void)
{
    int n, i, k;
    for (n = 1; n <= 12; n += 5) {
        RunExt mn, mx;
        BoxAvg ba;
        float hist[400];
        runext_init(&mn, n, 0);
        runext_init(&mx, n, 1);
        boxavg_init(&ba, n, 1);
        for (i = 0; i < 400; i++) {
            float v = (float)((i * 7919) % 97) - 40.0f, emn, emx, a, b, c;
            double sum = 0;
            hist[i] = v;
            a = runext_push(&mn, v); b = runext_push(&mx, v); c = boxavg_push(&ba, v);
            emn = emx = v;
            for (k = 0; k < n; k++) {
                float h = (i - k >= 0) ? hist[i - k] : hist[0];   /* warm-up value fills the window */
                if (h < emn) emn = h;
                if (h > emx) emx = h;
            }
            for (k = 0; k < n; k++) sum += (i - k >= 0) ? hist[i - k] : 0.0;
            CHECK(a == emn, "RUNMIN(%d) step %d: %g want %g", n, i, a, emn);
            CHECK(b == emx, "RUNMAX(%d) step %d: %g want %g", n, i, b, emx);
            CHECK(NEAR(c, sum / n, 1e-3), "BOXAVG(%d) step %d: %g want %g", n, i, c, sum / n);
        }
        runext_free(&mn); runext_free(&mx); boxavg_free(&ba);
    }
    {                                         /* filt_select: what a sort gives, with ties and any order */
        unsigned seed = 12345;
        int bad = 0;
        for (n = 1; n <= 45; n++)
            for (i = 0; i < 40; i++) {
                float v[45], sorted[45], w[45];
                int a, b;
                for (k = 0; k < n; k++) {
                    seed = seed * 1103515245u + 12345u;
                    v[k] = (float)((seed >> 16) % (unsigned)(i % 4 == 0 ? 3 : 1000)) * 0.25f;
                }
                memcpy(sorted, v, sizeof sorted);
                for (a = 1; a < n; a++)
                    for (b = a; b > 0 && sorted[b - 1] > sorted[b]; b--) { float t = sorted[b]; sorted[b] = sorted[b - 1]; sorted[b - 1] = t; }
                for (k = 0; k < n; k++) {
                    memcpy(w, v, sizeof w);
                    if (filt_select(w, n, k) != sorted[k]) bad++;
                }
            }
        CHECK(bad == 0, "filt_select differs from a sort %d times", bad);
    }
}

static void test_spm(void)
{
    Spm s;
    float sp[N_BINS];
    int i;
    for (i = 0; i < N_BINS; i++) sp[i] = 1.0f;
    sp[60] = 100.0f;
    spm_init(&s, 60);
    for (i = 0; i < 3000; i++) spm_process_frame(&s, sp, 1.0f);
    CHECK(NEAR(s.spmPeakAmp, 10.0, 1e-3), "spmPeakAmp %g want 10", s.spmPeakAmp);
    CHECK(NEAR(s.spmShoulder, 1.0, 1e-4), "spmShoulder %g want 1", s.spmShoulder);
    CHECK(NEAR(s.spmProminence, 9.0, 1e-3), "spmProminence %g want 9", s.spmProminence);
    spm_free(&s);
}

static void test_env(void)
{
    Env e;
    int i;
    env_init(&e);
    for (i = 0; i < 300; i++) env_apply(&e, 0.45f, 1.0f);
    CHECK(e.envCarrier == 0, "constant 0.45: carrier %d want 0", e.envCarrier);
    CHECK(e.envKeyProb == (float)ENV_KEY_INACTIVE, "inactive keyProb %g want 0.003", e.envKeyProb);
    for (i = 0; i < 300; i++) env_apply(&e, 0.55f, 1.0f);
    CHECK(e.envCarrier == 1, "constant 0.55: carrier %d want 1", e.envCarrier);
    CHECK(e.envKeyProb > 0.0f && e.envKeyProb < 1.0f, "active keyProb %g not in (0,1)", e.envKeyProb);
    for (i = 0; i < 300; i++) env_apply(&e, 0.45f, 1.0f);
    CHECK(e.envCarrier == 1, "falling to 0.45: carrier %d want 1 (hysteresis)", e.envCarrier);
    CHECK(e.envEnvelope >= 0.0f, "negative envelope");
    CHECK(e.envMeanLen <= ENV_SQ_MAX_LEN, "mean-square length over cap");
    env_free(&e);
    /* 13 §2.4 keying probability formula */
    CHECK(NEAR(0.5 * tanh(fmax(0.3, 2.0) - 1.0) + 0.5, 0.8808, 1e-4), "keyProb vector 1");
    CHECK(NEAR(0.5 * tanh(fmax(0.3, 0.2) - 1.0) + 0.5, 0.1978, 1e-4), "keyProb vector 2");
}

static void test_sta(void)
{
    Sta s;
    sta_init(&s);
    CHECK(NEAR(sta_speed(&s), 23.16, 0.01), "prior speed %g want 23.16", sta_speed(&s));
    CHECK((int)nearbyint(sta_speed(&s)) == 23, "prior WPM");
    {
        Element e; memset(&e, 0, sizeof e);
        e.durationSigned = 5; sta_classify(&s, &e); CHECK(e.kind == SEG_KIND_DOT, "5-frame mark kind %d", e.kind);
        e.durationSigned = 15; sta_classify(&s, &e); CHECK(e.kind == SEG_KIND_DASH, "15-frame mark kind %d", e.kind);
        e.durationSigned = -4; sta_classify(&s, &e); CHECK(e.kind == SEG_KIND_GAP_SHORT, "4-frame gap kind %d", e.kind);
        e.durationSigned = -15; sta_classify(&s, &e); CHECK(e.kind == SEG_KIND_GAP_MED, "15-frame gap kind %d", e.kind);
        e.durationSigned = -40; sta_classify(&s, &e); CHECK(e.kind == SEG_KIND_GAP_LONG, "40-frame gap kind %d", e.kind);
    }
    sta_free(&s);
}

static void feed_pattern(Chr *c, const char *pat, int *t, int finalKind)
{
    Element e[64];
    int n = 0;
    for (; *pat; pat++) {
        memset(&e[n], 0, sizeof e[n]);
        e[n].durationSigned = *pat == '.' ? 5 : 15;
        e[n].kind = *pat == '.' ? SEG_KIND_DOT : SEG_KIND_DASH;
        *t += e[n].durationSigned; e[n].elementRef = *t; n++;
        memset(&e[n], 0, sizeof e[n]);
        e[n].durationSigned = pat[1] ? -5 : -15;
        e[n].kind = pat[1] ? SEG_KIND_GAP_SHORT : finalKind;
        e[n].scores[3] = 0.5f; e[n].scores[4] = 0.5f;
        *t += 5; e[n].elementRef = *t; n++;
    }
    chr_add_elements(c, e, n, 0);
}

static void decode_str(const char *pat, char *out)
{
    Chr c;
    int t = 0, i;
    chr_init(&c);
    feed_pattern(&c, pat, &t, SEG_KIND_GAP_MED);
    for (i = 0; i < c.charCount; i++) out[i] = (char)c.chars[i].charCode;
    out[c.charCount] = 0;
    chr_free(&c);
}

static void test_chr(void)
{
    static const char *vec[][2] = { { ".-", "A" }, { "-...", "B" }, { ".....", "5" }, { "-----", "0" },
                                    { ".-.-.", "ar" }, { "-.-.--.-", "cq" }, { "...---", "2" } };
    char out[64];
    size_t i;
    for (i = 0; i < sizeof vec / sizeof vec[0]; i++) {
        decode_str(vec[i][0], out);
        CHECK(!strcmp(out, vec[i][1]), "pattern %s -> '%s' want '%s'", vec[i][0], out, vec[i][1]);
    }
    decode_str("............", out);
    CHECK(strlen(out) >= 1, "unknown pattern produced no character");
    {   /* elementOrdinal is non-decreasing; multi-character entries offset linearly */
        Chr c; int t = 0;
        chr_init(&c);
        feed_pattern(&c, ".-.-.", &t, SEG_KIND_GAP_MED);
        CHECK(c.charCount == 2 && c.chars[1].elementOrdinal == c.chars[0].elementOrdinal + 1, "ordinal offset");
        chr_free(&c);
    }
}

static void test_msg(void)
{
    Msg *m = malloc(sizeof *m);
    Char c;
    int i;
    msg_init(m);
    memset(&c, 0, sizeof c);
    for (i = 0; i < 500; i++) { c.charCode = 'A' + i % 26; c.elementOrdinal = i; msg_merge_chars(m, &c, 1); }
    CHECK(m->count == 500, "count %d want 500", m->count);
    CHECK(m->dropped == 0, "dropped %ld before any overflow", m->dropped);
    c.elementOrdinal = 1000; msg_merge_chars(m, &c, 1);
    CHECK(m->count == 376, "after overflow count %d want 376", m->count);
    CHECK(m->chars[0].elementOrdinal == 125, "oldest 125 dropped (first ordinal %d)", m->chars[0].elementOrdinal);
    CHECK(m->dropped == 125, "dropped %ld after one overflow, want 125", m->dropped);
    /* a re-sent identical tail is kept once */
    {
        int before = m->count;
        msg_merge_chars(m, &c, 1);
        CHECK(m->count == before && m->newTailCount == 0, "duplicate ordinal appended twice");
    }
    /* the count keeps adding up over later overflows, and a duplicate does not move it */
    for (i = 1001; m->dropped == 125; i++) { c.elementOrdinal = i; msg_merge_chars(m, &c, 1); }
    CHECK(m->dropped == 250 && m->count == 376, "second overflow: dropped %ld count %d", m->dropped, m->count);
    free(m);
}

static void test_api(void)
{
    vail_api *h = API_New();
    float sp[N_BINS];
    int i;
    CHECK(!strcmp(vail_version(), VAIL_VERSION), "vail_version() gives %s, the header says %s", vail_version(), VAIL_VERSION);
    for (i = 0; i < N_BINS; i++) sp[i] = 0.0f;
    sp[3] = NAN; sp[4] = INFINITY;
    CHECK(API_Feed(h, sp) == API_STATE_NONE, "state with no channel");
    CHECK(sp[3] == 0.0f && sp[4] == 0.0f, "non-finite input not zeroed");
    CHECK(API_Pitch(h) == -1 && API_Snr(h) == -1 && API_Wpm(h) == -1 && API_ChannelCount(h) == -1, "sentinels");
    API_PitchLock(h, 800);
    CHECK(API_Pitch(h) == 802, "pin 800 Hz -> pitch %d want 802", API_Pitch(h));
    API_PitchLock(h, 800);                          /* toggle: unlock */
    CHECK(API_State(h) == API_STATE_PAUSE, "unlocked state %d", API_State(h));
    API_Free(h);

    h = API_New(); API_PitchLock(h, 100);
    CHECK(API_Pitch(h) == 278, "pin 100 Hz -> %d want 278", API_Pitch(h));
    CHECK(API_State(h) == API_STATE_LOCKED_PAUSE, "locked state %d", API_State(h));
    API_Free(h);
    h = API_New(); API_PitchLock(h, 3000);
    CHECK(API_Pitch(h) == 1114, "pin 3000 Hz -> %d want 1114", API_Pitch(h));
    API_Free(h);
    {
        static const double xs[] = { 1, 10, 100, 0.5 };
        static const int want[] = { -10, 0, 10, -10 };
        for (i = 0; i < 4; i++) {
            h = API_New(); API_PitchLock(h, 700);
            ((Bcm *)h)->currentChannel->pipeline->env.envMeanSquare = (float)xs[i];   /* Bcm is the first member */
            CHECK(API_Snr(h) == want[i], "SNR(x=%g) = %d want %d", xs[i], API_Snr(h), want[i]);
            CHECK(API_Wpm(h) == 23, "prior WPM %d", API_Wpm(h));
            API_Free(h);
        }
    }
}

/* ---- weak-signal extensions (not in 13-conformance): likelihood ENV, SPD, CVD */

static unsigned long long trng = 0x9E3779B97F4A7C15ULL;
static double t_urand(void) { trng ^= trng << 13; trng ^= trng >> 7; trng ^= trng << 17; return ((trng >> 11) + 0.5) * (1.0 / 9007199254740992.0); }
static double t_exp(void) { return -log(t_urand()); }

static void test_lik(void)
{
    double s;
    /* the LLR rises with the power, is negative at the noise mean and positive at the key-down mean */
    for (s = 0.5; s < 200.0; s *= 2.0) {
        CHECK(lik_llr(1.0, s) < 0.0, "llr(noise mean, s=%g) %g not < 0", s, lik_llr(1.0, s));
        CHECK(lik_llr(1.0 + s, s) > 0.0, "llr(key-down mean, s=%g) %g not > 0", s, lik_llr(1.0 + s, s));
        CHECK(lik_llr(2.0, s) > lik_llr(1.0, s), "llr not increasing (s=%g)", s);
    }
    CHECK(NEAR(lik_llr(0.0, 3.0), -3.0, 1e-9), "llr(0, s) = -s");
    {   /* flat spectrum: both side levels are the level itself */
        float sp[N_BINS], l, r, b;
        int i;
        for (i = 0; i < N_BINS; i++) sp[i] = 2.0f;
        spm_noise_sides(sp, 60, &l, &r, &b);
        CHECK(NEAR(l, 2.0, 1e-6) && NEAR(r, 2.0, 1e-6), "side levels %g %g want 2", l, r);
        spm_noise_sides(sp, 2, &l, &r, &b);          /* near the edge one side copies the other */
        CHECK(NEAR(l, 2.0, 1e-6) && NEAR(r, 2.0, 1e-6), "edge side levels %g %g want 2", l, r);
    }
    {   /* exponential noise: no carrier; a keyed tone 13 dB above it: carrier, and the key-down frames
         * (36 frames earlier) carry positive log-odds, the key-up frames negative */
        Env e;
        float sp[N_BINS], l, r, b;
        int f, i, c = 60, pos = 0, neg = 0, onFrames = 0, offFrames = 0, carrier = 0;
        env_init(&e);
        for (f = 0; f < 1200; f++) {
            int key = f >= 600 && (f / 8) % 2 == 0;       /* 8 frames on, 8 off */
            for (i = 0; i < N_BINS; i++) sp[i] = (float)t_exp();
            if (key) sp[c] = (float)(t_exp() + 20.0);
            spm_noise_sides(sp, c, &l, &r, &b);
            {
                float beside[2 * LIK_PEAK_SPAN];
                int k, n = 0;
                for (k = -LIK_PEAK_SPAN; k <= LIK_PEAK_SPAN; k++) if (k) beside[n++] = sp[c + k];
                env_apply_lik(&e, sp[c], beside, l, r, b, 1e-10f);
            }
            if (f == 599) CHECK(!e.envCarrier, "carrier on in noise (SNR estimate %g)", e.envSnr);
            if (f >= 800) {
                int was = ((f - LIK_DELAY) / 8) % 2 == 0, mid = (f - LIK_DELAY) % 8;
                carrier += e.envCarrier;
                if (mid >= 2 && mid <= 5) {
                    if (was) { onFrames++; pos += e.envObs.keyLogOdds > 0.0f; }
                    else { offFrames++; neg += e.envObs.keyLogOdds < 0.0f; }
                }
            }
        }
        CHECK(carrier == 400, "carrier on %d of 400 keyed frames", carrier);
        CHECK(pos >= onFrames * 95 / 100, "key-down frames with positive log-odds: %d of %d", pos, onFrames);
        CHECK(neg >= offFrames * 95 / 100, "key-up frames with negative log-odds: %d of %d", neg, offFrames);
        CHECK(e.envSnr > 12.0f && e.envSnr < 26.0f, "SNR estimate %g want about 20", e.envSnr);
        env_free(&e);
    }
}

/* frames of clean keying of text at wpm, as SEG input; returns the frame count */
static int keyed_obs(const char *text, double wpm, SegObs *o, int max)
{
    double u = 112.94 / wpm, t = 0.0;
    int n = 0, k;
    const char *p;
    for (p = text; *p; p++) {
        const char *code = NULL;
        if (*p == ' ') { t += 4.0 * u; continue; }
        for (k = 0; k < chr_table_size(); k++)
            if (chr_table_out(k)[0] == *p && !chr_table_out(k)[1]) { code = chr_table_pattern(k); break; }
        for (; code && *code; code++) {
            double on = (*code == '.' ? 1.0 : 3.0) * u;
            int a = (int)(t + 0.5), b = (int)(t + on + 0.5), g = (int)(t + on + u + 0.5);
            for (; n < a && n < max; n++) { o[n].keyLogOdds = -8.0f; o[n].riseLogOdds = -8.0f; o[n].fallLogOdds = 0.0f; }
            for (; n < b && n < max; n++) { o[n].keyLogOdds = 8.0f; o[n].riseLogOdds = 8.0f; o[n].fallLogOdds = 0.0f; }
            for (; n < g && n < max; n++) { o[n].keyLogOdds = -8.0f; o[n].riseLogOdds = -8.0f; o[n].fallLogOdds = 0.0f; }
            t += on + u;
        }
        t += 2.0 * u;
    }
    for (k = 0; k < 300 && n < max; k++, n++) { o[n].keyLogOdds = -8.0f; o[n].riseLogOdds = -8.0f; o[n].fallLogOdds = 0.0f; }
    return n;
}

/* decodes o[0..n) with CVD into got and conf (room for 64), returns the number of characters, or -1 if a lowSnr disagrees
 * with its confidence */
static int cvd_decode_conf(Cvd *v, const Sta *sta, const SegObs *o, int n, char *got, float *conf)
{
    int i, j, m = 0;
    cvd_init(v);
    cvd_set_model(v, sta);
    for (i = 0; i < n; i++) {
        cvd_update(v, &o[i]);
        cvd_commit(v, i == n - 1, sta);
        for (j = 0; j < v->outCount && m < 62; j++, m++) {
            got[m] = (char)v->out[j].charCode;
            conf[m] = v->out[j].confidence;
            if (v->out[j].lowSnr != (v->out[j].confidence < CVD_CONF_DOUBT)) { got[m + 1] = 0; return -1; }
        }
    }
    got[m] = 0;
    return m;
}

/* CVD_TUNE_CONF: blurring the one-unit gap inside the first A of PARIS (key-down log-odds a little above 0) leaves A
 * against one long mark to the timing alone; that character's confidence drops (7.3 -> 5.1 nats), and the others'
 * stay above CVD_CONF_DOUBT. Filled in further, the gap reads as one mark (T), whose confidence drops too (3.7). */
static void test_cvd_conf(void)
{
    static SegObs o[4000], blur[4000];
    static const float level[2] = { 0.3f, 1.5f };
    Cvd *v = malloc(sizeof *v);
    Sta sta;
    double wpm = 20.0, u = 1200.0 / wpm / 10.625;
    int n = keyed_obs("PARIS PARIS", wpm, o, 4000), i, k, a, b, m0, m, l;
    float c0[64], c[64], lo;
    char t0[64], t[64];
    sta_init(&sta);
    for (i = 0; i < 5; i++) sta.means[i] = (float)log(112.94 / wpm * (i == 1 || i == 3 ? 3.0 : (i == 4 ? 7.0 : 1.0)));
    m0 = cvd_decode_conf(v, &sta, o, n, t0, c0);
    CHECK(m0 == 10 && !strcmp(t0, "PARISPARIS"), "CVD decoded clean '%s'", t0);
    /* P is .--. : 11 units and a letter gap of 3; the A's element gap starts 1 unit after it */
    for (k = 0; k < n && o[k].keyLogOdds < 0.0f; k++) {}
    a = (int)(k + 15.0 * u + 0.5);
    b = (int)(k + 16.0 * u + 0.5);
    for (l = 0; l < 2; l++) {
        memcpy(blur, o, (size_t)n * sizeof *o);
        for (i = a; i < b; i++) { blur[i].keyLogOdds = level[l]; blur[i].riseLogOdds = level[l]; blur[i].fallLogOdds = 0.0f; }
        m = cvd_decode_conf(v, &sta, blur, n, t, c);
        CHECK(m == 10 && t[1] == (l ? 'T' : 'A'), "CVD decoded blurred (%g) '%s'", level[l], t);
        if (m != 10 || m0 != 10) continue;
        CHECK(c[1] < c0[1] - 1.0f, "CVD confidence %g of the blurred character (%g), clean %g", c[1], level[l], c0[1]);
        for (i = 3, lo = CHAR_CONF_MAX; i < m; i++) if (c[i] < lo) lo = c[i];
        CHECK(lo >= CVD_CONF_DOUBT, "CVD confidence %g after the blurred character (%g)", lo, level[l]);
    }
    sta_free(&sta);
    free(v);
}

static void test_cvd(void)
{
    static SegObs o[4000];
    static const char *texts[] = { "PARIS PARIS", "CQ DE K1ABC", "5NN TU 73" };
    Cvd *v = malloc(sizeof *v);
    Spd *p = malloc(sizeof *p);
    Sta sta;
    size_t ti;
    for (ti = 0; ti < sizeof texts / sizeof texts[0]; ti++) {
        double wpm = 18.0 + 6.0 * ti;
        char got[64], want[64];
        float conf[64], lo = CHAR_CONF_MAX;
        int n = keyed_obs(texts[ti], wpm, o, 4000), i, m, kb;
        const char *q;
        sta_init(&sta);
        for (i = 0; i < 5; i++) sta.means[i] = (float)log(112.94 / wpm * (i == 1 || i == 3 ? 3.0 : (i == 4 ? 7.0 : 1.0)));
        m = cvd_decode_conf(v, &sta, o, n, got, conf);
        CHECK(m >= 0, "CVD lowSnr disagrees with confidence in '%s'", got);
        for (i = 0; i < m; i++) if (conf[i] < lo) lo = conf[i];
        for (q = texts[ti], m = 0; *q; q++) if (*q != ' ') want[m++] = *q;
        want[m] = 0;
        CHECK(!strcmp(got, want), "CVD decoded '%s' want '%s'", got, want);
        CHECK(lo >= CVD_CONF_DOUBT, "CVD confidence %g on clean keying of '%s'", lo, texts[ti]);
        spd_init(p);
        for (i = 0; i < n; i++) spd_update(p, &o[i]);
        kb = spd_best(p);
        CHECK(fabs(log(p->wpm[kb] / wpm)) < 0.12, "SPD best %g WPM want %g", p->wpm[kb], wpm);
        sta_free(&sta);
    }
    free(v);
    free(p);
}

/* I/Q front end: the same spectrum as FE for real input at 8000 Hz; the right FFT at mixed-radix sizes; at 96000 Hz the
 * levels of a tone and of noise of FE; frames that keep time at fractional hops; and an engine that decodes from a slice. */
static uint64_t iq_rng = 88172645463325252ULL;
static double iq_uniform(void)
{
    iq_rng ^= iq_rng << 13; iq_rng ^= iq_rng >> 7; iq_rng ^= iq_rng << 17;
    return (double)(iq_rng >> 11) * (1.0 / 9007199254740992.0);
}
static double iq_gauss(void) { return sqrt(-2.0 * log(iq_uniform() + 1e-300)) * cos(6.283185307179586 * iq_uniform()); }

static void test_iq(void)
{
    {   /* 8000 Hz, Q = 0: FE's spectrum */
        vail_fe *fe = vail_fe_new();
        vail_iq *q = vail_iq_new(8000);
        int16_t s[VAIL_HOP_SAMPLES];
        float z[2 * VAIL_HOP_SAMPLES];
        double worst = 0;
        int f, i;
        CHECK(vail_iq_bins(q) == 1024 && vail_iq_hop(q) == 85 && NEAR(vail_iq_bin_hz(q), 7.8125, 1e-12),
              "8000 Hz: %d bins, hop %d", vail_iq_bins(q), vail_iq_hop(q));
        for (f = 0; f < 40; f++) {
            const float *a, *b;
            for (i = 0; i < VAIL_HOP_SAMPLES; i++) {
                double t = (f * VAIL_HOP_SAMPLES + i) / 8000.0;
                s[i] = (int16_t)lrint(3000 * sin(6.283185307179586 * 650 * t) + 1500 * iq_gauss());
                z[2 * i] = s[i] / 32768.0f;
                z[2 * i + 1] = 0.0f;
            }
            a = vail_fe_process(fe, s);
            b = vail_iq_process(q, z);
            if (f >= 12)
                for (i = 0; i < N_BINS; i++) {
                    double d = fabs(a[i] - b[512 + FE_BIN_FIRST + i]) / (a[i] + 1e-12);
                    if (d > worst) worst = d;
                }
        }
        CHECK(worst < 1e-4, "8000 Hz I/Q differs from FE by %g", worst);
        vail_fe_free(fe);
        vail_iq_free(q);
    }
    {   /* 9375 Hz: 1200 points (4 x 4 x 3 x 5 x 5) against a direct DFT of the same windowed samples */
        vail_iq *q = vail_iq_new(9375);
        int n = vail_iq_bins(q), c = n / 2, i, k, tot = 0;
        float *z = malloc(sizeof(float) * 2 * 4000);
        const float *p = NULL;
        double worst = 0, ref = 0;
        CHECK(n == 1200 && vail_iq_hop(q) == 99, "9375 Hz: %d bins, first hop %d", n, vail_iq_hop(q));   /* 99.609375 */
        for (i = 0; i < 2 * 4000; i++) z[i] = (float)iq_gauss();
        while (tot + vail_iq_hop(q) <= 3000) { int h = vail_iq_hop(q); p = vail_iq_process(q, z + 2 * tot); tot += h; }
        /* every 7th bin's power against a direct DFT of the last n samples, windowed as FE windows */
        for (k = 0; k < n; k += 7) {
            double re = 0, im = 0, pw, cutoff = FE_WINDOW_CUTOFF * 8000.0 / 9375.0, wsum = 0, fesum = 0;
            int bin = k - c;
            for (i = 0; i < FE_FFT_SIZE; i++) {
                double x = 6.283185307179586 * i / FE_FFT_SIZE, d = 6.283185307179586 * FE_WINDOW_CUTOFF * (i - 512);
                fesum += (0.42 - 0.5 * cos(x) + 0.08 * cos(2 * x)) * (d == 0 ? 1 : sin(d) / d);
            }
            for (i = 0; i < n; i++) {
                double u = (double)(i - c) / n, d = 6.283185307179586 * cutoff * (i - c);
                double w = (0.42 + 0.5 * cos(6.283185307179586 * u) + 0.08 * cos(12.566370614359172 * u)) * (d == 0 ? 1 : sin(d) / d);
                if (i == 0) w = 0;
                wsum += w;
            }
            for (i = 0; i < n; i++) {
                double u = (double)(i - c) / n, d = 6.283185307179586 * cutoff * (i - c), ph = -6.283185307179586 * bin * i / n;
                double w = (0.42 + 0.5 * cos(6.283185307179586 * u) + 0.08 * cos(12.566370614359172 * u)) * (d == 0 ? 1 : sin(d) / d);
                double zr = z[2 * (tot - n + i)], zi = z[2 * (tot - n + i) + 1];
                if (i == 0) w = 0;
                w *= fesum / wsum;
                re += w * (zr * cos(ph) - zi * sin(ph));
                im += w * (zr * sin(ph) + zi * cos(ph));
            }
            pw = (re * re + im * im) * FE_POWER_SCALE;
            ref += pw;
            if (fabs(pw - p[k]) > worst) worst = fabs(pw - p[k]);
        }
        CHECK(worst < 1e-4 * ref / (n / 7), "9375 Hz FFT differs from the DFT by %g (mean power %g)", worst, ref / (n / 7));
        free(z);
        vail_iq_free(q);
    }
    {   /* 96000 Hz: a tone of amplitude a in I + jQ has FE's power for a real tone of 2a; noise of one density, one level */
        vail_fe *fe = vail_fe_new();
        vail_iq *q = vail_iq_new(96000);
        int n = vail_iq_bins(q), c = n / 2, f, i, tot = 0;
        double a = 0.05, n0 = 1e-9, sigFE = 0, sigIQ = 0, noiseFE = 0, noiseIQ = 0;
        float *z = malloc(sizeof(float) * 2 * 1100);
        int16_t s[VAIL_HOP_SAMPLES];
        CHECK(n == 12288 && vail_iq_hop(q) == 1020, "96000 Hz: %d bins, hop %d", n, vail_iq_hop(q));
        for (f = 0; f < 300; f++) {
            const float *A, *B;
            int h = vail_iq_hop(q);
            for (i = 0; i < VAIL_HOP_SAMPLES; i++) {
                double t = (f * VAIL_HOP_SAMPLES + i) / 8000.0;
                s[i] = (int16_t)lrint(32768 * (2 * a * cos(6.283185307179586 * 703.125 * t) + sqrt(n0 * 8000) * iq_gauss()));
            }
            for (i = 0; i < h; i++) {
                double t = (tot + i) / 96000.0, sd = sqrt(n0 * 96000 / 2);
                z[2 * i] = (float)(a * cos(6.283185307179586 * 703.125 * t) + sd * iq_gauss());
                z[2 * i + 1] = (float)(a * sin(6.283185307179586 * 703.125 * t) + sd * iq_gauss());
            }
            tot += h;
            A = vail_fe_process(fe, s);
            B = vail_iq_process(q, z);
            if (f < 20) continue;
            sigFE += A[90 - FE_BIN_FIRST];
            sigIQ += B[c + 90];
            for (i = 0; i < 40; i++) { noiseFE += A[10 + i]; noiseIQ += B[c + 300 + i]; }
        }
        CHECK(fabs(10 * log10(sigIQ / sigFE)) < 0.05, "96000 Hz tone %.3f dB from FE", 10 * log10(sigIQ / sigFE));
        CHECK(fabs(10 * log10(noiseIQ / noiseFE)) < 0.3, "96000 Hz noise %.3f dB from FE", 10 * log10(noiseIQ / noiseFE));
        free(z);
        vail_fe_free(fe);
        vail_iq_free(q);
    }
    {   /* fractional hops keep time; sizes that are not 2-3-5 smooth fall back to the nearest that is; too slow a rate */
        vail_iq *q = vail_iq_new(100000), *r = vail_iq_new(44100);
        float *z = calloc(2 * 1100, sizeof(float));
        long total = 0;
        int f;
        for (f = 0; f < 16; f++) { total += vail_iq_hop(q); vail_iq_process(q, z); }
        CHECK(vail_iq_bins(q) == 12800 && total == 17000, "100000 Hz: %d bins, 16 hops %ld want 17000", vail_iq_bins(q), total);
        CHECK(vail_iq_bins(r) == 5625 && NEAR(vail_iq_bin_hz(r), 7.84, 1e-9), "44100 Hz: %d bins of %g Hz",
              vail_iq_bins(r), vail_iq_bin_hz(r));
        CHECK(vail_iq_new(7999) == NULL, "7999 Hz accepted");
        free(z);
        vail_iq_free(q);
        vail_iq_free(r);
    }
    {   /* an engine on a slice of a 96 kHz span copies a station 12 kHz above the centre */
        static const char *code[] = { "-.-.", "--.-", "", "-..", ".", "", "-.-", ".----", ".-", "-...", "-.-.", "", "-.-",
                                      ".----", ".-", "-...", "-.-.", "", "-.-", ".----", ".-", "-...", "-.-.", "", "-.-" };
        vail_iq *q = vail_iq_new(96000);
        vail_api *h = API_New();
        int c = vail_iq_bins(q) / 2, start = c + (int)(12000 / 7.8125) - 64, f, i, k, tot = 0;
        double dot = 1.2 / 22, t0 = 1.0;
        char text[512];
        float *z = malloc(sizeof(float) * 2 * 1100), spec[N_BINS];
        /* key-down intervals: "CQ DE K1ABC K1ABC K1ABC K" three times */
        double on[2048][2];
        int non = 0, rep;
        double t = t0;
        for (rep = 0; rep < 3; rep++) {
            for (k = 0; k < (int)(sizeof code / sizeof code[0]); k++) {
                const char *e = code[k];
                if (!*e) { t += 4 * dot; continue; }
                for (; *e; e++) {
                    double len = (*e == '-' ? 3 : 1) * dot;
                    on[non][0] = t; on[non][1] = t + len; non++;
                    t += len + dot;
                }
                t += 2 * dot;
            }
            t += 7 * dot;
        }
        for (f = 0; f < (int)((t + 2.5) / 0.010625); f++) {
            int hop = vail_iq_hop(q), j = 0;
            for (i = 0; i < hop; i++) {
                double ts = (tot + i) / 96000.0, env = 0;
                while (j < non && on[j][1] < ts - 0.01) j++;
                for (k = j; k < non && on[k][0] < ts + 0.01; k++) {
                    double rise = 0.004, x0 = (ts - on[k][0]) / rise, x1 = (on[k][1] - ts) / rise, v;
                    v = x0 < 0 ? 0 : x0 > 1 ? 1 : 0.5 - 0.5 * cos(3.141592653589793 * x0);
                    v *= x1 < 0 ? 0 : x1 > 1 ? 1 : 0.5 - 0.5 * cos(3.141592653589793 * x1);
                    if (v > env) env = v;
                }
                z[2 * i] = (float)(0.01 * env * cos(6.283185307179586 * 12003 * ts) + 0.003 * iq_gauss());
                z[2 * i + 1] = (float)(0.01 * env * sin(6.283185307179586 * 12003 * ts) + 0.003 * iq_gauss());
            }
            tot += hop;
            memcpy(spec, vail_iq_process(q, z) + start, sizeof spec);
            API_Feed(h, spec);
        }
        text[0] = 0;
        for (k = 0; k < vail_channel_count_all(h); k++) {
            char one[256];
            int hz, id;
            if (vail_channel_text(h, k, one, sizeof one, &hz, &id) > 0 && strlen(text) + strlen(one) + 2 < sizeof text) {
                strcat(text, one);
                strcat(text, "|");
            }
        }
        CHECK(strstr(text, "K1ABC K1ABC") != NULL, "I/Q slice decoded '%s'", text);
        free(z);
        API_Free(h);
        vail_iq_free(q);
    }
}

/* 8 kHz audio of text keyed at wpm on a tone of hz, with 1 s of noise before and 3 s after; returns the sample count */
static long keyed_audio(const char *text, double wpm, double hz, int16_t *out, long max)
{
    double u = 1.2 / wpm, t = 1.0, end;
    long n = 0, i;
    const char *p;
    static double on[512], off[512];
    int nk = 0, k;
    for (p = text; *p; p++) {
        const char *code = NULL;
        if (*p == ' ') { t += 4.0 * u; continue; }
        for (k = 0; k < chr_table_size(); k++)
            if (chr_table_out(k)[0] == *p && !chr_table_out(k)[1]) { code = chr_table_pattern(k); break; }
        for (; code && *code && nk < 512; code++) {
            on[nk] = t; t += (*code == '.' ? 1.0 : 3.0) * u; off[nk++] = t; t += u;
        }
        t += 2.0 * u;
    }
    end = t + 3.0;
    for (i = 0, k = 0; i < max && i < (long)(end * 8000.0); i++, n++) {
        double s = i / 8000.0, a = 0.0;
        while (k < nk && off[k] < s) k++;
        if (k < nk && s >= on[k]) a = 6000.0;
        out[i] = (int16_t)lrint(a * sin(2.0 * M_PI * hz * s) + 600.0 * (t_urand() - 0.5));
    }
    return n;
}

/* every channel's id and text, as "id:text|..." */
static void all_text(const vail_api *h, char *out, int cap)
{
    char text[4096];
    int c, n = 0;
    out[0] = 0;
    for (c = 0; c < vail_channel_count_all(h); c++) {
        int id, len = vail_channel_text(h, c, text, sizeof text, NULL, &id);
        if (len > 0 && n + len + 16 < cap) n += sprintf(out + n, "%d:%s|", id, text);
    }
}

static void feed(vail_fe *fe, vail_api *h, const int16_t *s, long n, long frame)
{
    float spec[N_BINS];
    if ((frame + 1) * FE_HOP_SAMPLES > n) return;
    memcpy(spec, vail_fe_process(fe, s + frame * FE_HOP_SAMPLES), sizeof spec);
    API_Feed(h, spec);
}

/* Instances share nothing that changes (vail.h on threads): two fed frame by frame in turn, created in the other order,
 * give each the text and channel ids it gives alone. */
static void test_instances(void)
{
    static int16_t a[8000 * 40], b[8000 * 40];
    static char alone[2][8192], both[2][8192];
    long na = keyed_audio("CQ DE K1ABC K", 22.0, 700.0, a, 8000 * 40), nb = keyed_audio("TEST DE G4XYZ", 26.0, 950.0, b, 8000 * 40);
    long f, frames = (na > nb ? na : nb) / FE_HOP_SAMPLES;
    int i;
    for (i = 0; i < 2; i++) {
        vail_fe *fe = vail_fe_new();
        vail_api *h = API_New();
        for (f = 0; f < frames; f++) feed(fe, h, i ? b : a, i ? nb : na, f);
        all_text(h, alone[i], sizeof alone[i]);
        API_Free(h);
        vail_fe_free(fe);
    }
    {
        vail_fe *feB = vail_fe_new(), *feA = vail_fe_new();
        vail_api *hB = API_New(), *hA = API_New();
        for (f = 0; f < frames; f++) { feed(feA, hA, a, na, f); feed(feB, hB, b, nb, f); }
        all_text(hA, both[0], sizeof both[0]);
        all_text(hB, both[1], sizeof both[1]);
        API_Free(hA); API_Free(hB);
        vail_fe_free(feA); vail_fe_free(feB);
    }
    CHECK(strstr(alone[0], "K1ABC") && strstr(alone[1], "G4XYZ"), "decoded alone: '%s' and '%s'", alone[0], alone[1]);
    CHECK(!strncmp(alone[0], "1:", 2) && !strncmp(alone[1], "1:", 2), "channel ids not counted per instance: '%s' '%s'",
          alone[0], alone[1]);
    for (i = 0; i < 2; i++)
        CHECK(!strcmp(alone[i], both[i]), "instance %d alone '%s', beside another '%s'", i, alone[i], both[i]);
}

/* WRD reads a callsign as one, and DE as a prosign word */
static void test_wrd(void)
{
    static const char *text = "CQ CQ DE K1ABC K1ABC K";
    Wrd *w = malloc(sizeof *w);
    Char ch[32];
    int n = 0, i;
    const char *p;
    for (p = text; *p; p++) {
        if (*p == ' ') { ch[n - 1].wordSpaceProb = 0.99f; continue; }
        memset(&ch[n], 0, sizeof ch[n]);
        ch[n].charCode = (uint8_t)*p;
        ch[n].elementOrdinal = 10 * (n + 1);
        ch[n].wordSpaceProb = 0.001f;
        n++;
    }
    wrd_init(w);
    wrd_reset_batch(w);
    wrd_process_chars(w, ch, n, 1);
    for (i = 6; i <= 15; i++) CHECK(ch[i].wordType == WT_CALL, "K1ABC character %d is class %d", i, ch[i].wordType);
    CHECK(ch[4].wordType == WT_PROSIGN && ch[5].wordType == WT_PROSIGN, "DE is class %d", ch[4].wordType);
    CHECK(ch[10].wordEnd != WE_NONE && ch[9].wordEnd == WE_NONE, "word ends in K1ABC");
    wrd_free(w);
    free(w);
}

/* vail_channel_chars matches vail_channel_text byte for byte, with each word's class and each character's confidence */
static void test_chars(void)
{
    static const char *words[] = { "CQ", "DE", "K1ABC", "K" };
    static const int kinds[] = { WT_GENERIC, WT_PROSIGN, WT_CALL, WT_GENERIC };
    vail_api *h = API_New();
    Char batch[16];
    vail_char out[64];
    char text[64];
    int n = 0, w, i, k, len, got, cap;
    API_PitchLock(h, 700);
    for (w = 0; w < 4; w++) {
        const char *p;
        for (p = words[w]; *p; p++, n++) {
            memset(&batch[n], 0, sizeof batch[n]);
            batch[n].charCode = (uint8_t)*p;
            batch[n].wordType = kinds[w];
            batch[n].elementOrdinal = 10 * (n + 1);
            batch[n].wordEnd = p[1] ? WE_NONE : (w == 1 ? WE_LONG : WE_SHORT);
            batch[n].confidence = n + 0.5f;
        }
    }
    CHECK(vail_channel_count_all(h) == 1, "%d channels after a pin", vail_channel_count_all(h));
    msg_merge_chars(((Bcm *)h)->currentChannel->msgA, batch, n);
    len = vail_channel_text(h, 0, text, sizeof text, NULL, NULL);
    got = vail_channel_chars(h, 0, out, 64);
    CHECK(!strcmp(text, "CQ DE  K1ABC K "), "text '%s'", text);
    CHECK(got == len, "%d records for %d bytes", got, len);
    for (i = 0; i < got && i < len; i++) CHECK(out[i].ch == (uint8_t)text[i], "record %d is %d, the text has %d", i, out[i].ch, text[i]);
    for (i = 7; i <= 11 && i < got; i++) CHECK(out[i].wordType == VAIL_WORD_CALL, "K1ABC byte %d is class %d", i, out[i].wordType);
    CHECK(got > 6 && out[3].wordType == VAIL_WORD_PROSIGN && out[5].wordType == VAIL_WORD_GENERIC &&
          out[6].wordType == VAIL_WORD_GENERIC, "DE and its spaces");
    for (i = 0, k = 0; i < got && i < len; i++) {           /* spaces are certain, as API_CharAt gives them */
        float want = text[i] == ' ' ? VAIL_CONF_MAX : k++ + 0.5f;
        CHECK(out[i].confidence == want, "record %d has confidence %g, want %g", i, out[i].confidence, want);
    }
    for (cap = 1; cap <= len + 4; cap++) {
        char small[64];
        int a = vail_channel_text(h, 0, small, cap, NULL, NULL), b = vail_channel_chars(h, 0, out, cap);
        CHECK(a == b && b < cap, "with room for %d: %d bytes of text, %d records", cap, a, b);
    }
    CHECK(vail_channel_chars(h, 1, out, 64) == -1 && vail_channel_chars(h, -1, out, 64) == -1, "no such channel");
    API_Free(h);
}

/* the joint decoder's language model: probabilities that add up, and what follows what */
static float lng_after(const char *text, int sym)
{
    LngState s = lng_start();
    float p[LNG_N];
    for (; *text; text++) s = lng_next(s, *text == ' ' ? LNG_END : lng_symbol(*text));
    lng_probs(s, p);
    return p[sym];
}
static void test_lng(void)
{
    static const char *texts[] = { "", "C", "CQ ", "CQ DE K1", "5NN", "QXQZJ", "ZZ9", "THE WEATHER H", "/", "K1ABC/P " };
    int i, k;
    lng_init();
    for (i = 0; i < 10; i++) {
        double sum = 0;
        float least = 1.0f;
        for (k = 0; k < LNG_N; k++) { float p = lng_after(texts[i], k); sum += p; if (p < least) least = p; }
        CHECK(NEAR(sum, 1.0, 1e-4) && least > 0.0f, "after '%s' the probabilities add up to %g, the least is %g", texts[i], sum, least);
    }
    CHECK(lng_after("C", lng_symbol('Q')) > 0.3f, "Q after C: %g", lng_after("C", lng_symbol('Q')));
    CHECK(lng_after("5NN", LNG_END) > 0.5f, "a space after 5NN: %g", lng_after("5NN", LNG_END));
    CHECK(lng_after("CQ DE K1AB", LNG_END) < 0.5f && lng_after("CQ DE K1ABC", LNG_END) > lng_after("CQ DE K1AB", LNG_END), "a callsign's end");
    CHECK(lng_symbol('a') < 0 && lng_symbol(0) < 0, "symbols the model does not have");
}

/* feeds audio with its phase to its end, and gives the current channel's text; noise: standard deviation of what is added */
static void joint_feed(vail_fe *fe, vail_api *h, const int16_t *a, long n, double noise)
{
    int16_t blk[FE_HOP_SAMPLES];
    long f;
    int k;
    for (f = 0; f < n / FE_HOP_SAMPLES; f++) {
        for (k = 0; k < FE_HOP_SAMPLES; k++) {
            double v = a[f * FE_HOP_SAMPLES + k];
            if (noise > 0) v += noise * sqrt(-2.0 * log(1.0 - t_urand())) * cos(2.0 * M_PI * t_urand());
            blk[k] = (int16_t)lrint(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
        }
        vail_fe_process(fe, blk);
        API_FeedBins(h, vail_fe_bins(fe), vail_fe_outside(fe));
    }
}
static void joint_end(vail_fe *fe, vail_api *h)
{
    static const int16_t zero[FE_HOP_SAMPLES];
    int k;
    for (k = 0; k < VAIL_FE_DELAY; k++) { vail_fe_process(fe, zero); API_FeedBins(h, vail_fe_bins(fe), vail_fe_outside(fe)); }
    API_Flush(h, VAIL_FE_DELAY);
}

/* the joint decoder through the public interface */
static void test_joint(void)
{
    static int16_t a[8000 * 60];
    static const struct { const char *text; double wpm, hz, noise; } t[] = {
        { "CQ CQ DE K1ABC K1ABC K", 22, 700, 0 }, { "CQ TEST G4XYZ", 10, 500, 0 }, { "R TU 5NN 14 DE JA1XYZ", 38, 900, 0 },
        { "UR RST 599 599 NAME BOB BOB", 55, 1100, 0 },
        { "CQ CQ DE K1ABC K1ABC K", 20, 650, 19000 } };       /* 6000 over that: -10 dB over the band, -5 dB in 2500 Hz */
    char text[1024];
    int i, k, q_ok;
    {   /* the bins' powers are the Spectrum, also after another instance's frame */
        vail_fe *fe = vail_fe_new();
        long n = keyed_audio("TEST", 25, 700, a, 8000 * 60), f;
        double worst = 0;
        for (f = 0; f < n / FE_HOP_SAMPLES; f++) {
            const float *sp = vail_fe_process(fe, a + f * FE_HOP_SAMPLES), *b = vail_fe_bins(fe);
            for (k = 0; k < N_BINS; k++) {
                double d = fabs(b[2 * k] * (double)b[2 * k] + b[2 * k + 1] * (double)b[2 * k + 1] - sp[k]) / (sp[k] + 1e-12);
                if (d > worst) worst = d;
            }
        }
        CHECK(worst < 1e-5, "the bins' powers differ from the Spectrum by %g of it", worst);
        vail_fe_free(fe);
    }
    for (i = 0; i < 5; i++) {
        vail_fe *fe = vail_fe_new();
        vail_api *h = API_New();
        long n = keyed_audio(t[i].text, t[i].wpm, t[i].hz, a, 8000 * 60);
        joint_feed(fe, h, a, n, t[i].noise);
        joint_end(fe, h);
        vail_current_text(h, text, sizeof text);
        while (text[0] && text[strlen(text) - 1] == ' ') text[strlen(text) - 1] = 0;
        CHECK(!strcmp(text, t[i].text), "joint decoder at %g WPM, noise %g: '%s' for '%s'", t[i].wpm, t[i].noise, text, t[i].text);
        CHECK(abs(API_Wpm(h) - (int)t[i].wpm) <= 1 + t[i].wpm / 12, "speed %d for %g WPM", API_Wpm(h), t[i].wpm);
        CHECK(abs(API_Pitch(h) - (int)t[i].hz) <= 8, "pitch %d for %g Hz", API_Pitch(h), t[i].hz);
        for (k = 0; k < vail_channel_count_all(h); k++) {      /* a record for every byte, as with the other decoder */
            vail_char c[256];
            int len = vail_channel_text(h, k, text, sizeof text, NULL, NULL), q, got = vail_channel_chars(h, k, c, 256);
            CHECK(len == got, "%d records for %d bytes", got, len);
            for (q = 0; q < got && q < len; q++) CHECK(c[q].ch == (uint8_t)text[q] && c[q].confidence >= 0.0f && c[q].confidence <= VAIL_CONF_MAX, "record %d", q);
        }
        /* and afresh after the end */
        n = keyed_audio("TEST DE W2XYZ", 25, 800, a, 8000 * 60);
        joint_feed(fe, h, a, n, 0);
        joint_end(fe, h);
        for (k = 0, q_ok = 0; k < vail_channel_count_all(h); k++) { vail_channel_text(h, k, text, sizeof text, NULL, NULL); q_ok |= strstr(text, "W2XYZ") != NULL; }
        CHECK(q_ok, "nothing decoded after API_Flush");
        API_Free(h);
        vail_fe_free(fe);
    }
    {   /* two instances fed in turn, one of them with a pin; and Morse is told from data */
        static int16_t b[8000 * 60];
        long na = keyed_audio("CQ DE K1ABC K1ABC K", 24, 600, a, 8000 * 60), nb = 8000 * 30, f;
        vail_fe *fa = vail_fe_new(), *fb = vail_fe_new();
        vail_api *ha = API_New(), *hb = API_New();
        float sureA = -1e9f, sureB = -1e9f;
        int bit = 0;
        for (f = 0; f < nb; f++) {                             /* 45 bits per second, at random */
            if (f % 176 == 0) bit = t_urand() < 0.5;
            b[f] = (int16_t)lrint((bit ? 6000.0 : 0.0) * sin(2.0 * M_PI * 800.0 * f / 8000.0) + 600.0 * (t_urand() - 0.5));
        }
        API_PitchLock(ha, 600);
        for (f = 0; f < nb / FE_HOP_SAMPLES; f++) {
            if (f < na / FE_HOP_SAMPLES) joint_feed(fa, ha, a + f * FE_HOP_SAMPLES, FE_HOP_SAMPLES, 0);
            joint_feed(fb, hb, b + f * FE_HOP_SAMPLES, FE_HOP_SAMPLES, 0);
        }
        joint_end(fa, ha); joint_end(fb, hb);
        vail_current_text(ha, text, sizeof text);
        CHECK(!strncmp(text, "CQ DE K1ABC K1ABC K", 19), "pinned: '%s'", text);
        CHECK(API_Pitch(ha) > 590 && API_Pitch(ha) < 610, "pinned at %d Hz", API_Pitch(ha));
        for (k = 0; k < vail_channel_count_all(ha); k++) { float e; vail_channel_confidence(ha, k, &e); if (e > sureA) sureA = e; }
        for (k = 0; k < vail_channel_count_all(hb); k++) { float e; vail_channel_confidence(hb, k, &e); if (e > sureB) sureB = e; }
        CHECK(sureA > 5.0f && sureB < 1.0f, "Morse scores %g, data %g", sureA, sureB);
        API_Free(ha); API_Free(hb);
        vail_fe_free(fa); vail_fe_free(fb);
    }
    {   /* stations taking turns: one 30 dB weaker answers a strong one 10 Hz beside it, at its own speed, and is answered */
        static int16_t b[8000 * 60], all[8000 * 120];
        static const struct { const char *text; double wpm, hz, level; } over[] = {
            { "CQ CQ DE K1ABC K1ABC K", 26, 700, 1.0 }, { "K1ABC DE W2XYZ W2XYZ K", 19, 710, 0.0316 },
            { "W2XYZ DE K1ABC UR RST 559 559 BK", 26, 700, 1.0 }, { "R TNX UR RST 599 NAME ED BK", 19, 710, 0.0316 } };
        vail_fe *fe = vail_fe_new();
        vail_api *h = API_New();
        char want[256];
        long n = 0, m, q;
        want[0] = 0;
        for (i = 0; i < 4; i++) {
            m = keyed_audio(over[i].text, over[i].wpm, over[i].hz, b, 8000 * 60) - 8000 * 3;     /* an over ends, a second passes */
            for (q = 0; q < m && n < 8000 * 120; q++, n++) all[n] = (int16_t)lrint(over[i].level * b[q] + 600.0 * (t_urand() - 0.5));
            if (i) strcat(want, " ");
            strcat(want, over[i].text);
        }
        joint_feed(fe, h, all, n, 0);
        joint_end(fe, h);
        vail_current_text(h, text, sizeof text);
        while (text[0] && text[strlen(text) - 1] == ' ') text[strlen(text) - 1] = 0;
        for (i = 0, k = 0; text[i]; i++) if (text[i] != ' ' || text[i + 1] != ' ') text[k++] = text[i];     /* an over ends in two */
        text[k] = 0;
        CHECK(!strcmp(text, want), "stations taking turns: '%s' for '%s'", text, want);
        API_Free(h);
        vail_fe_free(fe);
    }
    {   /* a tenth of the effort still reads clean keying, for one instance and shared among three; NULLs are passed over */
        vail_api *hs[4];
        vail_fe *fe = vail_fe_new();
        long n = keyed_audio("CQ CQ DE K1ABC K1ABC K", 24, 700, a, 8000 * 60), f;
        for (i = 0; i < 4; i++) hs[i] = i == 1 ? NULL : API_New();
        API_Effort(hs[0], VAIL_EFFORT / 10);
        for (f = 0; f < n / FE_HOP_SAMPLES; f++) {
            vail_fe_process(fe, a + f * FE_HOP_SAMPLES);
            for (i = 0; i < 4; i++) if (hs[i]) API_FeedBins(hs[i], vail_fe_bins(fe), vail_fe_outside(fe));
            if (f % 8 == 0) vail_share_effort(hs + 1, 3, VAIL_EFFORT / 5);
        }
        for (i = 0; i < 4; i++) {
            if (!hs[i]) continue;
            API_Flush(hs[i], VAIL_FE_DELAY);
            vail_current_text(hs[i], text, sizeof text);
            CHECK(!strncmp(text, "CQ CQ DE K1ABC K1ABC K", 22), "with little effort, instance %d: '%s'", i, text);
            API_Free(hs[i]);
        }
        vail_fe_free(fe);
    }
    {   /* a transmitter that is 30 Hz off as each mark begins, and one heard through a loudspeaker in a room */
        static int16_t b[8000 * 60];
        const char *want = "CQ CQ DE K1ABC K1ABC UR RST 599 K";
        for (i = 0; i < 2; i++) {
            vail_fe *fe = vail_fe_new();
            vail_api *h = API_New();
            long n = keyed_audio(want, 22, 700, a, 8000 * 60), f, on = -1;
            double swing = 0.0, x = 0.0, y = 0.0;
            for (f = 0; f < n; f++) {
                double e;
                int key = 0, q;
                for (q = 0; q < 8; q++) if (f + q < n && abs(a[f + q]) > 1000) key = 1;      /* a period of the tone has 11 samples */
                if (!key) on = -1; else if (on < 0) on = f;
                if (i == 0) {
                    if (key) swing += 2.0 * M_PI * 30.0 * exp(-(double)(f - on) / 160.0) / 8000.0;                        /* 20 ms */
                    b[f] = (int16_t)lrint((key ? 6000.0 : 0.0) * sin(2.0 * M_PI * 700.0 * f / 8000.0 + swing));
                } else {                                       /* 60 dB in 0.4 s: a resonance of the room at the tone */
                    const double r = exp(-6.9 / (0.4 * 8000.0)), c = 2.0 * r * cos(2.0 * M_PI * 700.0 / 8000.0);
                    const double tone = key ? 6000.0 * sin(2.0 * M_PI * 700.0 * f / 8000.0) : 0.0;
                    e = 0.004 * tone + c * x - r * r * y;
                    y = x; x = e;
                    b[f] = (int16_t)lrint(0.5 * tone + e);
                }
                b[f] = (int16_t)(b[f] + lrint(600.0 * (t_urand() - 0.5)));
            }
            joint_feed(fe, h, b, n, 0);
            joint_end(fe, h);
            vail_current_text(h, text, sizeof text);
            CHECK(!strncmp(text, want, strlen(want)), "%s: '%s'", i ? "in a room" : "chirp", text);
            API_Free(h);
            vail_fe_free(fe);
        }
    }
    {   /* data modes are not Morse: PSK31, whose phase turns over between symbols, and RTTY, with one of two tones always on */
        static int16_t b[8000 * 60];
        for (i = 0; i < 2; i++) {
            vail_fe *fe = vail_fe_new();
            vail_api *h = API_New();
            const long sym = i ? 176 : 256, n = 8000 * 40;
            double was = 1.0, now = 1.0, ph = 0.0;
            float most = -1e9f;
            long f;
            for (f = 0; f < n; f++) {
                double w = (double)(f % sym) / (double)sym, v;
                if (f % sym == 0) { was = now; now = i ? (t_urand() < 0.5 ? 1.0 : -1.0) : t_urand() < 0.5 ? was : -was; }
                if (i) { ph += 2.0 * M_PI * (700.0 + 85.0 * now) / 8000.0; v = sin(ph); }
                else v = (was == now ? was : was * cos(M_PI * w)) * sin(2.0 * M_PI * 700.0 * f / 8000.0);
                b[f] = (int16_t)lrint(6000.0 * v + 600.0 * (t_urand() - 0.5));
            }
            joint_feed(fe, h, b, n, 0);
            for (k = 0; k < vail_channel_count_all(h); k++) { float e; vail_channel_confidence(h, k, &e); if (e > most) most = e; }
            CHECK(vail_channel_count_all(h) > 0 && most < 1.0f, "%s: %d channels, score %g", i ? "RTTY" : "PSK31", vail_channel_count_all(h), most);
            API_Free(h);
            vail_fe_free(fe);
        }
    }
    {   /* four stations 50 Hz apart: those with others on both sides are not taken for static, and each is shown where it is */
        static int16_t b[8000 * 60], all[8000 * 60];
        static const struct { const char *text; double wpm; } st[] = {
            { "CQ CQ CQ DE K1ABC K1ABC K", 25 }, { "TEST W1AW W1AW TEST W1AW", 18 }, { "G3XYZ DE OH2BH UR 599 599", 22 }, { "QRZ DE JA7QVI JA7QVI UP 2", 28 } };
        vail_fe *fe = vail_fe_new();
        vail_api *h = API_New();
        long n = 0, m, q;
        for (i = 0; i < 4; i++) {
            m = keyed_audio(st[i].text, st[i].wpm, 600 + 50 * i, b, 8000 * 60);
            for (q = 0; q < m; q++) all[q] = (int16_t)(all[q] + b[q]);
            if (m > n) n = m;
        }
        joint_feed(fe, h, all, n, 0);
        joint_end(fe, h);
        for (i = 0; i < 4; i++) {
            int hz = 0, found = 0;
            for (k = 0; k < vail_channel_count_all(h) && !found; k++) { vail_channel_text(h, k, text, sizeof text, &hz, NULL); found = strstr(text, st[i].text) != NULL; }
            CHECK(found && abs(hz - (600 + 50 * i)) <= 12, "of four stations close together, '%s' at %d Hz: %s, %d Hz", st[i].text, 600 + 50 * i, found ? "read" : "not read", hz);
        }
        API_Free(h);
        vail_fe_free(fe);
    }
    {   /* transmitters that drift by 8 Hz a second, a loud one and a weak one: the carrier is followed, and no gap is taken for another's */
        static int16_t b[8000 * 60];
        const char *want = "CQ CQ DE K1ABC K1ABC UR RST 599 K";
        for (i = 0; i < 2; i++) {
            vail_fe *fe = vail_fe_new();
            vail_api *h = API_New();
            long n = keyed_audio(want, 22, 700, a, 8000 * 60), f, end = 0;
            double ph = 0.0;
            for (f = 0; f < n; f++) {
                int key = 0, q;
                for (q = 0; q < 8; q++) if (f + q < n && abs(a[f + q]) > 1000) key = 1;
                if (key) end = f;
                ph += 2.0 * M_PI * (900.0 - 8.0 * (double)f / 8000.0) / 8000.0;
                b[f] = (int16_t)lrint((key ? (i ? 600.0 : 6000.0) : 0.0) * sin(ph) + 3000.0 * (t_urand() - 0.5));    /* 13 dB, -7 dB */
            }
            joint_feed(fe, h, b, n, 0);
            joint_end(fe, h);
            vail_current_text(h, text, sizeof text);
            CHECK(!strncmp(text, want, strlen(want)), "drift, %s: '%s'", i ? "weak" : "loud", text);
            CHECK(abs(API_Pitch(h) - (int)(900.0 - 8.0 * (double)end / 8000.0)) <= 8, "drift: ends at %d Hz, not %.0f", API_Pitch(h), 900.0 - 8.0 * (double)end / 8000.0);
            API_Free(h);
            vail_fe_free(fe);
        }
    }
    {   /* a squelch: noise that begins after digital silence is not taken for the keying of the station beside a channel */
        static int16_t b[8000 * 60], all[8000 * 70];
        static const struct { const char *text; double wpm; int hz; } st[] = { { "CQ CQ DE K1ABC K1ABC K", 22, 600 }, { "TEST W1AW W1AW TEST", 18, 710 } };
        vail_fe *fe = vail_fe_new();
        vail_api *h = API_New();
        long n = 0, m, q, most;
        int read[2] = { 0, 0 }, other = 0, hz;
        const char *t;
        for (k = 0; k < 3; k++) {
            n += 8000 * 3;
            for (i = 0, most = 0; i < 2; i++) {
                m = keyed_audio(st[i].text, st[i].wpm, st[i].hz, b, 8000 * 60);
                for (q = 0; q < m && n + q < 8000 * 70; q++) all[n + q] = (int16_t)(all[n + q] + b[q] / 8);
                if (m > most) most = m;
            }
            for (q = 0; q < most && n < 8000 * 70; q++, n++) all[n] = (int16_t)(all[n] + lrint(1000.0 * (t_urand() - 0.5)));
        }
        joint_feed(fe, h, all, n, 0);
        joint_end(fe, h);
        for (k = 0; k < vail_channel_count_all(h); k++) {
            vail_channel_text(h, k, text, sizeof text, &hz, NULL);
            for (i = 0; i < 2 && abs(hz - st[i].hz) > 12; i++) ;
            if (i == 2) other += (int)strlen(text);
            else for (t = text; (t = strstr(t, st[i].text)) != NULL; t++) read[i]++;
        }
        CHECK(read[0] == 3 && read[1] == 3 && other <= 2, "two stations behind a squelch: read %d and %d times of 3, and %d characters elsewhere", read[0], read[1], other);
        API_Free(h);
        vail_fe_free(fe);
    }
    {   /* a weaker station 60 Hz from two strong ones, which begin when it does after a time of noise: it is not taken for their keying */
        static int16_t b[8000 * 36], all[8000 * 40];
        static const struct { const char *text; double wpm; int hz, part; } st[] = {
            { "CQ CQ CQ DE K1ABC K1ABC K1ABC PSE K", 25, 700, 8 }, { "TEST W1AW W1AW TEST W1AW W1AW TEST", 18, 760, 32 },
            { "G3XYZ DE OH2BH UR 599 599 OP MATS", 22, 820, 8 } };
        vail_fe *fe = vail_fe_new();
        vail_api *h = API_New();
        long n = 0, m, q;
        for (i = 0; i < 3; i++) {
            m = 8000 * 2 + keyed_audio(st[i].text, st[i].wpm, st[i].hz, b, 8000 * 36);
            for (q = 8000 * 2; q < m; q++) all[q] = (int16_t)(all[q] + b[q - 8000 * 2] / st[i].part);
            if (m > n) n = m;
        }
        for (q = 0; q < n; q++) all[q] = (int16_t)(all[q] + lrint(580.0 * (t_urand() - 0.5)));       /* 12, 0 and 12 dB */
        joint_feed(fe, h, all, n, 0);
        joint_end(fe, h);
        for (i = 0; i < 3; i++) {
            int hz = 0, found = 0;
            for (k = 0; k < vail_channel_count_all(h) && !found; k++) {
                vail_channel_text(h, k, text, sizeof text, &hz, NULL);
                found = abs(hz - st[i].hz) <= 12 && strstr(text, st[i].text) != NULL;
            }
            CHECK(found, "of three stations that begin at once, '%s' at %d Hz is not read whole", st[i].text, st[i].hz);
        }
        API_Free(h);
        vail_fe_free(fe);
    }
    {   /* a transmitter that drifts out of the band, with a channel pinned to it: the channel stays where there are bins */
        static int16_t b[8000 * 60];
        vail_fe *fe = vail_fe_new();
        vail_api *h = API_New();
        long n = keyed_audio("CQ CQ DE K1ABC K1ABC UR RST 599 K", 22, 700, a, 8000 * 60), f;
        double ph = 0.0;
        int low = 9999, high = 0;
        for (f = 0; f < n; f++) {
            int key = 0, q;
            for (q = 0; q < 8; q++) if (f + q < n && abs(a[f + q]) > 1000) key = 1;
            ph += 2.0 * M_PI * (960.0 + 300.0 * (double)f / (double)n) / 8000.0;
            b[f] = (int16_t)lrint((key ? 6000.0 : 0.0) * sin(ph) + 600.0 * (t_urand() - 0.5));
        }
        API_PitchLock(h, 960);
        for (f = 0; f < n / FE_HOP_SAMPLES; f++) {
            joint_feed(fe, h, b + f * FE_HOP_SAMPLES, FE_HOP_SAMPLES, 0);
            if (API_Pitch(h) < low) low = API_Pitch(h);
            if (API_Pitch(h) > high) high = API_Pitch(h);
        }
        joint_end(fe, h);
        vail_current_text(h, text, sizeof text);
        for (i = k = 0; text[i]; i++) if (text[i] != ' ') text[k++] = text[i];
        text[k] = 0;
        CHECK(!strncmp(text, "CQCQDEK1ABC", 11), "a drifting transmitter: '%s'", text);
        CHECK(low >= 950 && high >= 1150 && high <= 1192, "a drifting transmitter was followed from %d to %d Hz", low, high);
        API_Free(h);
        vail_fe_free(fe);
    }
    {   /* rubbish in: no crash, and nothing that is not a number out */
        vail_api *h = API_New();
        static float bins[2 * N_BINS];
        long f;
        for (f = 0; f < 600; f++) {
            for (k = 0; k < 2 * N_BINS; k++) bins[k] = f % 50 == 0 ? NAN : f % 70 == 0 ? INFINITY : f < 300 ? 0.0f : (float)(t_urand() - 0.5);
            API_FeedBins(h, bins, f % 90 == 0 ? NAN : 0.0f);
        }
        API_Flush(h, 0);
        CHECK(API_Wpm(h) >= -1 && API_Wpm(h) < 80 && abs(API_Snr(h)) < 200, "after rubbish: %d WPM, SNR %d", API_Wpm(h), API_Snr(h));
        API_Free(h);
    }
}

/* what instances that share an effort hold together stays within it, however many they and their channels are, also after it has been
 * lowered; what is pinned is decoded all the same, and when there is enough again, the others are too */
static void test_shared_effort(void)
{
    enum { MANY = 40, TONES = 6 };
    static const struct { int effort, frames, every; } part[] = { { 6000, 400, 8 }, { 1000, 300, 8 }, { 1000, 200, 1 }, { 60000, 200, 8 } };
    static int16_t a[8000 * 60];
    const char *want = "CQ CQ DE K1ABC K1ABC K";
    vail_fe *fe[2] = { vail_fe_new(), vail_fe_new() };         /* steady carriers in noise, and a station with them */
    Bcm *b = calloc(MANY, sizeof *b);
    Jbm *m[MANY];
    Channel *c;
    char text[256];
    long t = 0, n = keyed_audio(want, 30, 1100, a, 8000 * 60);
    int i, k, f, p, channels = 0;
    for (i = 0; i < MANY; i++) { bcm_init(&b[i]); m[i] = jbm_new(&b[i]); }
    c = jbm_new_channel(m[0], 115);                            /* where it is, as API_PitchLock would */
    c->pinnedFlag = 1;
    bcm_set_current(&b[0], c);
    for (p = 0; p < 4; p++) {
        long most = 0;
        for (f = 1; f <= part[p].frames; f++) {
            int16_t x[2][FE_HOP_SAMPLES];
            long held = 0;
            for (k = 0; k < FE_HOP_SAMPLES; k++, t++) {
                double v = 1200.0 * (t_urand() - 0.5);
                for (i = 0; i < TONES; i++) v += 600.0 * sin(2.0 * M_PI * (330.0 + 110.0 * i) * (double)t / 8000.0 + i);
                x[0][k] = (int16_t)lrint(v);
                x[1][k] = (int16_t)lrint(v + (t < n ? 0.3 * a[t] : 0.0));
            }
            for (i = 0; i < 2; i++) vail_fe_process(fe[i], x[i]);
            for (i = 0; i < MANY; i++) {
                jbm_on_frame(m[i], vail_fe_bins(fe[!i]), vail_fe_outside(fe[!i]));
                held += jbm_held(m[i]);
            }
            if (f > 8 && held > most) most = held;
            if (f % part[p].every == 0) jbm_share_effort(m, MANY, part[p].effort);
        }
        CHECK(most <= part[p].effort * 11L / 10, "%d instances with %d hypotheses together hold %ld", MANY, part[p].effort, most);
        for (i = channels = 0; i < MANY; i++) channels += b[i].nChannels;
        if (p < 3) CHECK(JSD_LEAST * channels > part[p].effort, "only %d channels: too few to be short of effort", channels);
        else CHECK(most >= JSD_LEAST * (long)channels, "with enough effort again, %d channels hold only %ld", channels, most);
    }
    /* a new channel waits for the next share, but one that is pinned meanwhile does not */
    c = jbm_new_channel(m[1], 115);
    k = c->nextFrame;
    jbm_on_frame(m[1], vail_fe_bins(fe[1]), 0.0f);
    CHECK(c->nextFrame == k + 1, "a new channel did not wait for its share: %d frames on", c->nextFrame - k);
    c->pinnedFlag = 1;
    jbm_on_frame(m[1], vail_fe_bins(fe[1]), 0.0f);
    CHECK(c->nextFrame > k + 2, "a pinned channel still waits for its share");
    msg_render(b[0].currentChannel->msgA, text, sizeof text);
    CHECK(!strncmp(text, want, strlen(want)), "pinned among %d channels, with too little effort for all: '%s'", channels, text);
    for (i = 0; i < MANY; i++) { bcm_free(&b[i]); jbm_free(m[i]); }
    free(b);
    for (i = 0; i < 2; i++) vail_fe_free(fe[i]);
    {   /* a host that shares once and never again, before there is any signal; and the next input, whose frames count from 1 */
        vail_api *h[3];
        vail_fe *one = vail_fe_new();
        int again;
        n = keyed_audio("CQ CQ DE K1ABC K1ABC K", 24, 700, a, 8000 * 60);
        for (i = 0; i < 3; i++) h[i] = API_New();
        for (again = 0; again < 2; again++) {
            for (t = 0; t < n / FE_HOP_SAMPLES; t++) {
                vail_fe_process(one, a + t * FE_HOP_SAMPLES);
                for (i = 0; i < 3; i++) API_FeedBins(h[i], vail_fe_bins(one), vail_fe_outside(one));
                if (t == 0 && !again) vail_share_effort(h, 3, VAIL_EFFORT);
            }
            for (i = 0; i < 3; i++) {
                API_Flush(h[i], VAIL_FE_DELAY);
                vail_current_text(h[i], text, sizeof text);
                CHECK(!strncmp(text, "CQ CQ DE K1ABC K1ABC K", 22), "after one share, input %d, instance %d: '%s'", again, i, text);
            }
        }
        for (i = 0; i < 3; i++) API_Free(h[i]);
        vail_fe_free(one);
    }
}

/* a channel's text at a pitch, give or take 3 bins; NULL: there is no channel */
static const char *text_at(const vail_api *h, double hz)
{
    static char text[2048];
    int i, at;
    for (i = 0; i < vail_channel_count_all(h); i++) {
        vail_channel_text(h, i, text, sizeof text, &at, NULL);
        if (fabs(at - hz) <= 3 * 7.8125 + 1) return text;
    }
    return NULL;
}

/* bins the host has left out: a strong station in the overlap of two slices, and a weak one 85 Hz beside it, both in both */
static void test_exclude(void)
{
    enum { FIRST = 26, STRIDE = 92, STRONG = 1015, WEAK = 1100 };
    static int16_t a[8000 * 60], c[8000 * 60];
    const long na = keyed_audio("TEST DE G4XYZ G4XYZ TEST", 22, STRONG, a, 8000 * 60), nc = keyed_audio("CQ CQ DE K1ABC K1ABC K", 26, WEAK, c, 8000 * 60);
    vail_iq *q = vail_iq_new(8000.0);
    vail_api *h[2];
    uint8_t out[2][VAIL_N_BINS] = { { 0 } };
    double low[2];
    const char *t;
    long f, n = 0;
    int i, k, found = 0, read[2] = { 0, 0 };                   /* in one of the weak one's pauses its channel can end, and a new one begin */
    for (i = 0; i < 2; i++) {
        const double first = (FIRST + i * STRIDE) * 7.8125;
        h[i] = API_New();
        API_BinGrid(h[i], first, 7.8125);
        low[i] = first - 200.0;                                /* the host's pitches count from 200 Hz at a slice's first bin */
        for (k = 0; k < VAIL_N_BINS; k++) out[i][k] = fabs(first + 7.8125 * k - STRONG) <= 20.0;
        API_Exclude(h[i], out[i]);
    }
    for (f = 1; f <= 9400; f++) {
        float iq[2 * 85];
        const float *z;
        for (k = 0; k < 85; k++, n++) {
            iq[2 * k] = (float)((a[n % na] + 0.03 * c[n % nc] + 20.0 * (t_urand() - 0.5)) / 32768.0);
            iq[2 * k + 1] = 0.0f;
        }
        vail_iq_process(q, iq);
        z = vail_iq_complex(q);
        for (i = 0; i < 2; i++) API_FeedBins(h[i], z + 2 * (vail_iq_bins(q) / 2 + FIRST + i * STRIDE), 0.0f);
        for (i = 0; i < 2 && f < 2000; i++) found += text_at(h[i], STRONG - low[i]) != NULL;
        for (i = 0; i < 2 && f % 16 == 0; i++) read[i] += (t = text_at(h[i], WEAK - low[i])) && strstr(t, "K1ABC");
        if (f == 1999) {
            CHECK(!found, "a station that has been left out had a channel in %d frames", found);
            CHECK(read[0] && read[1], "beside one that has been left out: read by %d and %d", read[0], read[1]);
            API_PitchLock(h[0], (int)(STRONG - low[0]) - 25);  /* not quite there: it is to hold what has been left out, not the other */
        }
        if (f == 4000) {
            char text[2048];
            API_Exclude(h[0], out[0]);
            vail_current_text(h[0], text, sizeof text);
            CHECK(strstr(text, "G4XYZ") && abs(API_Pitch(h[0]) - (int)(STRONG - low[0])) <= 12, "pinned in what has been left out: '%s' at %d Hz",
                  text, API_Pitch(h[0]));
            CHECK(!text_at(h[1], STRONG - low[1]), "pinned in one slice, there is a channel in the other");
            API_PitchLock(h[0], 0);                            /* no longer */
        }
        if (f == 4040) {
            CHECK(!text_at(h[0], STRONG - low[0]), "no longer pinned, it stays");
            for (i = 0; i < 2; i++) API_Exclude(h[i], NULL);
        }
        if (f == 6000 || f == 8000)
            for (i = 0; i < 2; i++) {
                t = text_at(h[i], STRONG - low[i]);
                CHECK(t && strstr(t, "G4XYZ"), "let in again, slice %d, frame %ld: '%s'", i, f, t ? t : "no channel");
                if (f == 8000) API_Exclude(h[i], out[i]);
            }
        if (f == 8001)
            for (i = read[0] = read[1] = 0; i < 2; i++)
                CHECK(!text_at(h[i], STRONG - low[i]), "left out while it has a channel, slice %d: the channel stays", i);
    }
    for (i = 0; i < 2; i++) {
        CHECK(read[i] && !text_at(h[i], STRONG - low[i]), "at the end, slice %d: the weak one read in %d looks", i, read[i]);
        API_Free(h[i]);
    }
    vail_iq_free(q);
    for (i = 0; i < 2; i++) {                                  /* a weak station 90 Hz beside a carrier; powers, for the older decoder */
        vail_fe *fe = vail_fe_new();
        vail_api *o = API_New();
        const long nd = keyed_audio("CQ CQ CQ DE K1ABC K1ABC K1ABC K", 24, 800, a, 8000 * 60);
        int carrier = 0;
        for (k = 0; k < VAIL_N_BINS; k++) out[0][k] = fabs(203.125 + 7.8125 * k - 890.0) <= 20.0;
        API_Exclude(o, out[0]);
        for (f = 0; f < nd / 85; f++) {
            int16_t x[85];
            for (k = 0; k < 85; k++)
                x[k] = (int16_t)lrint((i ? 0.5 : 0.05) * a[f * 85 + k] + 3000.0 * sin(2.0 * M_PI * 890.0 * (double)(f * 85 + k) / 8000.0)
                                      + 60.0 * (t_urand() - 0.5));
            vail_fe_process(fe, x);
            if (i) { float s[VAIL_N_BINS]; const float *b = vail_fe_bins(fe); for (k = 0; k < VAIL_N_BINS; k++) s[k] = b[2 * k] * b[2 * k] + b[2 * k + 1] * b[2 * k + 1]; API_Feed(o, s); }
            else API_FeedBins(o, vail_fe_bins(fe), vail_fe_outside(fe));
            carrier += text_at(o, 890) != NULL;
        }
        t = text_at(o, 800);
        CHECK(!carrier && t && strstr(t, "K1ABC"), "beside a carrier that has been left out%s: '%s', %d", i ? ", powers" : "", t ? t : "no channel", carrier);
        API_Free(o);
        vail_fe_free(fe);
    }
}

int main(void)
{
    test_fe();
    test_primitives();
    test_spm();
    test_env();
    test_sta();
    test_chr();
    test_msg();
    test_api();
    test_lik();
    test_cvd();
    test_cvd_conf();
    test_iq();
    test_instances();
    test_wrd();
    test_chars();
    test_lng();
    test_joint();
    test_shared_effort();
    test_exclude();
    printf("%d checks, %d failures\n", checks, failures);
    return failures != 0;
}
