# vail-decoder

A real-time CW (Morse code) decoder core in portable C99, with no dependencies beyond the C library,
made to be built into firmware and apps. It is named after Alfred Vail, who worked with Samuel Morse on
the telegraph and the code.

| Part | What it is |
| --- | --- |
| `src/` | **The engine.** Nothing else here is needed to use it. See [Library use](#library-use). |
| [`cli/`](cli/README.md) | **vail-cli**, a product built on the engine: a CW skimmer for the terminal, on Linux, macOS and Windows, that decodes every signal a rig's sound card or an SDR can hear. |

vail takes 8 kHz audio. It finds every CW signal in the 200–1200 Hz band, follows each one in its
own channel, learns each sender's timing, and produces text that is revised as more context arrives.
Its I/Q front end takes an SDR's complex baseband instead, so that engines side by side can decode a whole span.

## Features

- **Weak-signal copy.** Keying is scored as calibrated likelihoods (Rician key-down against
  exponential noise, with the noise and SNR estimated per channel), and characters are decoded
  directly from those per-frame likelihoods by a Viterbi search over the code table with a character
  trigram. At 18–30 WPM, 10 % CER is reached at −8.9 dB SNR in 2500 Hz and 25 % at −11.0 dB, about 4.4 dB
  further down than before. See [docs/weak-signal.md](docs/weak-signal.md).
- **Multichannel.** Signals are found and tracked independently. Each channel has its own timing
  model and message, and the strongest decoding channel is selected automatically, or locked by pitch.
- **Adaptive timing.** A duration-aware HMM segments keying into elements. It uses a five-class
  log-duration model (dot, dash, element gap, letter gap, word gap) that is re-estimated as the
  sender keys, so speed changes and hand-keyed timing are followed without configuration. A bank of
  fixed-speed models catches a speed estimate that has lost track. The start of a transmission, and
  of each later over, is decoded again once the sender's timing is known.
- **Robust to real bands.** Fading, static crashes, key clicks, a weaker neighbouring station, receiver
  filter slopes and drift are part of the test grid. Noise alone produces no text. Stations of similar
  strength are separated down to about 60 Hz apart: see [Known limits](#known-limits).
- **Character and word decoding.** Only codes of the table can come out. A word-level Viterbi pass
  over a template graph (dictionary words, reports, prosigns, callsign grammar) places word boundaries.
- **Streaming and bounded.** One 10.625 ms frame (85 samples) per call. No threads and no callbacks.
  Each message holds at most 500 characters. About 150× real time on one core with two stations in the
  passband, about 235 KB per live channel.
- **Host-friendly text output.** The host can poll a delete count and append the new characters,
  and its copy of the text then matches the decoder's revised message exactly.

## Build

The engine has no Makefile. Any C99 compiler works (`cli/` has its own):

```sh
./build.sh                         # build/vail_decode, build/cwgen, build/test_conformance
CC="zig cc" ./build.sh             # on hosts without a system compiler
./build-windows.sh                 # cross-compiles build/win/vail_decode.exe
```

## Tools

```sh
./build/cwgen -o x.wav -t "CQ DE K1ABC" -w 25 -f 700 -n 3   # synthesise Morse: 25 WPM, 700 Hz, 3 dB SNR
./build/vail_decode x.wav                                   # decode a 16-bit WAV (any rate; resampled to 8 kHz)
./build/vail_decode -a x.wav                                # text of every channel, with pitch
./build/test_conformance                                    # numeric conformance checks and unit tests
python3 tools/eval.py [--quick] [--seeds N] [--show]        # character error rate over a synthetic grid
python3 tools/weak.py [--full] [--builds A,B] [--show]      # weak-signal grid: CER against SNR, -4 to -14 dB
python3 tools/elemcheck.py [--snr -10,-12]                  # element errors against the generator's truth
python3 tools/closepair.py [--builds A,B]                   # two close stations, both scored
python3 tools/telegrams.py DIR --fetch                      # real recorded telegrams against their text
```

`cwgen` also simulates timing jitter (`-j`), sinusoidal fading (`-F`/`-D`), Rayleigh fading (`-R`),
pitch drift (`-d`), a receiver filter (`-B`), hand-keyed weight and spacing (`-W`/`-G`), impulse noise
(`-Q`) and interfering signals (`-S`). It can also write the true key-down intervals (`-K`). See the
header comment of `tools/cwgen.c`.

`vail_decode` options: `-p HZ` locks the pitch, `-s` streams characters as they are produced, `-m`
emulates a host applying delete counts, `-v` prints state/pitch/SNR/WPM, `-T file` writes a
per-frame trace of every channel, and `-E file` writes every classified element of every channel.

To decode live from a sound device, on any platform, use [vail-cli](cli/README.md).

## Library use

To build the engine into a firmware or an app, compile the `.c` files in `src/` with any C99 compiler and include
`vail.h`. There is nothing to configure and no build system to adopt.

- **What it needs:** the C library's `malloc` family, `qsort`, string and memory functions, and the math library.
  `fprintf` and `fputc` are only for the debug traces, which stay off unless a tool asks for them.
- **What it does not do:** no threads, callbacks, file or audio I/O. The host supplies 8 kHz samples and polls for
  text.
- **Resources:** about 235 KB per live channel and 100 KB for an engine with none. On one desktop core (Zen 2), in
  double-precision math, an engine and its FE run at about 700× real time on noise, 150× with two stations in the
  passband and 56× with six; `tools/bench.sh` measures it.
- **Threads:** one instance (a `vail_api`, a `vail_fe` or a `vail_iq`) is used by one thread at a time, and separate
  instances can run on separate threads at once. They share only lookup tables, built by the first `API_New` and never
  written after, so let that call return before other threads use the engine (create the instances, or just one, before
  starting the threads). Channel ids are counted per instance: two instances can both have a channel 1.

```c
#include "vail.h"

vail_fe  *fe = vail_fe_new();          /* spectrum front end */
vail_api *h  = API_New();              /* decoder */
int16_t block[VAIL_HOP_SAMPLES];       /* 85 samples @ 8000 Hz */
float spectrum[VAIL_N_BINS];

while (read_audio(block)) {
    memcpy(spectrum, vail_fe_process(fe, block), sizeof spectrum);
    API_Feed(h, spectrum);
    /* host text update: drop API_DeleteCount(h) chars, then append
       API_CharAt(h, 0 .. API_CharCount(h)-1) */
}
API_Free(h);
vail_fe_free(fe);
```

There are also queries for state, pitch, SNR, WPM and channel count (`API_State`, `API_Pitch`,
`API_Snr`, `API_Wpm`, `API_ChannelCount`). `API_PitchLock(h, hz)` locks the pitch. Full text is
available with `vail_current_text` and `vail_channel_text`, and `vail_channel_chars` gives a channel's
text as `vail_char` records with each word's class (`VAIL_WORD_CALL` for a callsign, others for reports and
prosign words), so that a host can highlight callsigns. `vail_channel_dropped` says how
much of a channel's text a full message has dropped from its front. `vail_channel_confidence` says
how far a channel's keying is Morse, as a log-odds, so that a host can leave out speech, music and
data modes ([docs/engine-confidence.md](docs/engine-confidence.md)). Each `vail_char` carries a `confidence`, how sure the
decoder was of that letter, so that a host can fade the ones it guessed ([docs/char-confidence.md](docs/char-confidence.md)).
See `src/vail.h`.

For I/Q, `vail_iq_new(rate)` takes the place of `vail_fe` at the SDR's sample rate. Each `vail_iq_process` takes
`vail_iq_hop(q)` complex samples, a number that varies so that frames keep the 10.625 ms pace at any rate, and returns
the spectrum of the whole span, with FE's window and levels in bins 7.8125 Hz apart (or as near as the FFT's size
allows). Any `VAIL_N_BINS` consecutive bins of it are what `API_Feed` takes, so an engine decodes any 1 kHz of the span:
vail-cli gives each slice of the span its own.

