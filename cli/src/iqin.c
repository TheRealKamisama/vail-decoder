/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <ctype.h>
#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "iqin.h"
#include "miniaudio.h"
#include "report.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#else
#include <poll.h>
#include <unistd.h>
#endif

#define HEADER_BYTES  (1 << 16)              /* an I/Q file's chunks before its data are looked for in this much */

typedef enum { SRC_DEVICE, SRC_FILE, SRC_STDIN } source;

struct iqin {
    source kind;
    char name[256];
    double rate;
    int swap;
    ma_decoder decoder;
    ma_context context;
    ma_device device;
    ma_pcm_rb ring;
    volatile ma_uint32 stopped;
    volatile long lost;
    audio_raw raw;
    int sampleBytes, ended, readFailed;
    unsigned char *pending;                  /* stdin bytes not yet made into samples */
    size_t pendingBytes, pendingCap;
};

/* ------------------------------------------------------------------------------------ what a file is */

typedef struct {
    int channels, rf64, auxi;
    double rate, center;
} file_info;

static unsigned le16(const unsigned char *p) { return (unsigned)p[0] | (unsigned)p[1] << 8; }
static unsigned long le32(const unsigned char *p)
{
    return (unsigned long)p[0] | (unsigned long)p[1] << 8 | (unsigned long)p[2] << 16 | (unsigned long)p[3] << 24;
}

/* A frequency in a file name: "14.040MHz", "7030kHz", "_14040000Hz". */
static double center_from_name(const char *path)
{
    const char *name = path, *p;
    for (p = path; *p; p++) if (*p == '/' || *p == '\\') name = p + 1;
    for (p = name; *p; p++) {
        char *end;
        double v;
        if (!isdigit((unsigned char)*p) || (p > name && (isdigit((unsigned char)p[-1]) || p[-1] == '.'))) continue;
        v = strtod(p, &end);
        while (*end == ' ') end++;
        if ((end[0] == 'M' || end[0] == 'm') && (end[1] == 'H' || end[1] == 'h') && (end[2] == 'z' || end[2] == 'Z'))
            return v * 1e6;
        if ((end[0] == 'k' || end[0] == 'K') && (end[1] == 'H' || end[1] == 'h') && (end[2] == 'z' || end[2] == 'Z'))
            return v * 1e3;
        if ((end[0] == 'H' || end[0] == 'h') && (end[1] == 'z' || end[1] == 'Z') && v >= 1000 && p > name && p[-1] == '_')
            return v;
    }
    return 0.0;
}

/* SDR Console's auxi chunk is UTF-16 XML with RadioCenterFreq="14040000". */
static double center_from_xml(const unsigned char *body, size_t n)
{
    static const char key[] = "RadioCenterFreq=\"";
    char text[4096];
    size_t i, k = 0;
    const char *at;
    for (i = 0; i + 1 < n && k + 1 < sizeof text; i += 2) text[k++] = body[i + 1] ? '?' : (char)body[i];
    text[k] = 0;
    at = strstr(text, key);
    return at ? strtod(at + sizeof key - 1, NULL) : 0.0;
}

static int read_info(const char *path, file_info *info)
{
    unsigned char *h;
    size_t n, off = 12;
    FILE *f = fopen(path, "rb");
    memset(info, 0, sizeof *info);
    if (!f) return 0;
    h = malloc(HEADER_BYTES);
    if (!h) { fclose(f); return 0; }
    n = fread(h, 1, HEADER_BYTES, f);
    fclose(f);
    if (n < 12 || memcmp(h + 8, "WAVE", 4) || (memcmp(h, "RIFF", 4) && memcmp(h, "RF64", 4) && memcmp(h, "BW64", 4))) {
        free(h);
        return 0;
    }
    info->rf64 = memcmp(h, "RIFF", 4) != 0;
    while (off + 8 <= n) {
        unsigned long size = le32(h + off + 4);
        const unsigned char *body = h + off + 8;
        size_t have = n - off - 8;
        if (!memcmp(h + off, "data", 4)) break;
        if (!memcmp(h + off, "fmt ", 4) && have >= 16) {
            info->channels = (int)le16(body + 2);
            info->rate = (double)le32(body + 4);
        } else if (!memcmp(h + off, "auxi", 4)) {
            size_t len = size < have ? size : have;
            info->auxi = 1;
            if (len >= 2 && body[0] == '<' && body[1] == 0) info->center = center_from_xml(body, len);
            else if (len >= 36) info->center = (double)le32(body + 32);   /* after two 16-byte SYSTEMTIMEs */
        }
        off += 8 + size + (size & 1);
    }
    free(h);
    if (!info->center) info->center = center_from_name(path);
    return 1;
}

