# CW Skimmer on Vail’s synthetic test half

The [follow-up with generated static](cw-skimmer-static.md) repeated all 576 recordings with noise in the
one-second lead and four-second tail. CW Skimmer scored 32.73% and Vail 7.50% on that recorder signal.

With silent margins, **CW Skimmer 2.1 had a character error rate (CER) of 32.72%** on its final Raw Text display.
Vail scored **14.72%** on the recorder signal rounded to 16 bits and **6.59%** on the original WAVs.
Lower is better. The difference between those two Vail runs comes mostly from adding silence to the files.

The [eleven-set comparison](versus.md#average) gives each set the same weight. Vail’s 8.22% is the mean
when it chooses its own station. The 6.59% here reproduces [its synthetic result](versus.md#test-halves).
Calculating an eleven-set average for CW Skimmer would require ten more measurements. Both Skimmer runs used
five extra seconds of audio. Skimmer’s score on unpadded files remains unmeasured.

## Results

The test half contains 14,022 keyed symbols, or 17,174 characters with word spaces. CER is total edits divided by
total reference symbols. A perfect file has zero edits ignoring spaces. An empty output costs one deletion per symbol.

| Decoder and input | Edits | CER | CER with spaces | Perfect files | Empty files |
| --- | ---: | ---: | ---: | ---: | ---: |
| CW Skimmer, 6 kHz recorder WAV | 4,588 | 32.72% | 32.01% | 189 | 10 |
| Vail, 6 kHz recorder signal at 16 bits | 2,064 | 14.72% | 14.40% | 365 | 57 |
| Vail, original 8 kHz WAV | 924 | 6.59% | 5.86% | 395 | 0 |

On the recorder signal, Skimmer made **18.00 more errors per 100 symbols** than Vail
(95% paired bootstrap interval 15.62 to 20.49). Vail made fewer errors on 321 recordings,
the two tied on 203, and Skimmer made fewer on 52. At −8 dB and below, Skimmer made 4,128 of its 4,588 edits.

Comparing Skimmer’s recorder result with Vail’s original-file baseline gives a gap of 26.13 points
(95% interval 23.67 to 28.61). Vail made fewer errors on 375 files, 195 tied and Skimmer made fewer
on six. This comparison also includes the change in input.

The intervals use 4,000 paired bootstrap draws of whole files with replacement, as in
[`versus.py`](../tools/versus.py). They describe variation across these files. They cannot quantify
systematic effects of the recorder, station selection or how long labels stay visible.

## What the added silence changes

The playback script inserted **one second of digital zeros before the original clip and four seconds after it**.
The first interval gives the script time to check for a clear band map. The second gives Skimmer time to display
the last characters. We chose both lengths for this experiment. The minimum the recorder needs is unknown.
Scoring used the entire reference text, including every character at both ends.

| Vail input | Edits | CER | CER with spaces | Perfect files | Empty files |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original 8 kHz | 924 | 6.59% | 5.86% | 395 | 0 |
| 8 kHz, 1 s before | 1,609 | 11.47% | 11.02% | 380 | 17 |
| 8 kHz, 4 s after | 1,394 | 9.94% | 9.38% | 384 | 34 |
| 8 kHz, both margins | 2,052 | 14.63% | 14.22% | 374 | 58 |
| 8 kHz, both margins filled with noise instead of zeros | 1,083 | 7.72% | 7.00% | 387 | 2 |
| Recorder signal resampled back to 8 kHz with `resample_poly` | 2,037 | 14.53% | 14.11% | 374 | 57 |
| Recorder signal passed to Vail at 6 kHz | 2,064 | 14.72% | 14.40% | 365 | 57 |

Adding both margins at 8 kHz cost 1,128 edits. The clips at −10 dB or weaker accounted for 1,083 of them
and all 58 empty outputs. For example, Vail copied `short_-10_8` as `R 636 TU` on the original file and
returned an empty string with both margins. The full recorder conversion added another 12 edits in aggregate.
Individual files can change in either direction.

The loss comes from the zeros and hardly from the longer files. With white noise in the same margins, at the median level of
each clip's own spectrum, Vail made 1,083 edits and left two files empty. Its running estimate of the noise falls through
digital silence, and ordinary noise then passes for clicks. This is a weakness of the Vail revision measured here.
The [paired rerun](cw-skimmer-static.md) used the generator’s background level and receiver filtering.
Replacing the zeros with that noise changed Skimmer’s total by two edits.

[`vail_decode`](../tools/vail_decode.c) processes zeros in the WAV as part of the recording before it calls
`API_Flush`. It then prints [the current channel’s text](../src/api.c). An empty final string alone cannot tell
us what a decoder had available earlier.

## Breakdown

All rates below are percentages without spaces. The Vail columns use the original WAV, the same WAV with both
margins, and the 6 kHz recorder signal rounded to 16 bits. The last column counts empty final Skimmer displays.

| SNR (dB) | Files | Symbols | Vail original | Vail padded | Vail 6 kHz | CW Skimmer | Empty |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 72 | 1,734 | 0.58 | 0.69 | 0.69 | 1.21 | 0 |
| 0 | 72 | 1,742 | 0.75 | 0.98 | 0.98 | 2.70 | 0 |
| −4 | 72 | 1,829 | 1.42 | 1.09 | 1.48 | 6.23 | 0 |
| −6 | 72 | 1,736 | 1.96 | 4.21 | 4.38 | 16.01 | 0 |
| −8 | 72 | 1,725 | 3.83 | 4.17 | 3.77 | 33.80 | 1 |
| −10 | 72 | 1,777 | 5.23 | 10.97 | 11.82 | 47.95 | 0 |
| −12 | 72 | 1,788 | 10.85 | 27.52 | 23.83 | 68.96 | 2 |
| −14 | 72 | 1,691 | 28.86 | 69.25 | 72.80 | 86.34 | 7 |

| Condition | Files | Symbols | Vail original | Vail padded | Vail 6 kHz | CW Skimmer | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| clean | 56 | 1,647 | 4.07 | 6.98 | 7.53 | 30.84 | 0 |
| hand | 56 | 1,551 | 3.22 | 9.28 | 8.32 | 23.02 | 0 |
| fist | 56 | 1,642 | 7.19 | 18.76 | 19.61 | 31.97 | 0 |
| qsb | 56 | 1,663 | 19.12 | 26.88 | 27.42 | 44.50 | 0 |
| rx | 56 | 1,508 | 2.52 | 8.36 | 8.09 | 26.66 | 0 |
| qrm | 56 | 1,603 | 9.67 | 22.21 | 20.65 | 31.32 | 1 |
| qrn | 56 | 1,591 | 3.39 | 11.19 | 12.01 | 28.22 | 1 |
| drift | 56 | 1,634 | 5.26 | 12.48 | 13.34 | 42.35 | 3 |
| short | 128 | 1,183 | 3.21 | 14.71 | 14.45 | 34.91 | 5 |

The [generator](../tools/versus_sets.py) uses 14–36 WPM, pitches of 550–800 Hz and key-down SNR in 2,500 Hz.
`hand` and `fist` vary keying, `qsb` adds fading, `rx` applies receiver filtering and drift, `qrm` adds a
second sender, `qrn` adds impulses and `drift` moves the pitch by 40 Hz. The synthetic traffic comes from the
Vail project and resembles its training domain.

## What CW Skimmer displayed

The final display had one complete label on 515 files, two on 51 and none on 10. Three of the ten blank
displays had shown text earlier, all with drift (`drift_-8_6`, `drift_-12_0` and `drift_-14_3`).
The final-display method can miss text that a person following a moving signal might have read.

The script saved 1,303 additional snapshots, every ten seconds during the clip and once about 2.3 seconds
into the added silence. That last snapshot and the stopped recorder at four seconds gave identical label lists
on all 576 files. This checks the last 1.7 seconds of waiting with silence.
The [static run](cw-skimmer-static.md#checks-on-cw-skimmer) also sampled the end of the source WAV
and checked the effect of waiting up to 15 seconds on a subset.

As a post-hoc check, letting the reference choose the best single label from **any** saved frame reduced
Skimmer’s total to 4,467 edits (31.86% CER), improving 30 files. This optimistic score uses hindsight to
choose both a time and a station. It still covers only the sampled moments.

## Method

- The run used Vail revision `43ddf8adb15415e351926fe2f7ba28a222d84cfa` and the unmodified Windows
  trial of Afreet CW Skimmer 2.1.0.410 on 27 December 2026. The manifest was `syn-test.jsonl`, seed 2000.
  Skimmer received numbered WAVs. Both decoders had to infer pitch, speed and text. The original audio runs
  for 164 minutes and 20 seconds. Padding adds 48 minutes across the 576 files.
- [Playback](../tools/rivals/cwskimmer_play.py) converted mono PCM16 at 8 kHz to mono PCM24 at 6 kHz with
  SciPy’s polyphase resampler. Nine files needed attenuation to avoid clipping after resampling.
  The script added the two silent intervals. Vail’s WAV reader takes PCM16,
  so the control rounded the recorder samples to that precision. Vail internally interpolates 6 kHz input to 8 kHz.
- The script drove CW Skimmer’s I/Q Recorder in real time with two muted workers, each on a private desktop
  with a separate INI file. It reused each application across files. The workers split a shuffled list
  (seed 20261227) and resumed from the first 31 completed recordings when the queue was narrowed to synthetic.
  They checked for a blank map at the start, the playing and stopped indicators, a full progress bar at the
  end and elapsed time within 1.2 s of the padded duration. All 576 reset images matched.
- Only playback or capture failures triggered retries. Eleven recordings passed on the second attempt and one
  on the third. Another, `qsb_-12_1`, failed three times and passed on the first attempt after a restart.
  The other 563 passed on their first attempt. A valid blank counted as a result.
- [Transcription](../tools/rivals/cwskimmer_read.py) read the final band map in Raw Text mode (`Filter=3`)
  using `PrintWindow` and a local rendering of MS Sans Serif. Each complete label had to have one exact bitmap
  match across its width. Text recognition used only the pixels. On `rx_-14_0`, a second label extended above
  the visible area. The scorer used the one complete label and the transcript records the clipped edge.
- [Scoring](../tools/rivals/cwskimmer_score.py) checked all IDs and SHA-256 hashes of the source and playback
  WAVs. It used the [repository scoring rules](versus.md#how-it-is-scored) for keyed symbols and prosigns. Vail supplied
  one text. For Skimmer the scorer chose the **single visible label nearest the reference** on each file.
  This gives Skimmer help choosing a station. The primary score uses the final frame alone.

## Reproduce the results

From the repository root, rescore the [per-file evidence](cw-skimmer-synthetic.jsonl) with standard Python.

```sh
python tools/rivals/cwskimmer_score.py docs/cw-skimmer-synthetic.jsonl
```

Each row includes the reference (`text`), original and recorder WAV hashes (`sha256`, `playback`),
Vail’s seven transcripts (`vail`, `lead`, `tail`, `pad`, `noise`, `roundtrip`, `control`), final labels (`skimmer`),
clipped edges (`edge`) and earlier snapshots (`frames`). Timing is in seconds. `duration` excludes the added
silence, `seconds` includes it and `peak` is the gain divisor. `attempt` counts from the most recent worker run.

### Repeat playback on Windows

The capture code targets the English Recorder layout in this version, a 1004 × 224 band map and the 96 logical
DPI bitmap font. The run used Windows 11, Python 3.12.16, NumPy 2.3.5, SciPy 1.18.1, Pillow 13.0.0 and psutil 7.2.2.
Install CW Skimmer locally. Use a dedicated output directory for the profiles, checkpoints and images.
The example uses Zig as a C compiler in PowerShell.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$engine = (Get-ChildItem src -Filter *.c).FullName
zig cc -O3 -std=c11 -D_DEFAULT_SOURCE -D_USE_MATH_DEFINES tools/cwgen.c -o build/cwgen.exe
zig cc -O3 -std=c11 -D_DEFAULT_SOURCE -D_USE_MATH_DEFINES tools/vail_decode.c $engine -o build/vail_decode.exe
python tools/versus_sets.py syn build/sets --cwgen build/cwgen.exe
$manifest = "build/sets/syn-test.jsonl"
python tools/rivals/cwskimmer_score.py build/vail.jsonl --manifest $manifest --decode build/vail_decode.exe
python tools/rivals/cwskimmer_play.py build/captures $manifest --jobs 2 --seed 20261227
python tools/rivals/cwskimmer_read.py build/captures $manifest build/skimmer.jsonl
python tools/rivals/cwskimmer_score.py build/results.jsonl --manifest $manifest --combine build/vail.jsonl build/skimmer.jsonl
```

The generator writes both halves. Only the test manifest goes to the decoders. Rerun the playback command to
resume missing checkpoints with the same inputs and settings. Use `--exe` on the playback command for a custom
Skimmer path. Set `--jobs 1` if real-time playback falls behind.

The `noise` transcripts were added afterwards from a Linux build of the same Vail revision, which also reproduced
all 576 `vail` and all 576 `pad` transcripts.

| Executable | SHA-256 used in this run |
| --- | --- |
| CW Skimmer | `42deb6fe4fad1e6a7efd4faf1c8093b8f1657145bbc8240deec1541032f13b9b` |
| cwgen | `102b9f5eb539df605e75a2e8608c8343537987db139e8e12af8899bd011adeef` |
| vail_decode | `0072eb4ee6468838776cb76407480a4f1103ffbba55ffe295322854d5c10ce47` |
