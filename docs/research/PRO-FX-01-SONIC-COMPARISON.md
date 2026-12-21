# PRO-FX-01 · Listening guide

MontroneDSP · Private preview

Set a comfortable monitor level before comparing. The review/listen directory
contains stereo 48 kHz float32 WAVs. No file was normalized, compressed or limited.
A/B pairs have matching input and master settings. Differences in loudness are
part of the transfer being evaluated. Use identical monitor gain. Do not mix the
two takes together except for a polarity-inverted null test.

## Start with three comparisons

1. **Board / 07 Delay FB**. A uses the original 12-bit board with 8-bit storage.
   B uses the full-rate Fine HD delay. C retains the coarse clock and held
   samples on Fine's float line. Listen for descending apparent pitch, whistle
   or grain on C versus a stable repeat on B. The initial voice also passes
   through the selected board response.
2. **Board / 08 Delay Dub**. Compare the first reflected attack and how quickly
   the top end recedes. A sustained bright repeat would indicate that the
   intended Dub damping was lost.
3. **Tails and motion / 01–03**. Identical excitation with no effects, Clouds
   alone and HD Dub feeding Clouds. Compare the center attack and asymmetric
   decay on headphones. Check summed mono on a fixed-gain monitor path too.

## Complete audition

- Board / 00 has the frozen Off render, candidate Off and Fine selected with its
  board Off. The three should null. Then play A/B for every board program
  01–16. Crush and the two Crush Delays deliberately keep their rough clock.
  The positive and negative comb should retain distinct resonances. The Looper
  starts recording and switches to replay at callback 160. Pitch retains the
  overlapping moving windows.
- Tails and motion / 04 steps sync feedback every three callbacks and sets
  Clouds decay to maximum. Tracks 05 and 06 use the internal melodic sequencer
  at 160 BPM dry and through HD feedback plus Clouds. Compare their timing.
  Track 07 uses two matrix destinations and repeated free-delay head changes.
  Track 08 moves tempo with feedback and amount at their panel ceilings and
  full-depth CV modulation. The latter two include the warmup tone used by
  the timing runner.
- Originals contains dry and HD feedback plus Clouds for Tunnel Lantern Pulse,
  Optical Current Rise, Nickel Chimes Strike and Spectral Knot Circuit.
  These are temporary render overrides of programs 129, 181, 237 and 301.
  The factory sources themselves are unchanged.
- The excerpts use fixed durations and may end before a long tail disappears.
  Use the long numerical drainage tests for retirement. The plots directory
  contains the alias spectra, board fit, quantization probe, echo shape and
  decay, stereo energy, correlation, DC and callback distributions.

## Reproduction

Run SwaraXTDesktopFxCapture with argument candidate in an empty review directory
beside the frozen baseline. The production SwaraXTFactoryPresetRender tool writes
original.tsv with --original and legacy.tsv with no argument. Select stdout for
the TSV data and record stderr separately. Run Tests/DesktopFx/review.py with
the review directory as the working directory. It rejects changes to any phrase
column other than callback time and compares the untouched parameter prefix,
sequence, order, original IDs, historical session content and raw stereo samples.
It decodes every exported WAV to check its float bits. The two stress WAVs come
from the separate --timing mode and timing.py. Both scripts require NumPy,
SciPy and Matplotlib. Use separate directories for baseline and candidate.

Owner listening and the decision about Fine as a default remain open. No result
here authorizes changing a factory patch, installing a plugin or merging.