int iqin_file_is_iq(const char *path)
{
    file_info info;
    if (!read_info(path, &info) || info.channels != 2) return 0;
    return info.auxi || info.rf64 || center_from_name(path) > 0;
}

double iqin_file_center(const char *path)
{
    file_info info;
    return read_info(path, &info) ? info.center : 0.0;
}

/* ---------------------------------------------------------------------------------------- sources */

iqin *iqin_open_file(const char *path)
{
    iqin *q = calloc(1, sizeof *q);
    ma_decoder_config cfg = ma_decoder_config_init(ma_format_f32, 0, 0);   /* as the file has them */
    ma_result r;
    if (!q) return NULL;
    q->kind = SRC_FILE;
    r = ma_decoder_init_file(path, &cfg, &q->decoder);
    if (r != MA_SUCCESS) {
        report("cannot read %s: %s", path, ma_result_description(r));
        free(q);
        return NULL;
    }
    if (q->decoder.outputChannels != 2) {
        report("%s has %u channel(s); I/Q needs two, I then Q", path, (unsigned)q->decoder.outputChannels);
        ma_decoder_uninit(&q->decoder);
        free(q);
        return NULL;
    }
    q->rate = (double)q->decoder.outputSampleRate;
    snprintf(q->name, sizeof q->name, "%s", path);
    return q;
}

iqin *iqin_open_stdin(const audio_raw *raw)
{
    iqin *q = calloc(1, sizeof *q);
    if (!q) return NULL;
    q->kind = SRC_STDIN;
    q->raw = *raw;
    q->rate = raw->rate;
    q->sampleBytes = raw->format == AUDIO_F32 ? 4 : raw->format == AUDIO_S16 ? 2 : 1;
    q->pendingCap = (size_t)IQIN_MAX_READ * 2 * (size_t)q->sampleBytes;
    q->pending = malloc(q->pendingCap);
    if (!q->pending) { free(q); return NULL; }
    strcpy(q->name, "stdin");
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    return q;
}

static void on_samples(ma_device *dev, void *out, const void *in, ma_uint32 frames)
{
    iqin *q = dev->pUserData;
    const float *p = in;
    (void)out;
    while (frames > 0) {
        ma_uint32 n = frames;
        void *dst;
        if (ma_pcm_rb_acquire_write(&q->ring, &n, &dst) != MA_SUCCESS || n == 0) {
            q->lost += (long)frames;
            return;
        }
        memcpy(dst, p, (size_t)n * 2 * sizeof(float));
        ma_pcm_rb_commit_write(&q->ring, n);
        p += 2 * (size_t)n;
        frames -= n;
    }
}

static void on_notification(const ma_device_notification *note)
{
    iqin *q = note->pDevice->pUserData;
    if (note->type == ma_device_notification_type_stopped) q->stopped = 1;
}

static int contains_nocase(const char *haystack, const char *needle)
{
    size_t i, k, n = strlen(needle);
    for (i = 0; haystack[i]; i++) {
        for (k = 0; k < n && haystack[i + k]; k++)
            if (tolower((unsigned char)haystack[i + k]) != tolower((unsigned char)needle[k])) break;
        if (k == n) return 1;
    }
    return 0;
}

