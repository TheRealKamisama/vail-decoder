# The joint decoder

The engine has a second decoder. A host that feeds it complex bins (`API_FeedBins`) gets one search over text, speed, timing
and carrier at once, instead of a chain of stages that each decide something and pass it on. `vail_decode` and vail-cli use it;
`API_Feed` (powers only) still runs the old one, whose output has not changed.

| | Old decoder | Joint decoder |
| --- | ---: | ---: |
| weak signals: 18 to 30 WPM, −4 to −14 dB, seven conditions (`weak.py --full`), CER | 21.4 % | **5.0 %** |
| ... SNR at which 10 % / 25 % of the letters are wrong | −8.9 / −11.0 dB | **−12.8 / −14.0 dB** |
| 12 to 40 WPM, uneven keying, fading, drift, static, a second station, at higher SNR (`eval.py --seeds 4`), CER | 0.2 % | **0.0 %** |
| 15 recordings of real telegrams ([telegrams.md](telegrams.md)), best channel, CER | 41.9 % | **8.7 %** |
| 240 stations on six synthetic I/Q bands ([iq-bench.md](iq-bench.md)): found | 77 % | **90 %** |
| ... CER | 22.2 % | **10.6 %** |
| 26 recordings without Morse, 67 minutes ([engine-confidence.md](engine-confidence.md)): symbols vail-cli prints | **89** | 145 |

How it compares with other decoders is in [versus.md](versus.md).

## The idea

The old pipeline decides whether the key is down (`ENV`), then how long the elements are (`SEG`, `STA`), then which letters they
make (`CVD`). Each stage is good, but what it throws away is gone: a dot that was doubtful to `ENV` stays doubtful even if the only
letter it could belong to, in the only word that fits, at the speed the sender has kept for a minute, needs it.

The joint decoder keeps many readings of the whole message side by side. Each one is a complete story: this text, sent at this
speed with these habits, on a carrier of this strength, phase and frequency. Every 10.6 ms each story says what it expects to
hear, and is scored by how well that fits what was heard. The best few thousand live on. A story that has read a word right
expects the next letters, the next edges and the phase of the next mark, and all of that helps it at once.

It also uses the phase of the carrier, which the old decoder never sees, as its spectrum has only powers. Knowing the phase is worth
about 2 dB in theory at the SNRs where copy breaks down, and only a decoder that follows a story from mark to mark can know it.

## What the decoder is fed

One complex sample per frame and channel (`JCH`, `src/jch.c`). The bins of a frame are the same 128 ms of input seen at frequencies
7.8 Hz apart, so a weighted sum of the 25 around the carrier is the input seen through another window. The weights make that window a
root raised cosine pulse one frame long. Its samples have white noise from frame to frame (94 Hz of bandwidth, one sample per
94 Hz: nothing is counted twice, nothing is lost), and signals more than about 80 Hz away are shut out.

`JCH` runs 40 frames (0.43 s) behind the input, so that it knows what comes next when it settles

- **the carrier's frequency**: the strongest line in a 256-point spectrum of the channel's own samples, every 4 frames. 1.6 s of them go
  into it, over which a transmitter that drifts smears its line. If the line is not as sharp as it can be, the spectrum is also taken
  with other rates of drift, up to 22 Hz a second, and the rate that keeps on giving a sharper line is followed;
- **the noise**, from the bins 8 to 17 away on both sides and from the quiet part of the channel's own samples, over 0.4 s
  to each side of the frame. What is loud in those bins while the channel itself stays 15 dB quieter is a signal that has not been found
  yet, not noise. And there is always some: it is taken for no less than 70 dB below the strongest signal in the band, as in the digital
  silence of a closed squelch rounding errors would pass for signals;
- **neighbours**: a station closer than 18 bins is nulled by the shape of the filter, or, if nothing is on the other side, removed with
  its mirror image. The clicks of its keying count as noise in the frames in which they fall, and the noise is not taken from bins
  that it reaches. What has been found nearby but is not yet proven to be a station is left out of the noise only (12 bins away
  or more: of a closer one something is in the samples too);