## Architecture

There is one-way processing per frame. Timing feeds back from the element segmentation to the timing
statistics, which drive both the segmentation and the character decoder.

```
FE → BCM → for each channel: SIG { SPM → ENV → SEG ⇄ STA (⇄ SPD) → CVD → WRD } → MSG → API
```

| File | Stage |
| --- | --- |
| `fe.c` | 1024-point FFT front end, 128-bin power spectrum (7.8125 Hz bins) |
| `bcm.c` | band manager: peak map, noise floor, channel creation, merging, retirement, selection |
| `sigext.c` | spectrum matching, and the likelihood keying detector (noise, SNR, per-frame log-odds) |
| `seg.c`, `sta.c` | duration HMM segmentation and adaptive five-class timing model |
| `spd.c` | speed bank: fixed-speed duration models that catch a timing estimate that lost track; the Morse score, against models of keying that is not Morse |
| `cvd.c`, `lm_table.h` | character Viterbi decoder over the code table, character trigram (`tools/lmgen.py`) |
| `chr.c`, `wrd.c` | code table (and the reference element-to-character decoder), word-boundary Viterbi |
| `msg.c`, `api.c` | bounded, revisable messages and the host interface |
| `sig.c` | per-channel glue: carrier drops, re-decoding after learning and per over |

