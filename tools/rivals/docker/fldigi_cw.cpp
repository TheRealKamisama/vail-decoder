// SPDX-License-Identifier: GPL-3.0-or-later
// fldigi's CW receiver without its window: the functions in fldigi_rx.inc, its filters and its Morse table are its own; the
// rest here is what they need of the program, with its default settings. Reads raw float mono at 8000 Hz; arguments: the
// frequency its user would have clicked on, and the speed set (18 by default).
#include <math.h>
#include <stdlib.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include "filters.h"
#define CW_SAMPLERATE 8000
#define KWPM (12 * CW_SAMPLERATE/10)
#define FIR_DECIMATE 10
#define TRACKING_FILTER_SIZE 16
#define MAX_MORSE_ELEMENTS 6
#define MAX_PIPE_SIZE (22 * CW_SAMPLERATE * 12 / 800)
#define CW_DEBUG false
static struct {
    double CWspeed = 18, CWupper = .6, CWlower = .4, CWfarnsworth = 15, CWrisetime = 4, CWdash2dot = 3;
    int CWbandwidth = 150, CWrange = 10, CWlowerlimit = 5, CWupperlimit = 50, cwrx_attack = 1, cwrx_decay = 1, CW_noise = '*', QSKshape = 0;
    bool CWtrack = true, CWuseSOMdecoding = false, CW_use_paren = false, CW_prosign_display = false;
    std::string CW_prosigns = "=~<>%+&{}";
    bool A_umlaut = false, A_aelig = false, A_ring = false, C_cedilla = false, E_grave = false, E_acute = false, O_acute = false, O_umlaut = false,
         O_slash = false, N_tilde = false, U_umlaut = false, U_circ = false;
    bool CW_backslash = true, CW_apostrophe = true, CW_quote = true, CW_dollar_sign = true, CW_open_paren = true, CW_close_paren = true, CW_colon = true,
         CW_semi_colon = true, CW_underscore = true, CW_at_symbol = true, CW_exclamation = true;
} progdefaults;
static struct { bool sqlonoff = true; double sldrSquelchValue = 5.0; } progStatus;
#include "morse.h"
#define CONFIGURATION_H
#include "morse_body.inc"
static cMorse *morse;
static bool use_nanoIO = false, cwTrack = true;
static double nano_d2d = 0; static int nano_wpm = 0;
static void set_nanoWPM(int) {} static void set_nano_dash2dot(double) {} static void put_cwRcvWPM(int) {}
static double clamp(double x, double lo, double hi) { return x < lo ? lo : x > hi ? hi : x; }
static double decayavg(double average, double input, int weight) { return weight <= 1 ? input : (input - average) / (double)weight + average; }
struct FTextBase { enum { CTRL, RECV }; };
static std::string got;
static void put_rx_char(int c, int) { got += (char)c; }
enum CW_RX_STATE { RS_IDLE = 0, RS_IN_TONE, RS_AFTER_TONE };
enum CW_EVENT { CW_RESET_EVENT, CW_KEYDOWN_EVENT, CW_KEYUP_EVENT, CW_QUERY_EVENT };
class cw {
#define WGT_SIZE 7
public:
    struct SOM_TABLE { std::string rpr; float wgt[WGT_SIZE]; };
    static const SOM_TABLE som_table[];
    int symbollen, fsymlen, nusymbollen, nufsymlen, samplerate = CW_SAMPLERATE, QSKshape = 0;
    double risetime = 4, fwpm, bandwidth, frequency, metric = 0;
    unsigned int smpl_ctr = 0, cw_rr_start_timestamp = 0, cw_rr_end_timestamp = 0;
    double agc_peak = 0;
    C_FIR_filter *cw_filter; Cmovavg *bitfilter, *trackingfilter;
    CW_RX_STATE cw_receive_state = RS_IDLE, old_cw_receive_state = RS_IDLE;
    double pipe[MAX_PIPE_SIZE + 1];
    int pipeptr = 0, pipesize = 512, cw_send_speed, cw_receive_speed, cw_upper_limit, cw_lower_limit;
    long int cw_noise_spike_threshold, cw_send_dot_length, cw_send_dash_length, cw_receive_dot_length, cw_receive_dash_length, two_dots;
    std::string rx_rep_buf;
    int cw_rr_current = 0, cw_ptr = 0, synchscope = 50;
    float cw_buffer[512];
    double lowerwpm, upperwpm, noise_floor = 1.0, sig_avg = 0.5, siglevel = 0;
    void create_edges() {} void update_syncscope() {}
    int normalize(float *v, int n, int twodots); std::string find_winner(float *inbuf, int twodots);
    void sync_transmit_parameters(); void sync_parameters(); void update_tracking(int, int); void decode_stream(double);
    void rx_FFTprocess(const double *buf, int len); int usec_diff(unsigned int, unsigned int); void handle_event(int, std::string &);
    cw(double hz) {                                            // cw::cw(), cw::init() and cw::reset_rx_filter()
        frequency = hz;
        bandwidth = progdefaults.CWbandwidth;
        cw_send_speed = cw_receive_speed = progdefaults.CWspeed;
        two_dots = 2 * KWPM / (int)progdefaults.CWspeed;
        cw_noise_spike_threshold = two_dots / 4;
        cw_send_dot_length = KWPM / cw_send_speed;
        cw_send_dash_length = 3 * cw_send_dot_length;
        symbollen = (int)round(samplerate * 1.2 / progdefaults.CWspeed);
        fsymlen = (int)round(samplerate * 1.2 / progdefaults.CWfarnsworth);
        pipesize = (22 * samplerate * 12) / (progdefaults.CWspeed * 160);
        if (pipesize > MAX_PIPE_SIZE) pipesize = MAX_PIPE_SIZE;
        cw_filter = new C_FIR_filter();
        cw_filter->init_bandpass(512, FIR_DECIMATE, 1.0 * (frequency - bandwidth / 2) / samplerate, 1.0 * (frequency + bandwidth / 2) / samplerate);
        int bfv = (symbollen / FIR_DECIMATE) / 3;
        bitfilter = new Cmovavg(bfv < 1 ? 1 : bfv);
        trackingfilter = new Cmovavg(TRACKING_FILTER_SIZE);
        sync_parameters();
        trackingfilter->reset();
        two_dots = (long int)trackingfilter->run(2 * cw_send_dot_length);
    }
};
#include "fldigi_rx.inc"
int main(int argc, char **argv)
{
    std::vector<double> x;
    float f;
    while (fread(&f, sizeof f, 1, stdin) == 1) x.push_back(f);
    if (argc > 2) progdefaults.CWspeed = atof(argv[2]);
    morse = new cMorse;
    cw m(argc > 1 ? atof(argv[1]) : 1500);
    double top = 1e-9;
    for (double v : x) if (fabs(v) > top) top = fabs(v);
    for (double &v : x) v *= 0.5 / top;                        // a normal level, as its user sets it
    // a program that runs has settled on the band's noise and level, and on the speed: it hears the input once before it counts
    for (int pass = 0; pass < 2; pass++) {
        if (pass) got.clear();
        for (size_t i = 0; i < x.size(); i += 512) m.rx_FFTprocess(&x[i], (int)(x.size() - i < 512 ? x.size() - i : 512));
    }
    x.assign(CW_SAMPLERATE, 0.0);                              // so that the last character is not held back
    m.rx_FFTprocess(&x[0], (int)x.size());
    puts(got.c_str());
}