- **crashes of static**, which raise the whole band in one frame: that frame's noise is raised by as much, so it says little.

## The search

`JSD` (`src/jsd.c`). A hypothesis is a path through the code trie. It carries its own estimate of everything about the sender, learned only
from the elements on its own path:

| | What is estimated | How |
| --- | --- | --- |
| Timing | dot length, weight, ratios of dash, letter gap and word gap, with their covariance; jitter | a Kalman filter on log lengths |
| Carrier | amplitude, phase, rotation, and their change (fading) | a Kalman filter on the complex samples |
| Fading rate, level | how fast the carrier changes; how strong marks are | from how well it was foreseen |
| Text | the state of the language model | |

There is no phase in which the speed is acquired. A transmission starts as 18 hypotheses from 6 to 100 WPM, and those that are wrong
lose. The score is the log likelihood ratio against "there is no signal", so it needs no threshold on level, and an edge may fall
anywhere within a frame: the frame's own sample tells what part of it was on.

Two hypotheses are merged only if they agree on the running segment, the letter begun, the speed (within a bin of a logarithmic
scale), the language model's state and the sender's ways (below). At most 12 nats below the best and at most 3000 of them are
kept. On a clear signal that would leave a few dozen, and a surprise the model does not know, such as a slip of the hand or an echo of
another kind, could throw out the right one for good, since each frame of a clear signal says so much. So the best 150 stay up to 40 nats
behind in the first 10 s of a channel, and from then on if it surely is Morse, as far as a quarter of the effort allows. On the seven
telegrams of the dev set there are 67 errors with them and 80 without.

### The sender's ways

Some habits are yes or no, and a hypothesis that averages over both fits neither. These are settled once per sender, one way and the
other, and each unusual one has a price in nats:

| Way | What it means | Price |
| --- | --- | ---: |
| anew | every mark starts at a phase of its own: a keyed oscillator, or a program that makes each tone afresh | 5 |
| wide | letters set apart for a learner (Farnsworth) | 4.5 |
| brief | dashes much shorter than three dots | 5 |
| room | an echo after every mark: a loudspeaker and a microphone | 6 |

**Echoes.** In a recording made with a microphone the tone does not stop when the key goes up. Measured on real recordings, what
follows is not noise of falling power but a fading copy of the tone: each sample is about 0.75 times the last one (20 dB in 85 ms,
longer than a gap at 15 WPM), and only 2 to 10 % of its power is unexplained. So the echo is tracked like a carrier: its first step
over the mark's own carrier (learned by each hypothesis), and its fall. It is subtracted while the next mark builds up. On the seven
telegrams of the dev set, some of them recorded that way, the errors are 6.2 % with this and 29.9 % without.

**Chirp.** A transmitter whose supply sags is off its frequency for the first few tens of milliseconds of every mark, so the phase
swings by about the same angle each time. Each hypothesis learns that angle together with the carrier, as a bias whose effect on the
tracked phase and rotation is known. On 180 synthetic messages with 0 to 40 Hz of chirp (time constant 8 to 35 ms, 20 to −5 dB) this makes
19 errors in 5423 characters instead of 62. The gain is in two messages that go wrong as a whole without it, while ten others lose a letter or two
to it. On the dev sets it makes no difference. The old decoder, which never looks at the phase, has 8.2 %.

### What is heard in a pause

Between transmissions the search holds an "idle" hypothesis, and anything the noise model does not foresee would be evidence for Morse. So
it may take the noise for louder than it was told (at a price, which is low behind a narrow receiver filter, where the noise beside the
channel says nothing), and no single sample counts more than 6 nats: a click is a click. Within a transmission, something weaker
that is heard while the key is up may be another station.

### Stations that take turns

After 3 dots of silence a hypothesis may end the transmission. The next one may start afresh in speed, level and ways, at a price. So a
weak station that answers a strong one on the same pitch is read with its own level. The end of an over is written as two spaces.

