# Vail against other CW decoders

Every decoder here got the same files: no pitch, no speed, no hint of the text, a fresh start for each file. All of them were scored by
the same script. The aim was to beat every one that can be run, including on the test sets their own authors publish results for.

[The comparison as a page](https://therealkamisama.github.io/vail-decoder/versus.html) shows the same results with each decoder's copies
marked against what was sent. It is [versus.html](versus.html) here.

## In short

On the locked test halves, in errors per 100 characters:

- **Far ahead** on weak and disturbed signals (synthetic: 6.6, the next best, modern_cw, has 22.3), on contacts of two stations (0.02 against
  cwformer's 0.18), on clips from the air with something added (paired: 20.3 against cwformer's 27.5), and on the sets that four other authors
  test their own decoders with: picw's (0.7 against 2.1), morsedecode's (4.0 against 12.0), morseformer's (3.5 against picw's 17.7) and morse_rs's (6.8
  against 19.3).
- **Ahead** on clips from the air: 1.8, deepcw has 2.5, and so has cwformer on a sample. That is in the letters. With word spaces counted it is
  level with picw there (4.0 each) and behind cwformer ([Word spaces](#word-spaces)).
- **Level** on recordings of real telegrams (71 errors, morse_rs 72) and on the radio recordings of cwformer's locked test (40 errors, picw 39,
  cwformer 42).
- **cwformer's own set is not won outright.** vail reads its stations at least as well (18.1 against 18.9, and 14.0 against 18.9 with a fault of the
  generator mended), but prints what else is keyed beside them too. If it has to give one text, it has 31.7, and cwformer, which was trained to
  leave that out, is better.
- **Of 36 minutes without any Morse** vail-cli makes 136 symbols, deepcw 143, and the others 369 to 4167.

## The decoders

| Name | Source (commit) | What it says of itself |
| --- | --- | --- |
| cwformer | parsimo2010/CWformer (6984759) | a wideband acoustic Conformer with CTC, "field v5" |
| morsedecode | parsimo2010/MorseDecode (c5f6951) | follows one carrier and scores whole sequences of characters |
| deepcw | e04/deepcw-engine (a0ec852) | a neural network |
| picw | pbrass/pi-cw (839a2b6) | two small convolutional networks, several tones at once |
| morse_rs | navado/morse-rs (378674b) | a decoder library in Rust |
| morseformer | sderhy/morseformer (cbfd141) | Conformer and RNN-T, v0.6.4; it does not look for the pitch, so it is told |
| morsedesk | manh2303code/morsedesk (3e11ae4) | a neural network with language models; proprietary, only measured |
| deepfist | n9bc/DeepFist (c394fb1) | CNN with CTC |
| modern_cw | SP9EPS/modern-cw-decoder (d303196) | machine learning; its classic decoder is measured too |
| sherlock | NR5P/SherlockMorse (b0c7f18) | a skimmer for the receiver's audio |
| cw_decoder | thunder719x/cw-decoder (37dd24c) | DSP rules and a CTC network |
| cw4i | nextzlog/cw4i (e6d1547) | every station in the audio band at once |
| libmorsedec | goodspeed34/libmorsedec (e2152c8) | several carriers, duration models and a word grammar (`morsedec` in `versus.py`) |
| ggmorse | ggerganov/ggmorse (7b4822a) | |
| fldigi | the CW receiver of fldigi, from Debian's source | matched filter and best-match decoding |
| manta | HagaleTechnologies/manta (1bd1fc9) | a wideband I/Q skimmer |
| csdr_skimmer | luarvique/csdr-cwskimmer (b1dc9e3) | the skimmer of an OpenWebRX fork |
| multimon | EliasOenal/multimon-ng (4b396ad) | |
| x6x00 | rongunn-hue/cw-decoder-lab (4944284) | the front end of the OpenX6X00 firmware with a beam search over words |
| old vail | this repository, `main` d922c2f | the decoder before this one |

Not run, and so not beaten:

- **CW Skimmer, MRP40, CwGet**: closed programs for Windows. **Morse Expert**: closed, for Android.
- **MorseNet** publishes no weights, and **VE3NEA's DeepCW** is a set of research notebooks.
- **ag1le/cwdecoder** (7108c43) and **cwvista** (6ed699e) were found on 2026-12-26, when this comparison was finished, and have not been run.
  Of `manta` there is a newer version than the one measured.