iqin *iqin_open_device(const char *sel, int rate)
{
    iqin *q = calloc(1, sizeof *q);
    ma_device_config cfg;
    const ma_device_info *info = NULL;
    ma_result r;
    if (!q) return NULL;
    q->kind = SRC_DEVICE;
    r = ma_context_init(NULL, 0, NULL, &q->context);
    if (r != MA_SUCCESS) { report("no sound system: %s", ma_result_description(r)); free(q); return NULL; }
    if (sel) {
        ma_device_info *infos;
        ma_uint32 n, i;
        r = ma_context_get_devices(&q->context, NULL, NULL, &infos, &n);
        if (r != MA_SUCCESS) { report("cannot list devices: %s", ma_result_description(r)); goto fail_context; }
        if (sel[0] && strspn(sel, "0123456789") == strlen(sel)) {
            unsigned long k = strtoul(sel, NULL, 10);
            if (k < n) info = &infos[k];
        } else {
            for (i = 0; i < n; i++) {
                if (!contains_nocase(infos[i].name, sel)) continue;
                if (info) { report("\"%s\" matches more than one device; give its number (vail-cli --list)", sel); goto fail_context; }
                info = &infos[i];
            }
        }
        if (!info) { report("no device matches \"%s\" (vail-cli --list shows them)", sel); goto fail_context; }
    }
    r = ma_pcm_rb_init(ma_format_f32, 2, (ma_uint32)(AUDIO_ROOM * rate), NULL, NULL, &q->ring);    /* in case decoding stalls */
    if (r != MA_SUCCESS) { report("out of memory"); goto fail_context; }
    cfg = ma_device_config_init(ma_device_type_capture);
    cfg.capture.pDeviceID = info ? &info->id : NULL;
    cfg.capture.format = ma_format_f32;
    cfg.capture.channels = 2;
    cfg.sampleRate = (ma_uint32)rate;
    cfg.performanceProfile = ma_performance_profile_conservative;
    cfg.dataCallback = on_samples;
    cfg.notificationCallback = on_notification;
    cfg.pUserData = q;
    r = ma_device_init(&q->context, &cfg, &q->device);
    if (r != MA_SUCCESS) { report("cannot open the device: %s", ma_result_description(r)); goto fail_ring; }
    q->rate = rate;
    snprintf(q->name, sizeof q->name, "%s", q->device.capture.name);
    if (q->device.capture.internalSampleRate != (ma_uint32)rate)
        report("%s runs at %u Hz, not %d: the I/Q is resampled, so check the rate it is set to", q->name,
               (unsigned)q->device.capture.internalSampleRate, rate);
    r = ma_device_start(&q->device);
    if (r != MA_SUCCESS) { report("cannot start the device: %s", ma_result_description(r)); goto fail_device; }
    return q;

fail_device:
    ma_device_uninit(&q->device);
fail_ring:
    ma_pcm_rb_uninit(&q->ring);
fail_context:
    ma_context_uninit(&q->context);
    free(q);
    return NULL;
}

/* ------------------------------------------------------------------------------------------ reading */

static int read_device(iqin *q, float *iq, int n)
{
    int got = 0;
    if (q->stopped) return AUDIO_END;
    if ((int)ma_pcm_rb_available_read(&q->ring) < n) return AUDIO_WAIT;
    while (got < n) {
        ma_uint32 k = (ma_uint32)(n - got);
        void *src;
        if (ma_pcm_rb_acquire_read(&q->ring, &k, &src) != MA_SUCCESS || k == 0) break;
        memcpy(iq + 2 * got, src, (size_t)k * 2 * sizeof(float));
        ma_pcm_rb_commit_read(&q->ring, k);
        got += (int)k;
    }
    return got == n ? AUDIO_OK : AUDIO_WAIT;
}

static int read_file(iqin *q, float *iq, int n)
{
    ma_uint64 got = 0;
    ma_decoder_read_pcm_frames(&q->decoder, iq, (ma_uint64)n, &got);
    if (got == 0) return AUDIO_END;
    if (got < (ma_uint64)n) memset(iq + 2 * got, 0, ((size_t)n - (size_t)got) * 2 * sizeof(float));
    return AUDIO_OK;
}

static int stdin_ready(void)
{
#ifdef _WIN32
    HANDLE h = GetStdHandle(STD_INPUT_HANDLE);
    DWORD available;
    if (GetFileType(h) != FILE_TYPE_PIPE) return 1;
    if (!PeekNamedPipe(h, NULL, 0, NULL, &available, NULL)) return 1;
    return available > 0;
#else
    struct pollfd p;
    p.fd = 0;
    p.events = POLLIN;
    return poll(&p, 1, 0) != 0;
#endif
}