### What hypotheses share

Most hypotheses hear the same and differ in what they have read. So what each one knows is kept in three parts: what it is worth and what
it reads (28 bytes), the sender's timing (160 bytes), and the carrier with the segment that runs (164 bytes). Those that have learned the
same from the same elements have a timing in common, or a carrier, and a step is worked out once for each carrier instead of for each
hypothesis. With two clear stations, 151 hypotheses share 32 carriers and 39 timings on average; at −13 dB, 383 share 203 and 206.

Nothing is set aside for the 3000 hypotheses there may be. All arrays grow with what is needed, and every 11 s a channel gives back what it
has far too much of, as after its first moments, when every speed is still open. If there is no memory for more, decoding goes on with the
hypotheses there is room for; without any for a step's work, that step is passed over.

## The language model

`LNG` (`src/lng.c`, table made by `tools/lnggen.py`) says how likely each character is after the text so far. It is a mixture of

- a character model that looks back up to six characters, cut down to 79,000 entries (310 KB, and 134 KB of memory to find the way
  about in them), trained on synthetic traffic (`tools/cwtext.py`: QSOs, contests, nets, telegrams) and the letters of public-domain
  books;
- a model of the word's shape only (letter, digit, slash, stop), which is what callsigns, reports and serial numbers have in common.

The books are Project Gutenberg's numbers 1661, 308, 36, 74, 1342, 844, 2701, 120, 215, 98, 345, 5200, 1184, 205, 3825 and 2852. Only
counts of letters were taken from them.

That is for text. In code groups every letter comes as a surprise to it, so there is a second mixture, in which all letters are equally
likely, all digits, and all stops, and only the shape of the words counts. Which of the two applies is learned from the text so far, by
each hypothesis for itself: the state keeps the odds of groups against text, in eight steps. Random groups cost 3.5 nats a character
instead of 3.9 (3.3 is the least possible), and plain text costs what it did. On the dev half of cwformer's own set, which is mostly
random groups, the errors are 15.9 % with this and 16.8 % without.

The model never forbids anything. Its weight is that of an honest probability, so with a clear signal the text is what was sent,
spelling errors included, and only where the noise leaves two readings about equal does it decide.

## Is it Morse?

Two more searches run beside the one for the text, on the same samples and with the same model of the carrier: one for keying of any
other kind, whose marks and gaps know no dots and dashes, or are those of a data signal (`key_step`), and one for a carrier that is
simply there, which nobody keys (`still_step`). How much better than these Morse explains the last 10 s is the best evidence there is.

`vail_channel_confidence` of a joint channel adds up, in nats:

- how much better Morse timing explains the lengths than lengths at random would, less how unusual the speed is (at 5 or 100 WPM, 7 nats),
  and how much better it explains the gaps than that other keying does;
- up to 12 more when both of these are high and Morse is well ahead of the steady carrier. A weak station's letters are never sure, but
  after a while this is; and up to 20 less when Morse is hardly ahead of it: the search can see words in a faint steady carrier;
- how sure the search is of the last letters, against what it is of letters it makes of noise;
- how likely they are to follow one another, by the model for text alone. That counts only up to what most texts reach: beyond it, the
  model alone has written the text;
- whether the phase is turned over from one symbol to the next (`jch_turning`): PSK31 is, by 0.6 to 0.9 of the possible, and no keyed
  carrier in 11,600 looks at Morse was by more than 0.3;
- whether another tone is sent just while this one is not (`watch_shift`): the correlation of the channel's power with that of every
  other bin that has about as much. RTTY and FT8 reach −0.8 to −0.95. Morse stations stayed above −0.35 in 3,605 looks, with other
  stations sending beside them.

vail-cli shows a line from a score of 1.

## The band

`JBM` (`src/jbm.c`) finds the signals and runs a `JCH` and a `JSD` on each.

