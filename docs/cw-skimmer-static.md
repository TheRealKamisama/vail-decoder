# CW Skimmer and Vail with generated static

On 28 December 2026 (UTC+13) we repeated the [first CW Skimmer comparison](cw-skimmer.md) on all 576 synthetic
test recordings. We replaced one second of digital silence before each recording and four seconds after
it with generated background noise. We also tested whether reading Skimmer later or running it alone
would recover more text.

## Findings

On the same 6 kHz recorder signal, **Vail made 1,051 errors (7.50%) and CW Skimmer made 4,590 (32.73%)**
across 14,022 keyed symbols. Replacing silence with static cut Vail’s character error rate (CER) from
14.72% to 7.50%. On the 520 single-sender clips, Vail came within 0.04 percentage points of its
original result. Skimmer made two more errors with static. On a fixed subset of 36 recordings,
no file had fewer Skimmer errors at 8, 12 or 15 seconds than at 4 seconds.

| Input | Vail CER | CW Skimmer CER | Vail empty | Skimmer empty |
| --- | ---: | ---: | ---: | ---: |
| Original 8 kHz | 6.59% | — | 0 | — |
| 8 kHz with 1 s of static before and 4 s after | 7.60% | — | 1 | — |
| 6 kHz recorder signal with silence | 14.72% | 32.72% | 57 | 10 |
| 6 kHz recorder signal with static | **7.50%** | **32.73%** | 1 | 12 |

With static at 6 kHz, Vail had fewer errors on 367 recordings, Skimmer on 9 and they tied on 200. The gap
was **25.24 percentage points** (95% paired bootstrap interval 22.65 to 27.78). Vail copied 384 files
perfectly and Skimmer 195. Counting word spaces gave 6.77% and 32.05% CER respectively.

