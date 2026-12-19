# Measuring the I/Q skimmer

vail-cli decodes every CW signal in an SDR's I/Q (cli/README.md, "I/Q from an SDR"). Two tools measure how well it does that
on synthetic bands whose text is known exactly:

- `tools/iqgen.py` writes an I/Q recording (2-channel WAV, I left, Q right, centre frequency in an HDSDR-style `auxi` chunk
  and in the file name) and a `.truth.json` beside it that lists every transmission: station, RF frequency and drift, start
  and end, speed, SNR, impairments, text, and the time of every character.
- `tools/iqscore.py` scores any skimmer's JSON Lines (`time`, `frequency` in RF Hz, `text`) against that truth.

```sh
python3 tools/iqgen.py --suite build/suite                     # six 120 s bands at 96 kHz, fixed seeds (about 35 s)
(cd cli && make)
python3 tools/iqscore.py --suite build/suite --jobs 2 --run 'cli/build/vail-cli -t 4 --plain --json {wav}'
python3 tools/iqscore.py build/suite/clean_14040000Hz.truth.json lines.jsonl --show   # every transmission, every false line
python3 tools/iqscore.py --selftest build/suite                # the scorer on the truth itself and on spoiled copies
```

## The suite

| Scenario | Stations | What is in it |
| --- | ---: | --- |
| clean | 20 | 10 to 30 dB, keyers |
| weak | 30 | -15 to +3 dB, keyers and hand keys, some Rayleigh fading and drift |
| crowded | 70 | -10 to +30 dB, mostly contest stations, many close together, and a pile-up on one frequency |
| fading | 40 | -5 to +25 dB, Rayleigh fading and QSB, chirp and drift |
| timing | 40 | 0 to 25 dB, hand keys, bugs, Farnsworth and hard keying, some chirp and drift |
| band | 40 | -15 to +30 dB, all of those, with FT8, RTTY, PSK, carriers, the DC spike, static crashes, clicks and noise humps |

SNR is a station's key-down power over the noise in 2500 Hz, as `build/cwgen -n` gives it, so the numbers are those of
`tools/eval.py` and `tools/weak.py`. Stations take part in QSOs, CQ, POTA activations with callers, contests and ragchews, and
some sit within 2 kHz of the edges of the span.

## What is scored

A line is matched to the CW stations within 25 Hz of its frequency (allowing for drift) that were sending around its time;
stations that take turns on one frequency (a QSO, a pile-up) are one reference, in time order. Each transmission's text is
compared with what was matched to it (Levenshtein, without spaces and, separately, with them), and the first 3 characters of a
transmission may be missed for free, as decoding locks on after it starts. A station is recalled when at least half of its
characters are right. Text on no CW station is false text, sorted by what it was on: another mode, a carrier, a CW station's
sidelobes (within 150 Hz of one that is sending), a CW frequency while its station is silent, or noise.

The duplicate count is less reliable than the rest: a station that repeats itself, as with CQ, can have a repeat aligned with
the wrong copy, and that counts as a duplicate.

## Results

vail-cli at the commit that adds this file, with 4 threads (stations recalled, character error rate, false characters a
minute), and the first version of the I/Q skimmer for comparison:

| Scenario | Stations | Recall | CER | False / min | First version: recall | CER |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| band | 40 | 80 % | 22.1 % | 0.0 | 50 % | 51.8 % |
| clean | 20 | 100 % | 5.7 % | 2.0 | 70 % | 32.2 % |
| crowded | 70 | 59 % | 32.5 % | 0.0 | 39 % | 45.9 % |
| fading | 40 | 78 % | 29.8 % | 0.5 | 55 % | 43.3 % |
| timing | 40 | 95 % | 7.1 % | 1.5 | 78 % | 25.2 % |
| weak | 30 | 77 % | 21.1 % | 0.5 | 70 % | 25.7 % |
| all | 240 | 77 % | 22.1 % | 0.8 | 56 % | 39.2 % |

What is left, by cause: stations within a few Hz of each other that send at once (the crowded band's pile-up: no
frequency-domain decoder separates them); weak stations, which the engine decodes as it does in audio (`tools/weak.py`); fading;
and the first characters of a transmission, while a new channel learns the sender's timing.
