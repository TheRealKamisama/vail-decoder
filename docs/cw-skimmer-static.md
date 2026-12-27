# CW Skimmer and Vail with generated static

Replacing the silent margins with background noise brought Vail’s character error rate (CER) from **14.72% to
7.50%** on the recorder signal. The original 8 kHz files gave **6.59%**. CW Skimmer scored **32.73%** with static
and 32.72% with silence. All scores cover the same 576 synthetic test recordings and 14,022 keyed symbols.

| Input | Vail CER | CW Skimmer CER | Vail empty | Skimmer empty |
| --- | ---: | ---: | ---: | ---: |
| Original 8 kHz | 6.59% | — | 0 | — |
| 8 kHz with 1 s of static before and 4 s after | 7.60% | — | 1 | — |
| 6 kHz recorder signal with silence | 14.72% | 32.72% | 57 | 10 |
| 6 kHz recorder signal with static | **7.50%** | **32.73%** | 1 | 12 |

The 6 kHz rows use the same signal for both programs. CW Skimmer reads 24-bit PCM and Vail takes those
samples rounded to 16 bits. Each empty output costs a deletion for every reference symbol. The scorer
uses Vail’s own final choice of station and gives Skimmer the complete final label nearest the reference,
as in the [first comparison](cw-skimmer.md#method).

On the static recorder input, Vail made 1,051 edits and Skimmer made 4,590. Vail had fewer errors on
367 files, Skimmer on 9 and they tied on 200. The gap was **25.24 percentage points** (95% paired bootstrap
interval 22.65 to 27.78). Vail copied 384 files perfectly and Skimmer 195. Including word spaces gave
6.77% and 32.05% CER respectively.

Skimmer’s final label lists changed on 125 files relative to the silence run, but the net difference
was just two extra edits. Its CER changed by +0.014 percentage points (95% interval −0.55 to +0.60).
The intervals use 4,000 resamples of whole files with replacement. They describe variation across this set.

## Why Vail still differs from the original

Vail made 127 more edits than on the original WAVs, a difference of 0.91 percentage points
(paired 95% interval 0.09 to 1.84). Of the 1,140 extra errors with silence, replacing it with static
removed 1,013. All 576 original Vail transcripts matched the previous run.

| Recordings | Files | Symbols | Original edits | Static edits at 6 kHz | Original CER | Static CER |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One sender | 520 | 12,419 | 769 | 764 | 6.19% | 6.15% |
| Second station present (`qrm`) | 56 | 1,603 | 155 | 287 | 9.67% | 17.90% |

The 56 two-station files account for the entire net increase. For example, on `qrm_-6_3` Vail returned
`CQ CQ DE W1KO W1KO PSE K` on the original and `VVV TEST DE OK1XYZ OK1XYZ AR` with static.
That second message is the interfering station in the [generator](../tools/versus_sets.py). The extra
audio can change which signal supplies the final text.

At 8 kHz, adding just the leading second cost 14 edits (6.69% CER). Adding just the four trailing seconds
cost 124 (7.47% CER), all in the two-station group. Both margins together cost 141 (7.60% CER).
Resampling the recorder signal back to 8 kHz with SciPy gave 1,048 edits (7.47% CER).

The [earlier Vail-only noise check](cw-skimmer.md#what-the-added-silence-changes) estimated a white
noise level from the median spectral power of each clip. Rerunning it on Windows reproduced all 576 transcripts
from the Linux run (1,083 edits, 7.72% CER). That is the `noise` field.
The `pad` and `control` fields in this run use the generator’s known background level and receiver filter
for the 8 kHz and 6 kHz tests respectively.

## Checks on CW Skimmer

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

Three displays changed between 2.3 s and the end, adding four errors. Of the 12 final blanks, three
had shown text earlier, all under drift. As an optimistic check, letting the reference pick the best
single label from **any** saved frame improved 60 files and gave 4,417 edits (31.50% CER). That check
gives the scorer hindsight about both the station and the time to read it.

For a separate timing and repeatability check, we took the file with index zero from each of the nine conditions
at +10, −10, −12 and −14 dB. This fixed 36-file subset has 918 symbols and overrepresents weak signals.
It contributes once per file to the main score.

- **Longer playback.** Each extended WAV contained the same samples through the end of the four-second
  margin, then another eleven seconds of static. With the recorder still running at four seconds, the
  displays scored 459 edits. At eight, twelve and fifteen seconds they scored 460, 460 and 461.
  No file improved at any of these later checkpoints. Five label lists changed by fifteen seconds.
  Of those five, two had more errors and three had the same number.
- **Single worker.** Replaying all 36 files on one muted instance reproduced every final label
  from the three-worker run, including the blank. The four-second snapshots from the extended
  runs also matched all 36 final label lists.
- **Capture integrity.** All 576 clips passed the blank reset, recorder state, elapsed time and full progress
  checks. The reader required a unique pixel match for every visible label. It found no clipped edges in
  the main run. Nine clips passed on a second attempt, one on a third, and `short_-4_14` passed after
  restarting the queue for that file. The other 565 passed on the first attempt. Retries were triggered
  by technical checks before scoring. Five of the 36 longer runs also needed a second attempt.
  All 36 single-worker runs passed on their first attempt. A valid blank stayed in the score.

Skimmer’s result describes its visible Raw Text display in the Windows I/Q Recorder. The one-second
snapshots can miss shorter-lived text. A repeated subset checks reproducibility on those recordings.
It cannot establish the latency or repeatability of every signal.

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

The [per-file data](cw-skimmer-static.jsonl) include the original references, all seven Vail outputs,
Skimmer labels, timestamps, attempts, hashes and the two extra captures (`solo` and `extended`) where
available. The [first comparison’s data](cw-skimmer-synthetic.jsonl) use the same IDs. Rescore from the repository root
with standard Python.

```sh
python tools/rivals/cwskimmer_score.py docs/cw-skimmer-static.jsonl
```

The 28 December 2026 run (UTC+13) used the [same binaries and Windows setup](cw-skimmer.md#repeat-playback-on-windows)
as the first comparison, including CW Skimmer 2.1.0.410 and Vail revision `43ddf8a`.
The [playback code](../tools/rivals/cwskimmer_play.py)
generated fresh Gaussian noise at the original synthetic generator’s background level (standard deviation
0.1 of full scale at 8 kHz). It seeded NumPy PCG64 from the first 16 bytes of the original WAV’s SHA-256,
interpreted little-endian. For `rx`, it applied the generator’s fourth-order 350 Hz high-pass and 1,100 Hz
low-pass filters. The margins contain background only. Each recording retains its original impairments.

We resampled the margins and the recording separately and applied the original gain divisor.
Comparing the PCM bytes confirmed that all 576 recording bodies exactly matched the silent-margin
run. We also checked the common PCM prefix of all 36 extended recordings. The primary run used three
muted instances on separate desktops. The silence run used two.

After building the tools and generating `build/sets/syn-test.jsonl` as in the first comparison,
run these commands in PowerShell. The 36-file checks use their own output directories.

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