- A new channel begins with the last 5.4 s, which the engine keeps, so the first letters are not lost. When its carrier turns out to be
  elsewhere, or another station to be beside it, it reads its beginning again with that known.
- Signals that have been read are taken off the band before others are looked for. A peak that lights up only when a strong
  station keys is that station's clicks or its image, not a station; and one that is as wide as static, with all the bins 3 to 6 away
  on both sides about as high, is static. How close stations can be: [close-signals.md](close-signals.md#with-the-joint-decoder).
- Where there is hardly any noise, the clicks of a strong station are heard everywhere in the band, and a channel whose own station has
  stopped would read them. So what a channel hears in 1.1 s counts as silence if hardly anything in it stood out from the bins on both
  sides.
- Two channels that come within 1.6 bins of each other are one. The one that hears it better stays.
- A channel follows its carrier. When another station begins on another pitch nearby, it goes there, and what it has read
  already is not read again by a new channel.

## Effort and cost

The search costs what the signal leaves open: a clear one a few dozen hypotheses, one at the noise's edge up to 3000. All channels of
an engine share a budget (`VAIL_EFFORT`, 6000 hypotheses; `API_Effort`, and `vail_share_effort` for several engines), and what is surely
not Morse gets a quarter of a share. vail-cli makes the budget smaller while decoding falls behind a sound device or an SDR, so that
it reads weak signals a little worse then, instead of losing input.

A shared budget is a limit for all the engines together, however many they are: a new channel gets its part at the next
`vail_share_effort`, and nothing is held back for it in each engine. A channel is of no use with fewer than 48 hypotheses. If there are more
channels than the budget has room for, they take turns: pinned channels first, then stations, then what has been begun, then what waits,
and last what has not turned out to be Morse in 5 s.

Measured with `tools/bench.sh` on one core of a laptop-class processor (Zen 2), five minutes of audio each, as multiples of real time. FE is
included, except in the first row:

| | Joint decoder | Old decoder |
| --- | ---: | ---: |
| an engine that is fed noise (an empty slice of an I/Q band) | 12,900× | 18,500× |
| noise | 850× | 900× |
| two stations, clear (20 and 25 WPM) | 240× | 170× |
| six stations | 80× | 60× |
| memory, engine that hears nothing | 0.56 MB | 0.1 MB |
| memory with two stations, on average and at most | 1.0, 1.5 MB | 0.7, 1.5 MB |
| memory with six stations | 1.5, 2.0 MB | 1.3, 1.7 MB |
| memory with one station at −13 dB | 1.8, 3.6 MB | 0.8, 1.9 MB |

One station of 22 WPM takes 260× at −6 dB, 230× at −10 dB and 140× at −13 dB, and 260× at any level with the old decoder. The extra
hypotheses of clear signals are about half of what those cost: without them (`-DJSD_FEW=0`) two stations run at 470×. vail-cli on whole
I/Q bands, four cores, beside the version of it that had the old decoder:

| | Joint decoder | Old decoder |
| --- | ---: | ---: |
| 96 kHz of 20 m, 175 s | 8.9×, 0.16 GB | 14×, 0.25 GB |
| 96 kHz of a busy 15 m, 751 s | 7.7×, 0.17 GB | 7.5×, 0.45 GB |
| 250 kHz with 70 stations, synthetic, 120 s | 5.7×, 0.35 GB | 7.1×, 0.75 GB |
| ... 70 kHz of it, 15 stations | 9.8×, 0.17 GB | 11×, 0.26 GB |

## Leaving out a part of the band

`API_Exclude` takes a flag for each bin. Where it is set no channel begins, one that is there ends, and only what `API_PitchLock` holds is
decoded. So a host saves the work for data modes and carriers, and a station beside them is still heard: the engine goes on seeing the
whole slice, takes a signal that is left out off the band and out of its neighbours' samples as it does with one that has a channel, and does
not take its key clicks for a station. A signal whose key is never up, as a carrier or data, has no clicks. While such a one has a channel,
a station 10 dB or more below it and up to 160 Hz away gets none, as it could be the other's keying; once it is left out, that station is read.
Character errors of a station of 25 WPM and 15 dB, six messages each, beside another signal that is stronger by so much:

| Beside it | 40 Hz | 60 Hz | 90 Hz | 120 Hz | 150 Hz | 200 Hz |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| a carrier, +20 dB | 100 % | 100 % | 100 % | 100 % | 100 % | 0 % |
| ... left out | **0 %** | **3 %** | **5 %** | **0 %** | **0 %** | 0 % |
| a carrier, +35 dB | 100 % | 100 % | 100 % | 100 % | 100 % | 1 % |
| ... left out | **0 %** | 95 % | **9 %** | **0 %** | **0 %** | 1 % |
| a station, +20 dB | 2 % | 1 % | 0 % | 0 % | 0 % | 0 % |
| ... left out | 2 % | 0 % | 0 % | 0 % | 0 % | 0 % |
| a station, +35 dB | 100 % | 97 % | 0 % | 0 % | 0 % | 0 % |
| ... left out | 100 % | 97 % | 0 % | 0 % | 0 % | 0 % |

## How soon the text comes

From the end of a letter to the moment `vail_channel_text` has it right, median over 27 messages at each speed (15, 3 and −6 dB):

| | 15 WPM | 25 WPM | 35 WPM |
| --- | ---: | ---: | ---: |
| a new station's first letter | 1.2 s | 1.1 s | 1.1 s |
| ... with the old decoder | 3.4 s | 2.1 s | 1.6 to 2.1 s |
| later letters | 0.8 s | 0.7 s | 0.7 s |
| ... with the old decoder | 1.5 s | 1.4 s | 1.4 s |

Of that, 0.43 s are `JCH`'s look-ahead, and the rest is the gap that has to be long enough to end the letter. What is shown can still change
as the search learns more.

## Interface

```c
int  API_FeedBins(vail_api *h, const float *bins, float outside);  /* VAIL_N_BINS pairs re, im, one frame */
int  API_Flush(vail_api *h, int silent);                           /* the input has ended */
void API_Effort(vail_api *h, int hypotheses);
void vail_share_effort(vail_api **h, int n, int hypotheses);
void API_Exclude(vail_api *h, const uint8_t *bins);                /* VAIL_N_BINS flags: where no signals are to be looked for */
int  vail_channel_places(const vail_api *h, int idx, vail_place *out, int cap);
```

`vail_fe_bins` gives the bins of a frame, `vail_iq_complex` those of an I/Q slice. Everything that reads channels (`vail_channel_text`,
`vail_channel_chars`, `vail_channel_confidence`, ...) works as before. An instance keeps the decoder it was first fed for.

## Tried and left out

Each was measured on the dev sets and did not pay:

- **Free chirp**: a swing of any size at a price at any mark, instead of one angle per sender. It explains fading and other stations
  away as chirp: 5.6 to 6.1 % errors on the synthetic set instead of 5.2 %.
- **Looser timing**: wider spreads for the ratios of dash and gaps, for everybody. Hand-sent traffic reads no better, and clean on-air
  clips worse (25 to 29 errors instead of 22). The odd habits are a way of their own instead.
- **Keeping apart what differs only in the odds of code groups**: two readings with the same text then hold two places, and near the
  noise others are crowded out (13.1 % instead of 12.5 % on the clips from −14 to −10 dB).
- **More hypotheses**: a budget 30 times as large reads crowded I/Q bands no better.

## Reproducing

```sh
./build.sh && ./build/test_conformance                      # with the joint decoder's own tests
python3 tools/versus_sets.py syn SETS                       # and qso, field, telegrams: see its header
python3 tools/versus.py SETS/syn-dev.jsonl --dec build --by snr
python3 tools/weak.py --full; python3 tools/eval.py --seeds 4
```

`-DJSD_ANEW=6.0f` and the like in `CFLAGS` build a variant: every constant that was tuned is a macro. `tools/lnggen.py` makes the
language model's table.