- **MorseAngel** and **RSCW** need to be told the speed (RSCW the pitch as well). **PicoRX** has no CW decoder in the version looked at.

Where a program had to be adapted:

- `fldigi`'s receive functions, filters and tables are its own; the program around them is not. Its input is brought to a normal level, it hears
  each clip once before the pass that counts, it is given the pitch whose power swings most, and the best of four starting speeds counts.
- `manta` gets the audio as 12 kHz I/Q with the unused half of the band filled with noise.
- `deepcw` gives up on a clip shorter than one of its windows, so silence is added to those.
- Decoders that print several signals (`morse_rs`, vail) are scored on the text nearest the reference.
- All of them run in a container without network access (`tools/rivals/`).

## The sets

| Set | What it is | Files | Symbols | Minutes |
| --- | --- | ---: | ---: | ---: |
| field | on-air clips of 36 recordings, from MorseDecode's repository, with its references | 3528 / 4212 | 20,686 / 27,032 | 185 / 261 |
| synthetic | `tools/versus_sets.py syn`: nine conditions, 10 to −14 dB, 14 to 36 WPM | 576 / 576 | 14,242 / 14,022 | 166 / 164 |
| qso | two stations taking turns on nearly the same pitch | 120 / 120 | 9,396 / 9,085 | 103 / 99 |
| telegrams | IZ4KBW's recordings of telegrams ([telegrams.md](telegrams.md)) | 7 / 7 | 1,086 / 1,202 | 19 / 21 |
| home sets | made by the generators five other decoders' authors test with, unchanged | 608 / 1244 | 19,267 / 34,879 | 272 / 481 |
| rf | the radio recordings of CWformer's locked test: three I/Q recordings from 7 and 14 MHz | – / 322 | 1,354 | 11 |
| paired | 43 on-air clips with noise, another station, another speed or uneven timing added, also from MorseDecode | – / 516 | 4,008 | 41 |
| no Morse | the first 120 s of 26 recordings with none: data modes, speech, music, static ([engine-confidence.md](engine-confidence.md)) | 26 | 0 | 36 |

Each set has a **dev** half, which vail was tuned on, and a **test** half, which was scored once, with the finished source. No recording session is in
both halves, the synthetic halves share no sentence, name or seed, and the home sets' test halves use the seeds their authors report with.
vail was never run on rf and paired before that either. One exception: the regression runs of the last versions included `tools/telegrams.py`,
which reads all of the telegrams, so what vail makes of their test half had been seen before the end, though no constant was set by it. The recordings without Morse were used to set the constants of its Morse score.
Other decoders may have been trained on any of this: the field clips are MorseDecode's own development data.

The synthetic and qso sets are of vail's own making, with the kind of traffic its language model has learned from, if not the same sentences. That
favours it. The home sets are there to balance that: their audio, texts and faults are those their authors chose.

Some of the references are not certain, or not to be reached by anybody:

- A number of the field clips' and the telegrams' references do not say what is to be heard. That costs all decoders the same.
- CWformer's generator adds up the phase of its tone in single precision, so a station's pitch jumps now and then by up to 40 Hz in the middle of
  a letter. The set is scored as it comes, and once more with the phase in double precision ("cwformer, exact"). It also makes hand keying whose
  dashes are as short as its dots, which nobody could read.
- In the conditions of MorseDecode's set called "Receiver", the station moves to another pitch in the middle of the text.

## How it is scored

CER is edits over reference characters, in keyed symbols: letters, digits and punctuation, a prosign counting as one, spaces left out. `versus.py`
also prints CER+sp, which counts spaces as well, and the share of files without an error in the letters. SNR is key-down power over the noise in 2500 Hz, as everywhere in this
repository. Other projects count differently: deepcw's figures use the average power, cwformer's the noise in the whole band at 16 kHz. Only figures from
identical audio can be compared, so none of theirs are quoted here, but for one check: CWformer's authors publish 3.20 % for cwformer and 5.17 %
for morsedecode on the rf set, both with spaces, and this harness finds the same 3.20 % and 5.17 %.