The [README chart](../README.md#against-other-decoders) plots Vail on the original 8 kHz WAVs and
`CW Skimmer 2.1*` on the 6 kHz recorder WAVs with static. For a comparison on the same audio, use
the last row above or the **Vail 6 kHz** and **Skimmer static** columns in the
[breakdown by signal strength](cw-skimmer-static.md#signal-strength-and-conditions). The results cover one synthetic set.
Vail’s [8.22% average](versus.md#average) gives equal weight to eleven sets.

### What changed on individual recordings

We paired the two 6 kHz runs by recording ID. Each count below compares a decoder with its own
silent-margin result. A negative change in CER means fewer errors with static.

| Decoder | Fewer errors | Same count | More errors | Change in edits | CER change in percentage points (95% interval) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vail | 126 | 428 | 22 | −1,013 | −7.22 (−8.94 to −5.53) |
| CW Skimmer | 49 | 482 | 45 | +2 | +0.014 (−0.55 to +0.60) |

Vail returned text on 56 of the 57 recordings it had left blank. On those 57 files, errors fell from
1,208 to 394, accounting for 814 of the 1,013 edits saved. On `short_-10_8`, for example, Vail went from
an empty string to the exact reference `R 636 TU`. Skimmer read `R636TU` with static, also perfect
under the scoring rule that ignores spaces.

Skimmer’s final label lists changed on 125 recordings. Improvements removed 122 edits and regressions
added 124. All ten previously blank displays stayed blank and two more ended blank. The 12 blanks
account for 243 of Skimmer’s 4,590 errors.

### Why Vail still differs from the original

Vail made 127 more edits than on the original WAVs, a difference of 0.91 percentage points
(paired 95% interval 0.09 to 1.84). Static eliminated 1,013 of the 1,140 extra errors observed with
silence. All 576 original Vail transcripts matched the previous run.

| Recordings | Files | Symbols | Original edits | Static edits at 6 kHz | Original CER | Static CER |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One sender | 520 | 12,419 | 769 | 764 | 6.19% | 6.15% |
| Second station present (`qrm`) | 56 | 1,603 | 155 | 287 | 9.67% | 17.90% |

The 56 two-station files added 132 errors while the other 520 saved five. For example, on `qrm_-6_3` Vail returned
`CQ CQ DE W1KO W1KO PSE K` on the original and `VVV TEST DE OK1XYZ OK1XYZ AR` with static.
That second message is the interfering station in the [generator](../tools/versus_sets.py). The extra
audio can change which signal supplies the final text.

At 8 kHz, adding just the leading second cost 14 edits (6.69% CER). Adding just the four trailing seconds
cost 124 (7.47% CER), all in the two-station group. Both margins together cost 141 (7.60% CER).
Resampling the recorder signal back to 8 kHz with SciPy gave 1,048 edits (7.47% CER).

## Test method

### Recordings and audio preparation

We used the [synthetic test half](../tools/versus_sets.py) (`syn-test.jsonl`, seed 2000). Each of eight
signal-to-noise ratios (SNRs) has 72 recordings. At each SNR there are 16 short messages and seven
recordings in each of eight other conditions. The generator draws the primary station’s speed from
14–36 WPM and pitch from 550–800 Hz. It defines SNR during key-down in a 2,500 Hz bandwidth.
The source audio lasts 164 minutes 20 seconds. The two added intervals total 48 minutes per full pass.

The leading second gives the script time to check the band map for stale text. The trailing four
seconds give Skimmer time to display its last characters. We chose these lengths for the experiment.
The [playback script](../tools/rivals/cwskimmer_play.py) prepared each WAV as follows.

1. Generate Gaussian noise at 8 kHz with standard deviation 0.1 of full scale, the background level in
   [cwgen](../tools/cwgen.c). Seed NumPy PCG64 with the first 16 bytes of the source WAV’s SHA-256
   interpreted little-endian. For `rx` clips, apply the generator’s fourth-order 350 Hz high-pass and
   1,100 Hz low-pass filters. Discard 2,000 warm-up samples before taking the two noise intervals.
2. Resample the original mono PCM16 recording and each interval separately to 6 kHz with SciPy’s
   `resample_poly`. Use the resampled recording’s peak to set one gain for all three pieces. Nine clips
   needed attenuation to prevent clipping. Write the result as mono PCM24 for the I/Q Recorder.
3. Round those same PCM24 samples to PCM16 for [vail_decode](../tools/vail_decode.c). Vail processes
   the full file, including both noise intervals, calls `API_Flush` and returns its chosen station’s text.

We checked each source hash against the first run. Comparing the PCM bytes between the added intervals
confirmed that all 576 recording bodies matched the first run exactly. We also matched the SHA-256 of
each playback WAV to the one used to prepare Vail’s recorder input.

### Playback and transcription

We used the unmodified Windows trial of **CW Skimmer 2.1.0.410** and Vail revision `43ddf8a`.
The [first report](cw-skimmer.md#repeat-playback-on-windows) lists the executable hashes and software versions.
Both decoders inferred pitch, speed and text. Skimmer received numbered WAVs in shuffled order
(seed 20261227) through its Windows I/Q Recorder at normal playback speed.

The second run used three muted instances on separate desktops, each with its own settings file.
The first used two. The [single-worker replay](cw-skimmer-static.md#longer-playback-and-a-single-worker)
checked whether running several instances affected the sampled outputs.
Each instance processed multiple clips. At the start of each clip we required a
clear band map and a playing indicator near the start of the progress bar. At the end we required a
stopped indicator, a full bar and elapsed time within 1.2 seconds of the WAV duration.

The playback script captured the Raw Text band map (`Filter=3`) using `PrintWindow`. The
[reader](../tools/rivals/cwskimmer_read.py) matched the pixels against a local rendering of MS Sans
Serif at 96 logical DPI. Each complete label had to have one exact reading across its full width,
including spaces. Skimmer ended with one label on 515 recordings, two on 49 and an empty display on 12.

### Scoring

We scored the **final display after playback stopped**. When Skimmer showed two stations, the scorer
used the single complete label closest to the reference. This gives Skimmer help choosing a station.
Vail made its own choice. Earlier snapshots and repeat plays count only in the checks below.

The [repository scorer](../tools/versus.py) normalizes case and prosign notation and removes word
spaces. It sums insertions, deletions and substitutions over the full references, divides by the total
number of keyed symbols and multiplies by 100. An empty result costs one deletion per reference symbol.
The score with spaces uses the same selected text and 17,174 reference characters.

For each difference in CER we drew 4,000 paired bootstrap samples with replacement (seed 1). Each draw
keeps a recording’s two results together and recalculates the difference from the summed counts.
The middle 95% describes variation across these recordings. The synthetic traffic comes from the
Vail project, and the Skimmer measurement covers the visible Raw Text display in this recorder setup.

## Checks on CW Skimmer

### When did the text settle?

The script saved 11,810 intermediate displays across the 576 recordings. It took a snapshot roughly once
a second during playback and sampled the added tail at fixed times. Times below start at the end of
the source WAV. The [generator](../tools/cwgen.c) already includes a second of background after the
last station finishes sending.

| Scheduled time after the source WAV | Edits | Skimmer CER |
| --- | ---: | ---: |
| 0 s | 4,586 | 32.71% |
| 1 s | 4,585 | 32.70% |
| 2.3 s | 4,586 | 32.71% |
| 4 s, recorder stopped | 4,590 | 32.73% |

The script starts its timer when it first sees the recorder playing. The time from that observation
to the stopped indicator ranged from 0.962 s shorter to 0.176 s longer than the WAV duration.
Intermediate times are approximate. The final read waits for the stopped indicator and a full progress
bar. All 576 WAVs contain the full four seconds of trailing noise.

Between the end of the source WAV and the final read, eight recordings improved and ten got worse.
Three displays changed between 2.3 s and the end, adding four errors. Of the 12 final blanks, three
had shown text earlier, all under drift. As an optimistic check, letting the reference pick the best
single label from **any** saved frame improved 60 files and gave 4,417 edits (31.50% CER). That check
gives the scorer hindsight about both the station and the time to read it.

### Longer playback and a single worker

For a separate timing and repeatability check, we took the file with index zero from each of the nine conditions
at +10, −10, −12 and −14 dB. This fixed 36-file subset has 918 symbols and overrepresents weak signals.
It contributes once per file to the main score.

We added eleven more seconds of static to each WAV and verified that every sample through the first
four seconds of the tail matched the main run. At four seconds the recorder was still playing.
All 36 label lists at that moment matched the final displays in the main run.

| Time after source WAV | Edits on 36 recordings | Fewer errors than at 4 s | More errors than at 4 s |
| --- | ---: | ---: | ---: |
| 4 s | 459 | — | — |
| 8 s | 460 | 0 | 1 |
| 12 s | 460 | 0 | 1 |
| 15 s | 461 | 0 | 2 |

By 15 seconds, five label lists had changed. Two had more errors and three had the same count.
Replaying the files with four seconds of trailing static on **one muted instance** reproduced all 36 final label lists
from the three-worker run, including the blank.

These results support the four-second readout for this subset. The snapshots can miss short-lived text
between reads. The other 540 recordings had only the standard playback in the static run.

### Capture integrity

All 576 clips passed the start, stop, progress and timing checks. The reader found no clipped edges
in the main run. Nine clips passed on a second attempt, one on a third, and `short_-4_14` passed after
restarting the queue for that file. The other 565 passed on their first attempt. Five of the 36 longer
runs needed a second attempt. All 36 single-worker runs passed on their first attempt. Only technical
failures triggered retries, before scoring. A valid blank stayed in the score.

## Signal strength and conditions

The 288 recordings at −8 dB or weaker account for 4,153 of Skimmer’s 4,590 edits. On these files,
Skimmer scored 59.49% and Vail 13.31% on the same recorder signal. On the 288 stronger recordings,
they scored 6.21% and 1.73% respectively.

All rates are CER in percent, with spaces left out. The two Vail columns with static use 8 and 6 kHz.
The last column counts empty final Skimmer displays with static.

| SNR (dB) | Files | Vail original | Vail 8 kHz | Vail 6 kHz | Skimmer silence | Skimmer static | Empty |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 72 | 0.58 | 0.69 | 0.63 | 1.21 | 1.27 | 0 |
| 0 | 72 | 0.75 | 0.86 | 0.92 | 2.70 | 2.70 | 0 |
| −4 | 72 | 1.42 | 1.09 | 1.20 | 6.23 | 5.96 | 0 |
| −6 | 72 | 1.96 | 4.09 | 4.21 | 16.01 | 14.92 | 0 |
| −8 | 72 | 3.83 | 3.54 | 3.36 | 33.80 | 33.62 | 1 |
| −10 | 72 | 5.23 | 9.90 | 9.23 | 47.95 | 49.52 | 0 |
| −12 | 72 | 10.85 | 13.65 | 13.09 | 68.96 | 69.02 | 2 |
| −14 | 72 | 28.86 | 27.56 | 27.97 | 86.34 | 86.28 | 9 |

| Condition | Files | Vail original | Vail 8 kHz | Vail 6 kHz | Skimmer silence | Skimmer static | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| clean | 56 | 4.07 | 4.19 | 4.31 | 30.84 | 30.78 | 0 |
| hand | 56 | 3.22 | 3.55 | 3.55 | 23.02 | 23.02 | 0 |
| fist | 56 | 7.19 | 6.76 | 7.13 | 31.97 | 30.51 | 0 |
| qsb | 56 | 19.12 | 18.88 | 18.28 | 44.50 | 44.80 | 0 |
| rx | 56 | 2.52 | 3.18 | 3.25 | 26.66 | 26.26 | 0 |
| qrm | 56 | 9.67 | 17.59 | 17.90 | 31.32 | 30.69 | 1 |
| qrn | 56 | 3.39 | 3.52 | 3.21 | 28.22 | 30.04 | 1 |
| drift | 56 | 5.26 | 5.75 | 4.77 | 42.35 | 41.80 | 3 |
| short | 128 | 3.21 | 3.04 | 3.30 | 34.91 | 36.43 | 7 |

## Inputs and reproduction

### Rescore the saved transcripts

The [second run](cw-skimmer-static.jsonl) and [first run](cw-skimmer-synthetic.jsonl) use the same
recording IDs and references. Run these commands from the repository root with standard Python.

```sh
python tools/rivals/cwskimmer_score.py docs/cw-skimmer-static.jsonl
python tools/rivals/cwskimmer_score.py docs/cw-skimmer-synthetic.jsonl
```

| Field in the second run | What it contains |
| --- | --- |
| `sha256`, `playback` | SHA-256 of the source WAV and the 6 kHz recorder WAV |
| `vail`, `control` | Vail on the original 8 kHz audio and on the 6 kHz recorder input |
| `lead`, `tail`, `pad` | Vail at 8 kHz with only the leading static, only the trailing static, or both |
| `roundtrip` | Vail after resampling the complete 6 kHz recorder signal back to 8 kHz |
| `noise` | Vail at 8 kHz with white noise estimated from each clip’s median spectral power |
| `skimmer`, `frames` | Final label list and earlier timestamped label lists |
| `duration`, `seconds`, `attempt` | Source duration, observed playback time and attempt in the successful worker run |
| `solo`, `extended` | Single-worker and longer playback captures on the 36-file subset |

The `noise` field reproduces the [earlier Vail-only check](cw-skimmer.md#what-the-added-silence-changes).
The Windows rerun matched all 576 Linux transcripts (1,083 edits, 7.72% CER). The two fields to compare
for the second recorder run are `control` and `skimmer`.

To reproduce the paired changes from silence to static, run this Python code from the repository root.
It prints the numbers of files with fewer, equal and more errors, the change in total edits, then the
CER difference and its 95% interval in percentage points.

```python
import sys
from pathlib import Path

sys.path.insert(0, "tools")
import versus
from rivals.cwskimmer_score import keyed

first = keyed(Path("docs/cw-skimmer-synthetic.jsonl"))
second = keyed(Path("docs/cw-skimmer-static.jsonl"))
items = list(second.values())
for item in items:
    prior = first[item["id"]]
    assert prior["sha256"] == item["sha256"] and prior["text"] == item["text"]

for field in ("control", "skimmer"):
    before = versus.score(items, {k: row[field] for k, row in first.items()})
    after = versus.score(items, {k: row[field] for k, row in second.items()})
    delta = [b[0] - a[0] for a, b in zip(before, after)]
    print(field, sum(d < 0 for d in delta), delta.count(0), sum(d > 0 for d in delta),
          sum(delta), versus.against(items, before, after))
```

### Repeat playback on Windows

Follow the [Windows setup and build instructions](cw-skimmer.md#repeat-playback-on-windows) through
the command that generates `build/sets/syn-test.jsonl`. Run the following commands in PowerShell.
The 36-file checks use their own output directories.

```powershell
$manifest = "build/sets/syn-test.jsonl"
$sample = "build/sets/syn-late.jsonl"
Get-Content $manifest | Where-Object {
    $clip = $_ | ConvertFrom-Json
    $clip.snr -in 10,-10,-12,-14 -and $clip.id.EndsWith("_0")
} | Set-Content -Encoding ascii $sample

python tools/rivals/cwskimmer_score.py build/static-vail.jsonl --manifest $manifest --decode build/vail_decode.exe --static
python tools/rivals/cwskimmer_play.py build/static-long $sample --static --tail 15 --seed 20261227 --jobs 3
python tools/rivals/cwskimmer_play.py build/static-results $manifest --static --seed 20261227 --jobs 3
python tools/rivals/cwskimmer_play.py build/static-solo $sample --static --seed 20261227 --jobs 1
python tools/rivals/cwskimmer_read.py build/static-long $sample build/static-late.jsonl
python tools/rivals/cwskimmer_read.py build/static-results $manifest build/static-skimmer.jsonl
python tools/rivals/cwskimmer_read.py build/static-solo $sample build/static-solo.jsonl
python tools/rivals/cwskimmer_score.py build/results-static.jsonl --manifest $manifest `
    --combine build/static-vail.jsonl build/static-skimmer.jsonl --checks build/static-solo.jsonl build/static-late.jsonl
```