static long read_stdin(void *to, size_t n)
{
#ifdef _WIN32
    return _read(0, to, (unsigned)n);
#else
    return (long)read(0, to, n);
#endif
}

static float raw_value(const iqin *q, const unsigned char *p)
{
    switch (q->raw.format) {
    case AUDIO_F32: {
        uint32_t bits = (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
        float v;
        memcpy(&v, &bits, sizeof v);
        return isfinite(v) ? v : 0.0f;
    }
    case AUDIO_S16: return (int16_t)((unsigned)p[0] | (unsigned)p[1] << 8) / 32768.0f;
    case AUDIO_S8:  return (int8_t)p[0] / 128.0f;
    default:        return (p[0] - 127.5f) / 128.0f;      /* AUDIO_U8, as rtl_sdr writes */
    }
}

static int read_stream(iqin *q, float *iq, int n)
{
    size_t need = (size_t)n * 2 * (size_t)q->sampleBytes;
    size_t i;
    if (need > q->pendingCap) return AUDIO_END;
    while (q->pendingBytes < need && !q->ended) {
        long got;
        if (!stdin_ready()) return AUDIO_WAIT;
        got = read_stdin(q->pending + q->pendingBytes, q->pendingCap - q->pendingBytes);
        if (got < 0) {
            if (errno == EINTR || errno == EAGAIN) return AUDIO_WAIT;
            report("cannot read stdin: %s", strerror(errno));
            q->readFailed = 1;
            q->ended = 1;
        } else if (got == 0) {
            q->ended = 1;
        } else {
            q->pendingBytes += (size_t)got;
        }
    }
    if (q->pendingBytes < (size_t)(2 * q->sampleBytes)) return AUDIO_END;   /* a sample cut short by the end is left out */
    if (q->pendingBytes < need) need = q->pendingBytes / (size_t)(2 * q->sampleBytes) * (size_t)(2 * q->sampleBytes);
    for (i = 0; i < need / (size_t)q->sampleBytes; i++) iq[i] = raw_value(q, q->pending + i * (size_t)q->sampleBytes);
    for (; i < (size_t)n * 2; i++) iq[i] = 0.0f;
    q->pendingBytes -= need;
    memmove(q->pending, q->pending + need, q->pendingBytes);
    return AUDIO_OK;
}

int iqin_read(iqin *q, float *iq, int n)
{
    int r = q->kind == SRC_DEVICE ? read_device(q, iq, n) : q->kind == SRC_FILE ? read_file(q, iq, n) : read_stream(q, iq, n);
    if (r == AUDIO_OK && q->swap) {
        int i;
        for (i = 0; i < n; i++) {
            float t = iq[2 * i];
            iq[2 * i] = iq[2 * i + 1];
            iq[2 * i + 1] = t;
        }
    }
    return r;
}

void iqin_swap(iqin *q, int swap) { q->swap = swap; }
double iqin_rate(const iqin *q) { return q->rate; }
const char *iqin_name(const iqin *q) { return q->name; }
int  iqin_is_device(const iqin *q) { return q->kind == SRC_DEVICE; }
int  iqin_is_stream(const iqin *q) { return q->kind == SRC_STDIN; }
int  iqin_failed(const iqin *q) { return q->readFailed || (q->kind == SRC_DEVICE && q->stopped); }
long iqin_lost_samples(const iqin *q) { return q->lost; }
double iqin_waiting(iqin *q) { return iqin_is_device(q) ? ma_pcm_rb_available_read(&q->ring) / q->rate : 0.0; }

void iqin_close(iqin *q)
{
    if (!q) return;
    if (q->kind == SRC_DEVICE) {
        ma_device_uninit(&q->device);
        ma_pcm_rb_uninit(&q->ring);
        ma_context_uninit(&q->context);
    } else if (q->kind == SRC_FILE) {
        ma_decoder_uninit(&q->decoder);
    }
    free(q->pending);
    free(q);
}