## Results

CER in percent, spaces left out; the lowest in bold. \*: a random sample, the same for every decoder that has one (800 clips of field, 110 files of
morse_rs's set).

### Test halves

Sixteen of the nineteen have read test halves, most of them all of them. The other three, cw_decoder, deepfist and csdr_skimmer, were far behind on
the [dev halves](#dev-halves).

| | synthetic | qso | field | paired | telegrams | rf |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** | **6.59** | **0.02** | **1.82** | **20.33** | **5.91** | 2.95 |
| old vail | 26.91 | 2.95 | 65.54 | – | 80.78 | – |
| cwformer | 31.41 | 0.18 | 2.45\* | 27.50 | 23.71 | 3.10 |
| deepcw | 38.26 | 0.20 | 2.45 | 38.52 | 7.57 | 5.76 |
| picw | 41.86 | 16.81 | 2.73 | 38.77 | 44.43 | **2.88** |
| morse_rs | 39.93 | 38.84 | 4.12 | 37.80 | 5.99 | 7.31 |
| morsedecode | 40.86 | 10.41 | 3.55 | 47.90 | 35.94 | 5.54 |
| modern_cw | 22.26 | 3.17 | – | – | – | – |
| modern_cw, classic | 75.24 | 12.25 | 73.32 | 95.98 | 48.17 | 76.81 |
| morsedesk | 27.36 | – | – | – | – | – |
| libmorsedec | 32.48 | 1.34 | 17.29 | 61.10 | 51.33 | 15.29 |
| sherlock | 43.40 | 10.14 | 10.11 | 39.40 | 17.80 | 27.92 |
| morseformer | – | – | – | – | 14.81 | – |
| ggmorse | 62.21 | 6.71 | 19.25 | 66.14 | 30.70 | 19.50 |
| fldigi | 73.18 | 20.54 | 23.79 | 65.69 | 33.69 | 25.70 |
| fldigi at 18 WPM | 76.64 | 24.41 | 47.10 | 81.71 | 38.10 | 53.40 |
| x6x00 | 51.86 | 3.42 | 74.40 | 88.15 | 14.06 | 73.12 |
| cw4i | 44.77 | 29.85 | – | 54.49 | 59.32 | 40.18 |
| manta | 70.85 | 22.73 | 56.49 | 90.99 | 61.40 | 97.19 |
| multimon | 90.29 | 73.86 | 58.50 | 115.97 | 35.36 | 84.27 |

`vail_decode` reads these, and like most of the others it gives one text: that of the signal it chose. The home sets are read with vail-cli,
because many of their stations are outside the band that one engine hears. It prints every station it finds, so it is scored in two ways:

- **nearest text**, as every decoder here that prints several: the lines of one, two or three stations, or of all, whichever is nearest the reference.
  That says how well it reads. It is with `--all`; without, vail-cli hides what does not score as Morse, and with it random letters, odd keying and
  some of the weakest signals of these sets.
  Its nearest text may join stations and that of other skimmers may not, so it was tried what they gain if they may, on 60 to 76 files of each set:
  little, but for cw4i on qso (11.0 instead of 34.9).
- **one text**, for a decoder that gives one: the loudest Morse at each moment. Of the lines with a score of 1 or more (of all, if there are none), the
  loudest come first, and one is left out if more than 30 % of its time is covered by those before it. The rule was settled on the dev halves.

| | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail**, nearest text | **0.73** | **4.04** | **3.54** | **6.83** | **18.14** | **13.97** |
| **vail**, one text | **0.73** | 5.50 | 3.57 | 11.32 | 31.68 | 28.54 |
| **vail**, nearest text, without `--all` | **0.73** | 5.08 | 10.53 | 12.93 | 23.10 | 21.63 |
| cwformer | 28.43 | 23.64 | 17.89 | 19.43\* | 18.90 | 18.87 |
| deepcw | 52.66 | 22.54 | 24.19 | 31.50 | 38.76 | – |
| picw | 2.06 | 28.14 | 17.67 | 38.00 | 66.79 | – |
| morse_rs | 18.30 | 35.27 | 19.14 | 19.29 | 54.45 | – |
| morsedecode | 66.44 | 11.97 | 22.49 | 33.19 | 62.11 | – |
| modern_cw, classic | 85.86 | 70.84 | 59.96 | 58.51 | 51.66 | 50.01 |
| libmorsedec | 56.88 | 37.71 | 44.55 | 54.24 | 81.13 | 82.59 |
| sherlock | 16.53 | 33.55 | 26.41 | 19.51 | 45.36 | 39.54 |
| morseformer | – | – | 32.33 | – | – | – |
| ggmorse | 49.92 | 52.14 | 36.56 | 54.66 | 82.13 | 81.69 |
| fldigi | 28.93 | 60.19 | 44.77 | 48.66 | 59.38 | 57.43 |
| fldigi at 18 WPM | 60.82 | 65.01 | 47.06 | 56.73 | 71.90 | 68.36 |
| x6x00 | 53.25 | 51.46 | 59.21 | 49.48 | 65.44 | 64.16 |
| cw4i | 32.85 | 37.37 | 40.73 | 30.28 | – | – |
| manta | 48.12 | 78.02 | 51.60 | 66.79 | 71.39 | 69.08 |
| multimon | 85.75 | 71.12 | 61.09 | 95.28 | 101.23 | 101.67 |

On cwformer's set the two are far apart. Its generator lets up to four senders follow each other, each on a pitch of its own, and puts up to three other
signals beside them, up to 80 % as strong and keyed at random with proper dots and dashes. vail reads those as the letters they make.
Choosing by the score, by the level or against lines made of few different letters gave 17 to 25 % on the dev half, where cwformer has 15 %.

How sure the lead is. The interval is that of 4000 resamplings, of recordings for field and of files for the others:

| Set | vail | Next best | Its CER is higher by (95 %) |
| --- | ---: | --- | ---: |
| field | 1.82 | deepcw, 2.45 | +0.63 (+0.11 … +1.01) |
| synthetic | 6.59 | modern_cw, 22.26 | +15.67 (+14.11 … +17.28) |
| qso | 0.02 | cwformer, 0.18 | +0.15 (+0.07 … +0.25) |
| telegrams | 5.91 | morse_rs, 5.99 | +0.08 (−0.72 … +1.10) |
| rf | 2.95 | picw, 2.88 | −0.07 (−2.50 … +1.83) |
| paired | 20.33 | cwformer, 27.50 | +7.16 (+3.69 … +10.64) |
| picw's set | 0.73 | picw, 2.06 | +1.33 (+0.48 … +2.27) |
| ... one text | 0.73 | picw, 2.06 | +1.33 (+0.48 … +2.27) |
| morsedecode's set | 4.04 | morsedecode, 11.97 | +7.93 (+5.94 … +10.02) |
| ... one text | 5.50 | morsedecode, 11.97 | +6.47 (+3.75 … +9.02) |
| morseformer's set | 3.54 | picw, 17.67 | +14.13 (+10.65 … +17.94) |
| ... one text | 3.57 | picw, 17.67 | +14.10 (+10.64 … +17.88) |
| morse_rs's set | 6.83 | morse_rs, 19.29 | +12.46 (+8.86 … +16.14) |
| ... one text | 12.93 (110 files) | cwformer, 19.43 | +6.50 (+0.00 … +12.82) |
| cwformer's set | 18.14 | cwformer, 18.90 | +0.76 (−1.46 … +3.03) |
| ... one text | 31.68 | cwformer, 18.90 | −12.78 (−17.89 … −8.26) |
| cwformer's set, exact | 13.97 | cwformer, 18.87 | +4.91 (+2.81 … +7.13) |
| ... one text | 28.54 | cwformer, 18.87 | −9.67 (−18.99 … −3.10) |

On paired, most of vail's errors are the choice of the other station: with the nearest text of vail-cli they are 6.1 %. On rf that has 4.0 %, and 11.7 %
without `--all`: many of these clips are only a few letters long, which is too short for a score of 1.

### File by file

In how many files vail has fewer errors, and in how many the other. The rest are copied equally well, most of them without an error. On the home
sets vail is scored on the nearest text.

| Decoder | synthetic | qso | field | paired | telegrams | rf | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cwformer | 333 : 6 | 13 : 1 | 44 : 23 | 202 : 86 | 7 : 0 | 21 : 12 | 153 : 4 | 130 : 6 | 74 : 1 | 64 : 2 | 76 : 94 | 99 : 54 |
| deepcw | 352 : 6 | 14 : 1 | 246 : 135 | 239 : 64 | 4 : 2 | 42 : 8 | 217 : 2 | 128 : 9 | 95 : 0 | 151 : 2 | 118 : 61 | – |
| picw | 412 : 2 | 73 : 0 | 207 : 146 | 220 : 37 | 7 : 0 | 24 : 11 | 27 : 15 | 131 : 4 | 69 : 0 | 141 : 7 | 154 : 34 | – |
| morse_rs | 343 : 4 | 99 : 0 | 265 : 142 | 207 : 33 | 2 : 2 | 54 : 11 | 76 : 6 | 128 : 5 | 72 : 0 | 92 : 18 | 143 : 39 | – |
| morsedecode | 508 : 2 | 115 : 0 | 324 : 139 | 254 : 29 | 7 : 0 | 47 : 8 | 222 : 3 | 101 : 12 | 107 : 0 | 178 : 6 | 159 : 27 | – |
| modern_cw | 464 : 12 | 119 : 0 | – | – | – | – | – | – | – | – | – | – |
| modern_cw, classic | 549 : 2 | 120 : 0 | 4182 : 10 | 453 : 35 | 7 : 0 | 312 : 2 | 310 : 0 | 224 : 0 | 279 : 0 | 227 : 1 | 181 : 11 | 189 : 5 |
| morsedesk | 427 : 7 | – | – | – | – | – | – | – | – | – | – | – |
| libmorsedec | 397 : 3 | 44 : 0 | 1733 : 69 | 313 : 31 | 7 : 0 | 94 : 8 | 251 : 0 | 151 : 1 | 278 : 1 | 181 : 3 | 188 : 7 | 187 : 2 |
| sherlock | 393 : 5 | 97 : 0 | 962 : 91 | 216 : 80 | 6 : 0 | 195 : 4 | 83 : 6 | 143 : 2 | 93 : 0 | 93 : 21 | 161 : 25 | 165 : 15 |
| morseformer | – | – | – | – | 7 : 0 | – | – | – | 203 : 0 | – | – | – |
| ggmorse | 534 : 1 | 112 : 0 | 2276 : 63 | 393 : 31 | 7 : 0 | 177 : 8 | 202 : 1 | 170 : 1 | 156 : 0 | 204 : 3 | 190 : 9 | 193 : 5 |
| fldigi | 526 : 2 | 110 : 0 | 2461 : 50 | 353 : 48 | 7 : 0 | 241 : 7 | 168 : 3 | 173 : 1 | 277 : 0 | 183 : 3 | 155 : 34 | 164 : 14 |
| fldigi at 18 WPM | 536 : 1 | 117 : 0 | 3973 : 26 | 419 : 25 | 7 : 0 | 292 : 4 | 258 : 2 | 183 : 1 | 277 : 0 | 201 : 3 | 167 : 21 | 180 : 8 |
| x6x00 | 525 : 3 | 90 : 0 | 4182 : 8 | 450 : 47 | 5 : 1 | 312 : 2 | 310 : 0 | 223 : 0 | 278 : 0 | 223 : 3 | 187 : 8 | 195 : 3 |
| cw4i | 380 : 6 | 94 : 0 | – | 300 : 62 | 7 : 0 | 252 : 3 | 142 : 4 | 149 : 8 | 230 : 0 | 153 : 6 | – | – |
| manta | 476 : 2 | 84 : 0 | 3505 : 26 | 402 : 42 | 7 : 0 | 311 : 0 | 215 : 1 | 196 : 0 | 176 : 0 | 196 : 5 | 175 : 20 | 179 : 9 |
| multimon | 574 : 1 | 120 : 0 | 4154 : 27 | 447 : 34 | 7 : 0 | 311 : 4 | 308 : 2 | 188 : 0 | 279 : 0 | 226 : 1 | 194 : 5 | 195 : 2 |

### Word spaces

The same test halves with the spaces between words counted, vail as in the first row of each table and the best of the others:

| | field | synthetic | qso | telegrams | rf | paired |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** | 3.98 | **5.86** | **0.03** | 12.17 | 3.53 | **20.21** |
| next best | picw **3.97** | modern_cw 21.39 | cwformer 0.14 | morse_rs 12.17 | picw **2.81** | cwformer 27.95 |

| | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail**, nearest text | **0.63** | **4.02** | **3.37** | **6.71** | **21.48** | **16.33** |
| next best | picw 1.92 | morsedecode 11.58 | picw 17.13 | morse_rs 19.29 | cwformer 24.52 | cwformer 24.50 |

On the 800 field clips that cwformer has read, it has 3.42 % and vail 4.01 %; on rf cwformer has 3.20 %. vail's weak point is the space it writes where
a hand pauses inside a word, as in `WA6 MOW`. In the clips of the field dev half whose letters it has right, 5.3 % as many spaces as were sent are
too many and 2.7 % are missing; picw has 1.7 % and 4.1 %.

### The synthetic set by SNR

| SNR, dB | 10 | 0 | −4 | −6 | −8 | −10 | −12 | −14 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** | 0.6 | 0.7 | 1.4 | 2.0 | 3.8 | 5.2 | 10.9 | 28.9 |
| old vail | 7.4 | 9.9 | 12.2 | 13.2 | 19.1 | 27.9 | 52.4 | 74.5 |
| modern_cw | 5.5 | 6.7 | 7.7 | 9.0 | 14.3 | 22.3 | 45.2 | 68.7 |
| morsedesk | 2.1 | 3.7 | 8.4 | 8.9 | 15.9 | 37.0 | 55.6 | 88.7 |
| cwformer | 1.2 | 2.9 | 5.1 | 7.9 | 18.0 | 42.2 | 79.8 | 95.4 |
| libmorsedec | 4.4 | 5.6 | 10.8 | 18.7 | 24.9 | 33.7 | 72.2 | 91.0 |
| deepcw | 2.8 | 5.5 | 7.9 | 12.5 | 33.0 | 70.2 | 83.4 | 91.5 |
| morse_rs | 1.4 | 2.6 | 6.9 | 12.3 | 30.7 | 56.7 | 109.7 | 100.0 |
| morsedecode | 9.6 | 11.6 | 18.9 | 33.6 | 40.1 | 51.3 | 73.7 | 89.2 |
| picw | 2.8 | 8.0 | 13.9 | 19.9 | 33.7 | 59.5 | 93.1 | 105.0 |

### Dev halves

| | field | synthetic | qso | telegrams | picw | morsedecode | morseformer | morse_rs | cwformer | cwformer, exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **vail** | **0.84** | **5.46** | **0.10** | **6.17** | **0.76** | **3.43** | **4.91** | **6.00** | 15.90 | **13.59** |
| **vail**, one text | – | – | – | – | **0.76** | **3.43** | **4.91** | 8.68 | 24.73 | 22.45 |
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

The first two minutes of 26 recordings without Morse, 36 minutes in all: what each decoder writes, and for how many of the recordings. vail-cli as it is
used; the engine alone (`vail_decode`) shows its best channel whatever it scores.

| | Symbols | A minute | Recordings |
| --- | ---: | ---: | ---: |
| **vail-cli** | **136** | **3.8** | **4** |
| deepcw | 143 | 4.0 | 18 |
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
| fldigi | 1001 | 27.7 | 26 |
| sherlock | 1066 | 29.5 | 22 |
| ggmorse | 1187 | 32.8 | 25 |
| multimon | 2373 | 65.6 | 25 |
| x6x00 | 3028 | 83.7 | 26 |
| morsedecode | 3225 | 89.1 | 26 |
| picw | 4167 | 115.2 | 21 |

The other side of it: with `--all` vail-cli prints 17,748 symbols of these, so that is no way to leave it running.

## The released version

vail 1.0.0 was run again on 2026-12-26 on the files of all the test halves and on the recordings without Morse, 7223 in all. It writes the same text as the version that was
scored in every one of them. That is a check of the release, not a second score.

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
what else it has to hold.
