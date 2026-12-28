# Vail against other CW decoders

Every decoder in the eleven-set comparison got the same files and a fresh start for each file, with no hint of pitch, speed or text.
One script scored them all. The aim was to beat every one that can be run, including on the test sets their own authors publish results for.

[The comparison as a page](https://therealkamisama.github.io/vail-decoder/versus.html) shows the same results with each decoder's copies
marked against what was sent. It is [versus.html](versus.html) here. Most of the test sets are the work of the authors of these decoders:
[Thanks](#thanks).

## In short

vail prints every station it hears, so its error rate depends on who picks the station. Both counts are given here:

- **vail picks by itself**: it gives one text, and nobody helps it. This is the count to compare decoders by, because most of the others
  give one text too.
- **you pick the station**: the text nearest to what was sent counts, as when somebody reads the list of a skimmer and decides whom to
  answer.

On the test halves, as the average of the eleven sets:

| | Errors per 100 characters |
| --- | ---: |
| **vail picks by itself** | **8.2** |
| **vail, you pick the station** | **6.4** |
| cwformer, the best of the others | 18.0 |

- **Clearly ahead of every other decoder on six sets, whoever picks:** weak and disturbed signals (synthetic: 6.6, the closest, modern_cw,
  has 22.3), contacts of two stations (0.02, cwformer 0.18), clips from the air with something added (paired: 20.3, morse_rs with all its
  channels 25.8), and the own sets of picw (0.7, picw 2.1), morsedecode (5.5, or 4.0 if you pick; morsedecode 12.0) and morseformer (3.6 or
  3.5, cw_decoder 17.2).
- **morse_rs's own set** is clearly won if you pick (6.8, morsedesk 11.9). If vail picks, it is level (11.3).
- **Level on three sets, whoever picks:** clips from the air (1.8, cwformer 2.3), real telegrams (71 errors, morse_rs 72) and the radio
  recordings of cwformer's locked test (40 errors, picw 39, cwformer 42).
- **cwformer's own set** is level if you pick (18.1 against 18.9) and lost if vail picks (31.7). It puts other signals beside the station
  that counts. cwformer was trained to leave those out, and vail cannot tell which one is meant.
- **Also behind:** with [another station on top](#by-what-was-added) vail often picks the wrong one, with [word spaces](#word-spaces)
  counted cwformer is better on clips from the air, and at 80 and 100 WPM picw is better on its own set (3 errors against 12, in 1,156
  characters).
- **Of 36 minutes without any Morse** vail-cli makes 136 symbols, deepcw 143, and the others 351 to 4167.

What "clearly ahead" and "level" mean is in [How sure the lead is](#how-sure-the-lead-is), and what this page said wrongly before 27
December 2026 in [Corrections](#corrections).

## The decoders

| Name | By | Source (commit) | Licence | What it says of itself |
| --- | --- | --- | --- | --- |
| cwformer | Harris Butler (parsimo2010) | [parsimo2010/CWformer](https://github.com/parsimo2010/CWformer) (6984759) | MIT | a wideband acoustic Conformer with CTC, "field v5" |
| morsedecode | Harris Butler (parsimo2010) | [parsimo2010/MorseDecode](https://github.com/parsimo2010/MorseDecode) (c5f6951) | MIT | follows one carrier and scores whole sequences of characters |
| deepcw | e04 | [e04/deepcw-engine](https://github.com/e04/deepcw-engine) (a0ec852) | MIT | a neural network |
| picw | pbrass and contributors | [pbrass/pi-cw](https://github.com/pbrass/pi-cw) (839a2b6) | Apache-2.0 | two small convolutional networks, several tones at once |
| morse_rs | navado and contributors | [navado/morse-rs](https://github.com/navado/morse-rs) (378674b) | MIT | a decoder library in Rust |
| morseformer | Sébastien Derhy (sderhy) and contributors | [sderhy/morseformer](https://github.com/sderhy/morseformer) (cbfd141) | Apache-2.0 | Conformer and RNN-T, v0.6.4; it has to be tuned to the pitch |
| morsedesk | manh2303code | [manh2303code/morsedesk](https://github.com/manh2303code/morsedesk) (3e11ae4) | proprietary, only measured | a neural network with language models |
| deepfist | Brent Crier (N9BC) | [n9bc/DeepFist](https://github.com/n9bc/DeepFist) (c394fb1) | GPL-3.0-or-later | CNN with CTC |
| modern_cw | SP9EPS | [SP9EPS/modern-cw-decoder](https://github.com/SP9EPS/modern-cw-decoder) (d303196) | Apache-2.0 | machine learning; its classic decoder is measured too |
| sherlock | NR5P | [NR5P/SherlockMorse](https://github.com/NR5P/SherlockMorse) (b0c7f18) | GPL-3.0-or-later | a skimmer for the receiver's audio |
| cw_decoder | BD6LBA (thunder719x) | [thunder719x/cw-decoder](https://github.com/thunder719x/cw-decoder) (37dd24c) | GPL-3.0-or-later | DSP rules and a CTC network |
| cw4i | JG1VPP and JS2FVO (nextzlog) | [nextzlog/cw4i](https://github.com/nextzlog/cw4i) (e6d1547) | MIT | every station in the audio band at once |
| libmorsedec | goodspeed34 | [goodspeed34/libmorsedec](https://github.com/goodspeed34/libmorsedec) (e2152c8) | GPL-3.0-or-later | several carriers, duration models and a word grammar (`morsedec` in `versus.py`) |
| ggmorse | Georgi Gerganov | [ggerganov/ggmorse](https://github.com/ggerganov/ggmorse) (7b4822a) | MIT | |
| fldigi | Dave Freese (W1HKJ), Mauri Niininen (AG1LE) and others | the CW receiver of [fldigi](https://sourceforge.net/projects/fldigi/) 4.2.13, from Debian's source | GPL-3.0-or-later | matched filter and best-match decoding |
| manta | Hagale Technologies | [HagaleTechnologies/manta](https://github.com/HagaleTechnologies/manta) (1bd1fc9) | MIT or Apache-2.0 | a wideband I/Q skimmer |
| csdr_skimmer | Marat Fayzullin (luarvique) | [luarvique/csdr-cwskimmer](https://github.com/luarvique/csdr-cwskimmer) (b1dc9e3) | GPL-3.0 | the skimmer of an OpenWebRX fork |
| multimon | Elias Önal and others, on multimon by Thomas Sailer | [EliasOenal/multimon-ng](https://github.com/EliasOenal/multimon-ng) (4b396ad) | GPL-2.0-or-later | |
| x6x00 | rongunn-hue, on work by Guru-RF and gdyuldin | [rongunn-hue/cw-decoder-lab](https://github.com/rongunn-hue/cw-decoder-lab) (4944284) | LGPL-2.1-or-later | the front end of the OpenX6X00 firmware with a beam search over words |
| old vail | TheRealKamisama | this repository, `main` d922c2f | GPL-3.0-or-later | the decoder before this one |

We tested CW Skimmer 2.1 on the 576 synthetic recordings through its Windows I/Q Recorder.
The [first run](cw-skimmer.md) added silence before and after each recording. The [second run](cw-skimmer-static.md)
used generated static and checked whether more time or a single worker helped. Its final Raw Text scores appear
in [the SNR table](#the-synthetic-set-by-snr). Both runs included vail on the corresponding recorder signal.

Not run, and so not beaten:

- **MRP40, CwGet** are closed programs for Windows. **Morse Expert** is a closed program for Android.
- **MorseNet** publishes no weights, and **VE3NEA's DeepCW** is a set of research notebooks.
- **ag1le/cwdecoder** (7108c43) and **cwvista** (6ed699e) were found on 2026-12-26, when this comparison was finished, and have not been
  run. Of `manta` there is a newer version than the one measured.
- **MorseAngel** and **RSCW** need to be told the speed (RSCW the pitch as well). **PicoRX** has no CW decoder in the version looked at.

Where a program had to be adapted:

- `cwformer` is the bundle of its release v0.5.0, whose code is at 35ef4d3.
- `fldigi`'s receive functions, filters and tables are its own; the program around them is not. Its input is brought to a normal level, and
  it hears each clip once before the pass that counts. It has to be tuned, so a script of ours looks for the pitch whose power swings most,
  from 200 to 3500 Hz. The best of four starting speeds counts.
- `morseformer` is tuned in the same way, but only from 400 to 1000 Hz. picw's set has stations from 310 to 1490 Hz. Searched as widely as
  for fldigi, morseformer has 65.86 there and not 76.72, so the script is to blame for a part of that.
- `morse_rs` gives one text, as its command is meant to be used. It can also print all its channels (`--channels all`). That is a row of its
  own, which has not been run on synthetic, qso and field.
- `manta` gets the audio as 12 kHz I/Q with the unused half of the band filled with noise.
- `deepcw` gives up on a clip shorter than one of its windows, so silence is added to those.
- Decoders that print several signals (`modern_cw`, `sherlock`, `cw4i`, `manta`, `csdr_skimmer`, and `morse_rs` with all its channels) are
  always scored on the text nearest the reference.
- All of them run in a container without network access (`tools/rivals/`).

## The sets

| Set | What it is | Files | Symbols | Minutes |
| --- | --- | ---: | ---: | ---: |
| field | on-air clips of 36 recordings, from MorseDecode's repository, with its references | 3528 / 4212 | 20,686 / 27,032 | 185 / 261 |
| synthetic | `tools/versus_sets.py syn`: nine conditions, 10 to −14 dB, 14 to 36 WPM | 576 / 576 | 14,242 / 14,022 | 166 / 164 |
| qso | two stations taking turns on nearly the same pitch | 120 / 120 | 9,396 / 9,085 | 103 / 99 |
| telegrams | IZ4KBW's recordings of telegrams ([telegrams.md](telegrams.md)) | 7 / 7 | 1,086 / 1,202 | 19 / 21 |
| home sets | made by the generators five other decoders' authors test with, in part with fewer files than theirs | 608 / 1244 | 19,267 / 34,879 | 272 / 481 |
| rf | the radio recordings of CWformer's locked test: three I/Q recordings from 7 and 14 MHz | – / 322 | 1,354 | 11 |
| paired | 43 on-air clips with noise, another station, another speed or uneven timing added, also from MorseDecode | – / 516 | 4,008 | 41 |
| no Morse | the first 120 s of 26 recordings with none: data modes, speech, music, static ([engine-confidence.md](engine-confidence.md)) | 26 | 0 | 36 |

Each set has a **dev** half, which vail was tuned on, and a **test** half, which was scored once, with the finished source. No recording is
in both halves, the synthetic halves share no sentence, name or seed, and the home sets' test halves use the seeds their authors report
with. vail was never run on rf and paired before that either. One exception: the regression runs of the last versions included
`tools/telegrams.py`, which reads all of the telegrams, so what vail makes of their test half had been seen before the end, though no
constant was set by it. The recordings without Morse were used to set the constants of its Morse score. Other decoders may have been trained
on any of this: the field clips are MorseDecode's own development data.

Two sets are closer to the tuning half than that sounds:

- **field**: eight of its recordings were made on 29 November 2026. Three of them are in the dev half and five, with 2907 of the 4212 clips,
  in the test half. On the other 1305 clips vail has 4.07, picw 4.82, deepcw 4.87 and cwformer 5.35.
- **paired**: 18 of the 43 clips it was made from are in the dev half of field, and so are the originals of 216 of its 516 files. On the
  other 300 files vail has 18.88, morse_rs with all its channels 23.81 and cwformer 25.49. All 43 are from days of which the dev half has
  clips.

The synthetic and qso sets are of vail's own making, with the kind of traffic its language model has learned from, if not the same
sentences. That favours it. The other station in the synthetic set always sends the same text, which `tools/weak.py` uses as well. The home
sets are there to balance that: their audio, texts and faults are those their authors chose.

Some home sets are smaller than their authors' own: picw's test half is the first 42 of its 150 and the first 18 of its 100 trials, and
morseformer's uses one seed for all seven strengths. They also send texts more than once: picw's 312 files have 60, morsedecode's 224 have
16, and morseformer's 280 have 20, of which 12 are in its dev half too, in other audio.

Some of the references are not certain, or not to be reached by anybody:

- A number of the field clips' and the telegrams' references do not say what is to be heard. That costs all decoders the same.
- CWformer's generator adds up the phase of its tone in single precision, so a station's pitch jumps now and then by up to 40 Hz in the
  middle of a letter. The set is scored as it comes, and once more with the phase in double precision ("cwformer, exact"), which does not
  count in the average. It also makes hand keying whose dashes are as short as its dots, which nobody could read.
- In the conditions of MorseDecode's set called "Receiver", the station moves to another pitch in the middle of the text.

## How it is scored

CER is edits over reference characters, in keyed symbols: letters, digits and punctuation, a prosign counting as one, spaces left out.
`versus.py` also prints CER+sp, which counts spaces as well, in the same text, and the share of files without an error in the letters.

On the telegrams the ends are free: what a decoder writes before and after the stretch nearest to the reference is not counted, because the
reference does not hold all that was sent. If it were, vail would have 145 errors and morse_rs 136, and not 71 and 72.

SNR is key-down power over the noise in 2500 Hz, as everywhere in this repository. Only the strengths that the page gives for clips of field
and paired are in 250 Hz, as MorseDecode measures them. Other projects count differently: deepcw's figures use the average power, cwformer's
the noise in the whole band at 16 kHz. Only figures from identical audio can be compared, so none of theirs are quoted here, but for one
check: CWformer's authors publish 3.20 % for cwformer and 5.17 % for morsedecode on the rf set, both with spaces, and this harness finds the
same 3.20 % and 5.17 %.

vail's two counts:

- **vail picks by itself.** On the first six sets this is the text of `vail_decode`, one engine: that of the signal it chose. The home sets
  are read with `vail-cli --all`, because many of their stations are outside the band that one engine hears. From its lines a rule makes one
  text, the loudest Morse at each moment: of the lines with a score of 1 or more (of all, if there are none), the loudest come first, and
  one is left out if more than 30 % of its time is covered by those before it. The rule was settled on the dev halves.
- **you pick the station.** On the home sets the text of vail-cli nearest to the reference counts: the lines of one, two or three stations,
  or of all, which are up to 93 texts for a file. Stations may be joined because senders in these sets move or answer each other. If only
  the text of a single station may count, the average is 7.50 and not 6.45. On the first six sets there is only the one text of
  `vail_decode`, so both counts are the same. Other skimmers' stations are not joined. What they would gain was tried on 60 to 76 files of
  each set: little, but for cw4i on qso (11.0 instead of 34.9).

## Results

CER in percent, spaces left out. In bold are the lowest of each column with vail picking by itself, and vail's own figures if they are as
low.

### Average

The eleven sets weigh the same.

| Decoder | Errors per 100 | with word spaces |
| --- | ---: | ---: |
| **vail, you pick the station** | **6.45** | **7.45** |
| **vail picks by itself** | **8.22** | **9.25** |
| cwformer | 18.00 | 20.19 |
| deepcw | 23.85 | 25.30 |
| morse_rs | 25.49 | 26.56 |
| morsedesk | 25.54 | 25.69 |
| sherlock | 26.38 | 26.75 |
| picw | 27.29 | 27.77 |
| morsedecode | 30.95 | 32.02 |
| cw_decoder | 31.28 | 33.85 |
| modern_cw | 36.29 | 36.37 |
| libmorsedec | 41.21 | 42.78 |
| cw4i | 41.23 | 42.19 |
| ggmorse | 43.63 | 46.20 |
| fldigi | 44.05 | 48.12 |
| morseformer | 50.48 | 52.97 |
| deepfist | 52.15 | 53.41 |
| x6x00 | 53.08 | 57.10 |
| old vail | 53.53 | 56.15 |
| fldigi at 18 WPM | 56.63 | 60.08 |
| modern_cw, classic | 64.42 | 69.06 |
| manta | 65.05 | 66.27 |
| csdr_skimmer | 74.15 | 74.18 |
| multimon | 79.34 | 80.17 |

vail is two programs here. Each of them alone on all eleven sets:

| vail on the eleven sets | vail picks by itself | you pick the station |
| --- | ---: | ---: |
| as in the other tables | 8.22 | 6.45 |
| `vail_decode` on all of them | 12.13 | – |
| `vail-cli --all` on all of them | 10.05 | 5.15 |
| `vail-cli` with its normal filter on all of them | 13.90 | 9.35 |

`--all` also shows what does not score as Morse. In each of these ways vail has fewer errors than the best of the others, which has 18.00.
But the rule that makes one text of vail-cli's lines was made for the home sets: on qso, telegrams and rf it is worse than the engine's own
choice (see the next table).

### Test halves

All nineteen have read all of the test halves.

|  | synthetic | qso | field | paired | telegrams | rf |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** | **6.59** | **0.02** | **1.82** | **20.33** | **5.91** | 2.95 |
| `vail-cli --all`, it picks | **6.18** | 3.03 | 2.46 | 21.33 | 14.23 | 10.56 |
| `vail-cli --all`, you pick | **6.13** | **0.00** | **1.51** | **6.11** | **5.66** | 3.99 |
| `vail-cli`, it picks | 8.50 | 3.03 | 4.91 | 35.50 | 14.23 | 18.98 |
| `vail-cli`, you pick | 8.50 | **0.00** | 4.03 | 20.56 | **5.66** | 11.67 |
| old vail | 26.91 | 2.95 | 65.54 | 91.02 | 80.78 | 46.31 |
| cwformer | 31.41 | 0.18 | 2.32 | 27.50 | 23.71 | 3.10 |
| deepcw | 38.26 | 0.20 | 2.45 | 38.52 | 7.57 | 5.76 |
| picw | 41.86 | 16.81 | 2.73 | 38.77 | 44.43 | **2.88** |
| morse_rs | 39.93 | 38.84 | 4.12 | 37.80 | 5.99 | 7.31 |
| morse_rs, all channels | – | – | – | 25.85 | 5.99 | 4.58 |
| morsedecode | 40.86 | 10.41 | 3.55 | 47.90 | 35.94 | 5.54 |
| modern_cw | 22.26 | 3.17 | 61.75 | 68.39 | 16.22 | 66.91 |
| modern_cw, classic | 75.24 | 12.25 | 73.32 | 95.98 | 48.17 | 76.81 |
| morsedesk | 27.36 | 7.01 | 17.10 | 33.13 | 57.74 | 14.18 |
| libmorsedec | 32.48 | 1.34 | 17.29 | 61.10 | 51.33 | 15.29 |
| sherlock | 43.40 | 10.14 | 10.11 | 39.40 | 17.80 | 27.92 |
| morseformer | 55.33 | 12.03 | 40.75 | 76.62 | 14.81 | 53.40 |
| cw_decoder | 26.67 | 30.34 | 21.21 | 39.55 | 14.14 | 30.35 |
| ggmorse | 62.21 | 6.71 | 19.25 | 66.14 | 30.70 | 19.50 |
| deepfist | 57.27 | 7.44 | 48.32 | 74.08 | 93.26 | 24.89 |
| fldigi | 73.18 | 20.54 | 23.79 | 65.69 | 33.69 | 25.70 |
| fldigi at 18 WPM | 76.64 | 24.41 | 47.10 | 81.71 | 38.10 | 53.40 |
| x6x00 | 51.86 | 3.42 | 74.40 | 88.15 | 14.06 | 73.12 |
| cw4i | 44.77 | 29.85 | 30.58 | 54.49 | 59.32 | 40.18 |
| manta | 70.85 | 22.73 | 56.49 | 90.99 | 61.40 | 97.19 |
| csdr_skimmer | 86.22 | 72.60 | 58.88 | 79.39 | 62.31 | 85.16 |
| multimon | 90.29 | 73.86 | 58.50 | 115.97 | 35.36 | 84.27 |

The home sets:

|  | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** picks by itself | **0.73** | **5.50** | **3.57** | **11.32** | 31.68 | 28.54 |
| **vail**, you pick the station | **0.73** | **4.04** | **3.54** | **6.83** | **18.14** | **13.97** |
| `vail_decode` | 32.73 | 9.13 | **3.41** | **6.88** | 43.71 | 31.84 |
| `vail-cli`, it picks | **0.73** | 6.47 | 10.53 | 17.33 | 32.67 | 30.22 |
| `vail-cli`, you pick | **0.73** | **5.08** | 10.53 | 12.93 | 23.10 | 21.63 |
| old vail | 61.66 | 42.17 | 47.15 | 42.06 | 82.26 | 78.27 |
| cwformer | 28.43 | 23.64 | 17.89 | 20.97 | **18.90** | **18.87** |
| deepcw | 52.66 | 22.54 | 24.19 | 31.50 | 38.76 | 38.60 |
| picw | 2.06 | 28.14 | 17.67 | 38.00 | 66.79 | 57.97 |
| morse_rs | 18.30 | 35.27 | 19.14 | 19.29 | 54.45 | 48.47 |
| morse_rs, all channels | 16.65 | 28.90 | 19.14 | 19.20 | 36.97 | – |
| morsedecode | 66.44 | 11.97 | 22.49 | 33.19 | 62.11 | 58.84 |
| modern_cw | 41.48 | 21.42 | 38.69 | 25.39 | 33.47 | 30.01 |
| modern_cw, classic | 85.86 | 70.84 | 59.96 | 58.51 | 51.66 | 50.01 |
| morsedesk | 10.29 | 23.76 | 40.51 | 11.87 | 37.96 | 39.08 |
| libmorsedec | 56.88 | 37.71 | 44.55 | 54.24 | 81.13 | 82.59 |
| sherlock | 16.53 | 33.55 | 26.41 | 19.51 | 45.36 | 39.54 |
| morseformer | 76.72 | 48.78 | 32.33 | 69.52 | 74.95 | 75.97 |
| cw_decoder | 33.74 | 31.08 | 17.17 | 25.85 | 73.98 | 74.85 |
| ggmorse | 49.92 | 52.14 | 36.56 | 54.66 | 82.13 | 81.69 |
| deepfist | 82.73 | 42.31 | 31.27 | 52.79 | 59.31 | 60.27 |
| fldigi | 28.93 | 60.19 | 44.77 | 48.66 | 59.38 | 57.43 |
| fldigi at 18 WPM | 60.82 | 65.01 | 47.06 | 56.73 | 71.90 | 68.36 |
| x6x00 | 53.25 | 51.46 | 59.21 | 49.48 | 65.44 | 64.16 |
| cw4i | 32.85 | 37.37 | 40.73 | 30.28 | 53.11 | 36.53 |
| manta | 48.12 | 78.02 | 51.60 | 66.79 | 71.39 | 69.08 |
| csdr_skimmer | 73.39 | 70.38 | 63.75 | 84.01 | 79.50 | 79.48 |
| multimon | 85.75 | 71.12 | 61.09 | 95.28 | 101.23 | 101.67 |

On cwformer's set vail's two counts are far apart. Its generator lets up to four senders follow each other, each on a pitch of its own, and
puts up to three other signals beside them, up to 80 % as strong and keyed at random with proper dots and dashes. vail reads those as the
letters they make. Choosing by the score, by the level or against lines made of few different letters gave 17 to 25 % on the dev half, where
cwformer has 15 %.

Without `--all`, vail-cli hides what does not score as Morse, and with it random letters, odd keying and some of the weakest signals of
these sets. Many clips of rf are only a few letters long, which is too short for a score of 1.

Some of these results are from a second run on other machines, on 26 and 27 December 2026: cw_decoder, deepfist and csdr_skimmer on every
set, morsedesk on all but synthetic, modern_cw on all but synthetic and qso, morseformer on all but telegrams and its own, cw4i on field and
cwformer's, cwformer on the 3412 clips of field and the 118 files of morse_rs's set that it had not read, four more decoders on "cwformer,
exact", five on the recordings without Morse, morse_rs with all its channels, and old vail where it was missing. That run also repeated the
first one. vail's 7223 texts were all the same, and so were 93,364 of the others' 93,765 (99.6 %). The rest are texts of libmorsedec,
sherlock and x6x00 that depend on the system's libraries. There the first run counts.

### How sure the lead is

| Set | vail | Closest rival | It has more by (95 %) | vail is |
| --- | ---: | ---: | ---: | ---: |
| synthetic | 6.59 | modern_cw, 22.26 | +15.67 (+14.11 … +17.28) | ahead |
| qso | 0.02 | cwformer, 0.18 | +0.15 (+0.07 … +0.25) | ahead |
| field | 1.82 | cwformer, 2.32 | +0.50 (−2.50 … +1.85) | level |
| paired | 20.33 | morse_rs, all channels, 25.85 | +5.51 (+0.79 … +10.02) | ahead |
| telegrams | 5.91 | morse_rs, 5.99 | +0.08 (−0.72 … +1.10) | level |
| rf | 2.95 | picw, 2.88 | −0.07 (−2.24 … +2.60) | level |
| picw, vail picks | 0.73 | picw, 2.06 | +1.33 (+0.48 … +2.27) | ahead |
| picw, you pick | 0.73 | picw, 2.06 | +1.33 (+0.48 … +2.27) | ahead |
| morsedecode, vail picks | 5.50 | morsedecode, 11.97 | +6.47 (+3.75 … +9.02) | ahead |
| morsedecode, you pick | 4.04 | morsedecode, 11.97 | +7.93 (+5.94 … +10.02) | ahead |
| morseformer, vail picks | 3.57 | cw_decoder, 17.17 | +13.60 (+10.48 … +16.96) | ahead |
| morseformer, you pick | 3.54 | cw_decoder, 17.17 | +13.63 (+10.52 … +17.00) | ahead |
| morse_rs, vail picks | 11.32 | morsedesk, 11.87 | +0.55 (−3.45 … +4.24) | level |
| morse_rs, you pick | 6.83 | morsedesk, 11.87 | +5.04 (+2.48 … +7.75) | ahead |
| cwformer, vail picks | 31.68 | cwformer, 18.90 | −12.78 (−17.89 … −8.26) | behind |
| cwformer, you pick | 18.14 | cwformer, 18.90 | +0.76 (−1.46 … +3.03) | level |
| cwformer, exact, vail picks | 28.54 | cwformer, 18.87 | −9.67 (−18.99 … −3.10) | behind |
| cwformer, exact, you pick | 13.97 | cwformer, 18.87 | +4.91 (+2.81 … +7.13) | ahead |

The interval holds 95 % of 4000 resamplings. What belongs together is drawn together: the 19 groups of recordings of field, the 10
recordings that paired was made from, the 3 recordings of rf, and files elsewhere. vail is

- **ahead** if the interval is above zero against every other decoder, and not only against the one with the lowest CER,
- **behind** if it is below zero against one of them,
- **level** if neither is so. That means that these recordings do not decide it, not that the two are equally good.

The table shows the closest rival: of those that are not clearly behind, or if all are, of all. If texts that a home set sends more than
once are drawn together too, nothing changes in the last column.

### By what was added

An average hides where vail is weak. These are the clips of paired by what was added to them, for vail, the decoders that are better in one
of the columns, and deepcw:

|  | noise | another station | speed or timing |
| --- | ---: | ---: | ---: |
| **vail** | 14.57 | 43.56 | 5.21 |
| morse_rs, all channels | 62.28 | 6.66 | 19.34 |
| cwformer | 50.20 | 27.84 | 13.59 |
| morse_rs | 58.68 | 40.12 | 23.41 |
| deepcw | 37.82 | 56.44 | 24.61 |
| sherlock | 74.65 | 14.00 | 38.56 |
| cw4i | 93.81 | 30.09 | 50.42 |

With another station on top, vail often follows that one: of the 43 clips where it is as strong as the right one, vail makes 156 errors in
334 symbols, and 290 where it is 6 dB stronger. It does hear the right one: with `vail-cli --all` and you picking, the 172 clips have 0.75.

### File by file

In how many files vail has fewer errors, and in how many the other. The rest are copied equally well, most of them without an error. vail
picks by itself.

| Decoder | synthetic | qso | field | paired | telegrams | rf | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cwformer | 333 : 6 | 13 : 1 | 219 : 135 | 202 : 86 | 7 : 0 | 21 : 12 | 153 : 4 | 126 : 10 | 74 : 1 | 133 : 13 | 50 : 131 | 66 : 97 |
| deepcw | 352 : 6 | 14 : 1 | 246 : 135 | 239 : 64 | 4 : 2 | 42 : 8 | 217 : 2 | 126 : 12 | 95 : 0 | 143 : 11 | 94 : 84 | 108 : 61 |
| picw | 412 : 2 | 73 : 0 | 207 : 146 | 220 : 37 | 7 : 0 | 24 : 11 | 27 : 15 | 127 : 9 | 69 : 0 | 137 : 16 | 132 : 59 | 138 : 37 |
| morse_rs | 343 : 4 | 99 : 0 | 265 : 142 | 207 : 33 | 2 : 2 | 54 : 11 | 76 : 6 | 126 : 9 | 72 : 0 | 89 : 27 | 122 : 60 | 126 : 42 |
| morse_rs, all channels | – | – | – | 176 : 86 | 2 : 2 | 39 : 13 | 74 : 7 | 118 : 9 | 72 : 0 | 88 : 27 | 103 : 78 | – |
| morsedecode | 508 : 2 | 115 : 0 | 324 : 139 | 254 : 29 | 7 : 0 | 47 : 8 | 222 : 3 | 99 : 16 | 107 : 0 | 171 : 15 | 136 : 48 | 151 : 34 |
| modern_cw | 464 : 12 | 119 : 0 | 4166 : 12 | 446 : 43 | 7 : 0 | 312 : 2 | 310 : 1 | 207 : 14 | 278 : 0 | 216 : 11 | 110 : 71 | 123 : 55 |
| modern_cw, classic | 549 : 2 | 120 : 0 | 4182 : 10 | 453 : 35 | 7 : 0 | 312 : 2 | 310 : 0 | 222 : 2 | 279 : 0 | 217 : 10 | 149 : 42 | 160 : 32 |
| morsedesk | 427 : 7 | 61 : 0 | 1279 : 57 | 220 : 50 | 7 : 0 | 91 : 8 | 63 : 9 | 107 : 12 | 140 : 0 | 69 : 37 | 97 : 85 | 117 : 58 |
| libmorsedec | 397 : 3 | 44 : 0 | 1733 : 69 | 313 : 31 | 7 : 0 | 94 : 8 | 251 : 0 | 150 : 2 | 278 : 1 | 175 : 11 | 174 : 17 | 174 : 14 |
| sherlock | 393 : 5 | 97 : 0 | 962 : 91 | 216 : 80 | 6 : 0 | 195 : 4 | 83 : 6 | 140 : 6 | 93 : 0 | 90 : 30 | 128 : 58 | 138 : 44 |
| morseformer | 484 : 2 | 108 : 0 | 3856 : 40 | 429 : 26 | 7 : 0 | 273 : 5 | 282 : 1 | 192 : 3 | 203 : 0 | 196 : 7 | 167 : 27 | 177 : 20 |
| cw_decoder | 498 : 4 | 87 : 0 | 1416 : 70 | 257 : 43 | 4 : 2 | 198 : 5 | 123 : 6 | 143 : 8 | 92 : 1 | 123 : 20 | 149 : 41 | 158 : 25 |
| ggmorse | 534 : 1 | 112 : 0 | 2276 : 63 | 393 : 31 | 7 : 0 | 177 : 8 | 202 : 1 | 167 : 5 | 156 : 0 | 196 : 11 | 178 : 21 | 179 : 18 |
| deepfist | 481 : 5 | 117 : 0 | 2508 : 53 | 392 : 52 | 7 : 0 | 156 : 7 | 290 : 0 | 182 : 15 | 139 : 0 | 200 : 11 | 161 : 33 | 170 : 23 |
| fldigi | 526 : 2 | 110 : 0 | 2461 : 50 | 353 : 48 | 7 : 0 | 241 : 7 | 168 : 3 | 171 : 3 | 277 : 0 | 175 : 12 | 129 : 58 | 146 : 32 |
| fldigi at 18 WPM | 536 : 1 | 117 : 0 | 3973 : 26 | 419 : 25 | 7 : 0 | 292 : 4 | 258 : 2 | 181 : 3 | 277 : 0 | 192 : 12 | 147 : 39 | 162 : 21 |
| x6x00 | 525 : 3 | 90 : 0 | 4182 : 8 | 450 : 47 | 5 : 1 | 312 : 2 | 310 : 0 | 222 : 1 | 278 : 0 | 215 : 11 | 159 : 31 | 171 : 23 |
| cw4i | 380 : 6 | 94 : 0 | 2364 : 46 | 300 : 62 | 7 : 0 | 252 : 3 | 142 : 4 | 147 : 10 | 230 : 0 | 147 : 15 | 150 : 35 | 133 : 39 |
| manta | 476 : 2 | 84 : 0 | 3505 : 26 | 402 : 42 | 7 : 0 | 311 : 0 | 215 : 1 | 193 : 2 | 176 : 0 | 190 : 10 | 151 : 38 | 163 : 22 |
| csdr_skimmer | 572 : 3 | 120 : 0 | 4161 : 20 | 436 : 63 | 7 : 0 | 312 : 1 | 310 : 0 | 210 : 2 | 278 : 1 | 217 : 9 | 178 : 20 | 181 : 19 |
| multimon | 574 : 1 | 120 : 0 | 4154 : 27 | 447 : 34 | 7 : 0 | 311 : 4 | 308 : 2 | 186 : 2 | 279 : 0 | 222 : 5 | 184 : 14 | 189 : 8 |

### Word spaces

The same test halves with the spaces between words counted:

|  | synthetic | qso | field | paired | telegrams | rf | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** picks by itself | 5.86 | 0.03 | 3.98 | 20.21 | 12.17 | 3.53 | 0.63 | 5.36 | 3.42 | 10.87 | 35.64 | 32.03 |
| **vail**, you pick the station | 5.86 | 0.03 | 3.98 | 20.21 | 12.17 | 3.53 | 0.63 | 4.02 | 3.37 | 6.71 | 21.48 | 16.33 |
| best of the others | modern_cw 21.39 | cwformer 0.14 | cwformer 3.09 | morse_rs, all channels 27.71 | morse_rs 12.17 | picw 2.81 | picw 1.92 | morsedecode 11.58 | picw 17.13 | morsedesk 11.49 | cwformer 24.52 | cwformer 24.50 |

On field cwformer is better, and so is picw by a hair (3.97). vail's weak point is the space it writes where a hand pauses inside a word, as
in `WA6 MOW`. In the clips of the field dev half whose letters it has right, 5.3 % as many spaces as were sent are too many and 2.7 % are
missing; picw has 1.7 % and 4.1 %.

### The synthetic set by SNR

The [README chart](../README.md#against-other-decoders) shows vail, its older decoder, the nine best rivals on this set
from the [eleven-set comparison](versus.html) and CW Skimmer 2.1. vail has the fewest errors at each of these strengths
and in each of the set's nine conditions.

| SNR, dB | 10 | 0 | −4 | −6 | −8 | −10 | −12 | −14 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** | 0.6 | 0.7 | 1.4 | 2.0 | 3.8 | 5.2 | 10.9 | 28.9 |
| old vail | 7.4 | 9.9 | 12.2 | 13.2 | 19.1 | 27.9 | 52.4 | 74.5 |
| modern_cw | 5.5 | 6.7 | 7.7 | 9.0 | 14.3 | 22.3 | 45.2 | 68.7 |
| cw_decoder | 6.7 | 8.2 | 9.1 | 10.3 | 16.1 | 29.9 | 54.7 | 79.7 |
| morsedesk | 2.1 | 3.7 | 8.4 | 8.9 | 15.9 | 37.0 | 55.6 | 88.7 |
| cwformer | 1.2 | 2.9 | 5.1 | 7.9 | 18.0 | 42.2 | 79.8 | 95.4 |
| libmorsedec | 4.4 | 5.6 | 10.8 | 18.7 | 24.9 | 33.7 | 72.2 | 91.0 |
| deepcw | 2.8 | 5.5 | 7.9 | 12.5 | 33.0 | 70.2 | 83.4 | 91.5 |
| morse_rs | 1.4 | 2.6 | 6.9 | 12.3 | 30.7 | 56.7 | 109.7 | 100.0 |
| morsedecode | 9.6 | 11.6 | 18.9 | 33.6 | 40.1 | 51.3 | 73.7 | 89.2 |
| picw | 2.8 | 8.0 | 13.9 | 19.9 | 33.7 | 59.5 | 93.1 | 105.0 |
| CW Skimmer 2.1* | 1.3 | 2.7 | 6.0 | 14.9 | 33.6 | 49.5 | 69.0 | 86.3 |

\* CW Skimmer used a [recorder version of the test set](cw-skimmer-static.md#signal-strength-and-conditions).
We resampled the same 576 recordings from 8 to 6 kHz and added one second of generated static before each clip and four after.

### Dev halves

These are the halves that vail was tuned on, as they were scored then. \*: on a random sample of 800 clips, the same for every decoder that
has one.

| | field | synthetic | qso | telegrams | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** picks by itself | **0.84** | **5.46** | **0.10** | **6.17** | **0.76** | **3.43** | **4.91** | 8.68 | 24.73 | 22.45 |
| **vail**, you pick the station | **0.84** | **5.46** | **0.10** | **6.17** | **0.76** | **3.43** | **4.91** | **6.00** | 15.90 | **13.59** |
| old vail | 64.68\* | 26.04 | 2.92 | 74.40 | – | – | – | – | – | – |
| cwformer | 0.88\* | 30.97 | 0.13 | 16.30 | 25.71 | 21.98 | 18.21 | 21.23 | **15.19** | 14.67 |
| morsedecode | 1.42 | 39.76 | 9.50 | 36.37 | 64.94 | 11.61 | 19.82 | 33.96 | 59.91 | – |
| deepcw | 1.85 | 37.64 | 0.21 | 7.64 | 62.94 | 24.62 | 25.00 | 31.35 | 34.14 | – |
| picw | 1.30 | 41.90 | 12.92 | 38.86 | 2.41 | 26.89 | 16.61 | 40.54 | 58.14 | – |
| morse_rs | 2.73 | 37.84 | 38.94 | 6.63 | 18.06 | 33.79 | 18.57 | 19.22 | 44.85 | – |
| morseformer | 45.07\* | 55.70 | 13.27 | 16.21 | 84.00 | 48.79 | 29.64 | 70.14 | 70.87 | – |
| modern_cw | 66.39\* | 22.06 | 2.69 | 24.95 | – | – | – | – | – | – |
| morsedesk | 9.85\* | 27.61 | 7.51 | 52.76 | – | – | – | – | – | – |
| libmorsedec | 11.48\* | 31.47 | 1.15 | 36.00 | – | – | – | – | – | – |
| sherlock | 6.96 | 41.95 | 9.48 | 18.97 | – | – | – | – | – | – |
| cw_decoder | 22.81\* | 27.13 | 33.09 | 24.49 | – | – | – | – | – | – |
| cw4i | 37.40\* | 45.27 | 32.65 | 49.72 | – | – | – | – | – | – |
| fldigi | 19.44\* | 72.04 | 20.64 | 31.22 | – | – | – | – | – | – |
| fldigi at 18 WPM | 43.53\* | 75.91 | 24.28 | 33.70 | – | – | – | – | – | – |
| x6x00 | 76.57\* | 51.10 | 3.67 | – | – | – | – | – | – | – |
| deepfist | 39.99\* | 57.08 | 7.06 | – | – | – | – | – | – | – |
| ggmorse | 14.56\* | 60.62 | 7.33 | – | – | – | – | – | – | – |
| manta | 58.77\* | 71.30 | 22.91 | 73.39 | – | – | – | – | – | – |
| csdr_skimmer | 53.96\* | 86.81 | 73.48 | – | – | – | – | – | – | – |
| multimon | 59.51\* | 90.75 | 72.75 | – | – | – | – | – | – | – |
| modern_cw, classic | 79.14\* | 75.86 | 9.43 | – | – | – | – | – | – | – |

### False text

The first two minutes of 26 recordings without Morse, 36 minutes in all: what each decoder writes, and for how many of the recordings.
vail-cli as it is used, with all that it prints; of others that print several texts the longest. The engine alone (`vail_decode`) shows its
best channel whatever it scores.

|  | Symbols | A minute | Recordings |
| --- | ---: | ---: | ---: |
| vail-cli | 136 | 3.8 | 4 |
| deepcw | 143 | 4.0 | 18 |
| deepfist | 351 | 9.7 | 22 |
| fldigi at 18 WPM | 369 | 10.2 | 25 |
| vail_decode | 444 | 12.3 | 24 |
| morsedesk | 488 | 13.5 | 6 |
| morse_rs | 552 | 15.3 | 8 |
| cw_decoder | 615 | 17.0 | 16 |
| cwformer | 653 | 18.0 | 23 |
| modern_cw | 744 | 20.6 | 25 |
| libmorsedec | 745 | 20.6 | 21 |
| morseformer | 760 | 21.0 | 26 |
| old vail_decode | 850 | 23.5 | 23 |
| csdr_skimmer | 955 | 26.4 | 25 |
| fldigi | 1001 | 27.7 | 26 |
| sherlock | 1066 | 29.5 | 22 |
| ggmorse | 1187 | 32.8 | 25 |
| multimon | 2373 | 65.6 | 25 |
| modern_cw, classic | 2507 | 69.3 | 25 |
| manta | 2563 | 70.8 | 19 |
| x6x00 | 3028 | 83.7 | 26 |
| morsedecode | 3225 | 89.1 | 26 |
| cw4i | 3363 | 92.9 | 19 |
| picw | 4167 | 115.2 | 21 |

vail-cli and deepcw are too close to call (the difference is 7 symbols, −195 to +184 with 95 %), and vail-cli's filter was set with these
recordings. The other side of it: with `--all` vail-cli prints 17,748 symbols of these, so that is no way to leave it running.

## The released version

vail 1.0.0 was run again on 2026-12-26 on the files of all the test halves and on the recordings without Morse, 7223 in all. It writes the
same text as the version that was scored in every one of them. That is a check of the release, not a second score. The second run built it
once more on other machines, with the same result.

## Corrections

An audit on 26 and 27 December 2026 ran everything again and scored it with code of its own. The numbers held, but not all that was said
about them. Until 27 December 2026 this page

- said that vail was **ahead on eight sets of eleven**. It is seven if you pick the station, and six if vail picks. The lead had only been
  tested against one rival for each set, and on field the recordings of one day had counted as independent. Drawn together, they leave no
  clear lead there over cwformer, deepcw, picw and morsedecode.
- gave the count where **you pick the station** as the main one. Now both have a name, and the one where vail picks by itself comes first.
- had **gaps**: eight decoders had not read all of the test halves. Among them are the closest rivals on morseformer's set (cw_decoder) and
  on morse_rs's (morsedesk).
- had run **morse_rs** for one text only. With all its channels it is the closest rival on paired, with 25.85 and not 37.80.
- said that no recording **session** is in both halves, which is not so for field and paired ([The sets](#the-sets)).
- said that fldigi and morseformer were **given the pitch**. A script looks for it in the audio, and for morseformer not widely enough.

The scripts counted a decoder that fails on a file as one that hears nothing. They stop now and name the file.

## Reproducing

```sh
tools/rivals/docker/build.sh RIVALS                                                    # the containers, and the decoders that are programs
python3 tools/versus_sets.py syn SETS; python3 tools/versus_sets.py qso SETS          # need build/cwgen
python3 tools/versus_sets.py field RIVALS/MorseDecode/benchmarks/cw SETS              # and paired
python3 tools/versus_sets.py telegrams AUDIO SETS                                     # AUDIO: tools/telegrams.py AUDIO --fetch
python3 tools/rivals/home.py RIVALS SETS/home                                         # the home sets, by the rivals' own generators
python3 tools/versus.py SETS/field-dev.jsonl --dec build,picw,morsedecode --rivals RIVALS --test
python3 tools/versus_page.py SETS --eng build --cli cli/build --tables                # versus.html, and the tables here, from the kept transcripts
```

`tools/versus_sets.py` explains the sets `rf` and `nomorse` too, which are cut from recordings that have to be fetched first. The rivals'
sources and models are not in this repository; `RIVALS` is a directory of clones at the commits above, and the header of `build.sh` lists
what else it has to hold. The containers take the libraries that their system has on the day they are built, so a few texts may differ.
`tools/versus_page.py --more` adds the answers of a second run, as was done here. `tools/versus_page.py --again` redoes the page's text and
its CW Skimmer section, and leaves the rest of its data as it is.

## Thanks

This comparison stands on the work of others. Thank you to the authors of the nineteen decoders [above](#the-decoders) for publishing code
that can be run and read, most of it with models, tests and results. Thank you also to **Alex Shovkoplyas (VE3NEA, Afreet Software)** for
[CW Skimmer](https://www.dxatlas.com/CwSkimmer/), whose free trial made its two runs ([first](cw-skimmer.md), [second](cw-skimmer-static.md)) possible.

**Eight of the eleven test sets are theirs as well.** They are what makes this a fair test, because a decoder that is only measured on sets
of its own maker proves little:

- **Harris Butler (parsimo2010)**: the clips from the air in
  [MorseDecode](https://github.com/parsimo2010/MorseDecode/tree/main/benchmarks/cw) with their reviewed texts (field), the same with
  something added (paired), the locked radio test of
  [CWformer](https://github.com/parsimo2010/CWformer/tree/master/benchmarks/local-carriers) with its references (rf), and the generators of
  both projects' own sets.
- **pbrass and contributors** ([pi-cw](https://github.com/pbrass/pi-cw)), **navado and contributors**
  ([morse-rs](https://github.com/navado/morse-rs)) and **Sébastien Derhy** ([morseformer](https://github.com/sderhy/morseformer)): the
  generators that they measure their own decoders with.

And to those who recorded what is in the sets:

- [DK3QN](https://www.dk3qn.com/wfSDRwav.htm), [PE0FKO](https://pe0fko.nl/IQRec/) and [KC2LRC](https://zenodo.org/records/858422): the I/Q
  recordings of rf.
- IZ4KBW: the telegrams, from a public archive of CW recordings, each with a photo of the form ([telegrams.md](telegrams.md)).
- The people who share their recordings on [Freesound](https://freesound.org): those without Morse. All are named with their licences in
  [engine-confidence.md](engine-confidence.md#the-recordings).

None of their code, models or recordings is in this repository.