Behaviour tweaks are `*_TUNE_*` compile-time switches (`0` restores the reference behaviour). Use
`tools/ab.sh NAME "-DFLAG=..." --seeds 4` to measure one against the synthetic grid, or
`tools/weak.py --builds build,build/v_NAME` against the weak-signal grid.

## Accuracy

On the weak-signal grid (`tools/weak.py --full`, 4200 cases: 18–30 WPM, −4 to −14 dB SNR in 2500 Hz;
keyer and hand timing, Rayleigh fading, receiver filter, a neighbouring station, static crashes,
drift; QSO text and random groups):

| | before | now |
| --- | ---: | ---: |
| mean character error rate | 57.0 % | **21.4 %** |
| SNR for 10 % CER | −4.3 dB | **−8.9 dB** |
| SNR for 25 % CER | −6.5 dB | **−11.0 dB** |

On the original grid (`tools/eval.py --seeds 4`, 464 cases: 12–40 WPM, no noise to −3 dB SNR, jitter,
fading, interference, impulse noise, drift, short messages), the overall character error rate is
**0.2 %** (it was 3.7 %). Details and the changes behind these numbers are in
[docs/weak-signal.md](docs/weak-signal.md). An earlier head-to-head comparison with a related decoder
is in [docs/libmorsedec-comparison.md](docs/libmorsedec-comparison.md).

## Known limits

- **Close stations.** With one neighbour, stations of similar strength copy cleanly down to about 60 Hz apart, and a
  station 15 dB below its neighbour down to about 80 Hz. A station 15 dB down at 60 Hz is usually found only when its
  neighbour stops, and at 40 Hz the second station loses about one letter in ten. A station 8 dB or more below
  neighbours on both sides, within about 120 Hz, loses most of its text. See
  [docs/close-signals.md](docs/close-signals.md).
- **Band.** One engine searches for signals from about 280 to 1120 Hz. A host that wants a wider band can run one
  engine per slice of the spectrum, as `cli/src/band.c` does.

## Versions

The engine and vail-cli have separate version numbers, as MAJOR.MINOR.PATCH. The engine's is `VAIL_VERSION` in
`src/vail.h`, and a host built separately can ask for it with `vail_version()`. `vail-cli --version` gives its own and that
of the engine in it. While a major number is 0, a minor release may change the interface.

Binaries of vail-cli are on the [releases page](https://github.com/TheRealKamisama/vail-decoder/releases), tagged
`vail-cli-vX.Y.Z`.

## License

Copyright (C) 2026 TheRealKamisama

vail is free software: you can redistribute it and/or modify it under the terms of the GNU General
Public License as published by the Free Software Foundation, either version 3 of the License, or (at
your option) any later version. It is distributed in the hope that it will be useful, but WITHOUT ANY
WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See [LICENSE](LICENSE) for the full text.

Every source file carries an `SPDX-License-Identifier: GPL-3.0-or-later` line.
