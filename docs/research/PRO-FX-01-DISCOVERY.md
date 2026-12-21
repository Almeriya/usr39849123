# PRO-FX-01 · FX-00 source audit

MontroneDSP · Private desktop preview

## Authorities

Private main e86e394e6e783c5a43d9f2810031f210f1980750 contains the P01
catalog and Apple research. Its only differences from d710f56 are the ten
Apple tools and one workflow. Public FM1 fa20b23cf53e0134901a0341297acd61d9ade19f
is a read-only musical reference. Shruthi ROM is 56bfe78a27cd7430ab4531439d4efc2834353b17.
No acquired community patches enter the build. P01 generates 71 designs ×
four treatments, 32 authored patterns, ten categories and durable IDs after
eleven native, forty Shruthi and six APVTS programs. Reproducing the header
in external storage gave a byte match.

## Desktop signal and control ownership

1. PluginProcessor admits a complete control/sequence update behind its nonblocking
   state gate. An empty callback handles MIDI release without advancing audio.
   PatchBridge selects DSP expansion CVs when a program is active. X 0–127
   and Y 0–63 become base bytes in steps of two/four, then Voice adds matrix
   modulation at 14-bit precision. SwaraXtEngine takes cv_1 and cv_2 each
   40 native samples (1.020 ms). Host transport BPM when synced or the internal
   sequencer tempo is rounded and bounded to 40–240 for this board.
2. The selected original or HD oscillator/mixer stream enters the post-mixer
   trim and synthesis switch ramp. The selected Classic or Dual path reconstructs
   VCA CV, applies gain before filter decimation and preserves Dual latency.
   This float signal is the last unquantized point before legacy FX. Stable
   Off bypasses board conversion and reconstruction entirely.
3. BoardProcessor::processClassicFx rounds finite input × 2048, ties away
   from zero, saturates to −2048…2047, executes signed code operations, then
   divides by 2048. BoardArithmetic models AVR wrapping, floor shifts, byte
   multiplication and the separate ±2047 clip. BoardEffects owns 1281 signed
   bytes with 1280 active delay cells, 1024 comb/loop/pitch cells and a guard.
   Pitch and loop encode silence as offset binary. The ADC/DCA path in
   processBoard is a separate model, outside this shipping call chain.
4. Active legacy output gets one native v03 Chebyshev magnitude fit, followed
   by master (4 ms ramp), quality and program gain *before* host SRC. Program
   changes fade down over 120 native frames, reset at a block boundary, then
   fade up over 120. Native rate is 20 MHz / 510. Hybrid SRC uses 2× halfband
   and a short fractional interpolator at/above native, adaptive FIR below.
   Other build profiles retain the selected qualified converter.
5. The host pole is 0.7 Hz. Clean Classic Off may bypass after the history
   guard. Dual, active FX, contaminated history, panic and drains stay protected.
   One scalar is copied to both output channels after emergency declick.
6. A closed VCA alone cannot retire a tail. BoardProcessor observes two seconds
   of quiet and checks the circulating code invariant before retiring a constant
   bias. Loop record and valid playback retain ownership. The engine requires
   settled controls, no CV modulation and constant SRC history for terminalFxBias_.
   Dormant control advances the firmware clock and retired pointers. Wake restores
   bias into the converter and DC history. Panic silences queued audio and holds
   a recording until a replay CV edit. A host wet tail needs its own lifetime
   after native silence, independent of these proofs.
7. Factory recall defaults APVTS first, preserving synthesis selection and
   optional sequence controls. Generated APVTS records can explicitly set board
   parameters. User sounds pass through restoreState with fromPreset true.
   Host sessions use false, restore lock state and resolve Original IDs.
   Complete missing FX records before publication. Exclude protected parameters
   during both factory passes to avoid transient automation. Never store audio RAM.

## Program correspondence

| Choice | Musical rule retained in Fine | Numerical change from legacy |
|---|---|---|
| 0 Off | Direct voice | No response or quantizer |
| 1 Distortion | Fold then fuzz, independent amounts | Interpolate both 4096-entry ROMs |
| 2 Crush | CV rate grid and selected signed bit mask | Quantize here deliberately |
| 3 Comb + | Positive resonator and additive tap | Fractional physical period, float state |
| 4 Comb − | Reverse loop polarity | Same stable convex read |
| 5 Ring Mod | ROM increment and half-amplitude signed sine | Continuous phase and wave interpolation |
| 6 Delay | First return only | HD full clock or textured Fine Legacy |
| 7 Delay FB | 85/256 feedback | Separate wet and feedback reads in HD |
| 8 Delay Dub | 224/256, dark successive repeats | Wall-clock poles for return and feedback |
| 9 Crush Delay FB | Raw sample-and-hold, 85/256 | Keep aliasing, no accidental 8-bit store |
| 10 Crush Delay Dub | Raw hold, 224/256 | No ordinary HD damping |
| 11 Delay 1/16 | Tempo × 3, feedback X | Preserve integer ROM index |
| 12 Delay 1/12 | Floor of tempo × 9/4 | Same |
| 13 Delay 1/8 | Floor of tempo × 3/2 | Same |
| 14 Delay 3/16 | Tempo unscaled | Same |
| 15 Looper | Y below 128 records, replay transposes against recorded X | Float samples and interpolated circular playback |
| 16 Pitch | ROM ratio, heads half a window apart | Fractional taps and continuous overlap |

The 40–240 BPM sweep against ideal beat fractions gives signed timing errors
in milliseconds of [−0.150, +0.122], [−0.200, +3.446], [−0.250, +6.110]
and [−0.279, +0.443] respectively. Preserve them. Free periods span 1960–38967
native frames and synced periods reach 44135. At X = 254 the old /31 write
clock is 1265.02 Hz. Greater word length cannot prevent 997 Hz and 4 kHz
folding on that clock.

## Firmware and upstream cross-check

- 8cf5789 (91430) made Fine the active board. Its 1280 signed 16-bit cells,
  phase-clocked decimation, input/output poles and held samples preserve the
  coarse repeat texture. ae25f6d (91431) added full 44.1 kHz storage for seven
  delays. 6020405 restored the 91430 option beside HD. 484a0db isolates old
  profiles. 47e5bae fixes capture of configured effects across temporary bypass
  and implements separate lock/recall. The panel and audio snapshots agree on
  shared delay mode, independent Clouds and clearing transients at handoff.
- fine_delay.h uses age-invalidated storage, cubic wet versus linear loop taps,
  512-frame latest-request handoffs, one control code per frame and Dub poles.
  The two raw programs intentionally skip the decimation filters. Firmware
  rails, fixed-point feedback truncation and 44.1 kHz DAC coefficients are
  platform measures. The desktop needs physical times and a new response fit.
- Clouds f4cfa7697095a28d292bff758beb51deb49b5a86 and stmlib
  e3bd7c9cc00e4364166f9905c0509b6ffd0535ec are the independent MIT authorities.
  granular_processor.cc sets diffusion .7 and input gain .2 on L+R. The
  standalone header defaults differ. Four input allpasses feed two cross-fed
  low-pass / signed allpass pairs with doubled stereo returns. The first
  diffuser rewrites offset 100 and only the second tank read is modulated.
  Scale tail indices, not reservations. The stmlib approximate resonators
  update at 1 kHz. FM1 interpolates their trajectories, separates the three
  control laws, and scales damping from 32 kHz. Omit Q12/Q16 packing, frame
  worker, output rails and the older rational rate bridge.
- Test authorities include the desktop firmware oracle, exact native and
  integrated parity, post-DAC polynomial, loop ownership and state publication.
  FM1 fx_reference/fx_fine, delay integrity/modes/DC and listening probes,
  Clouds core/native/parity/long, tail and RC persistence tests supply failure
  cases. Preserve original goldens. Compare new effects against analytical
  identities and the independent upstream renderer.
- Apple CallbackBench uses warmed wall and thread timing with every miss
  counted. Its native AU host, BoardReplay, LibmContract, hosted source guards
  and PGO scripts remain unchanged. A direct Linux callback measurement must
  identify its own host and cannot qualify either Mac architecture.

## Decision

Keep legacy arithmetic and the default path intact. Select unmastered audio
only for the new host stage, reusing the existing SRC. Apply Fine once, then
Clouds, then final volume and channel-specific protection. Keep an independent
drain when voice rendering sleeps. Use bounded age-based reset and never
serialize processing buffers. No new renderer becomes the compatibility default.

## Frozen local evidence

The Release capture precedes production changes. The independent capture
executable links the same production library as SwaraXTFactoryPresetRender.
The baseline directory holds 285 Legacy and 852 Original phrase rows, 341
state and musical digests, the old project fixture and 222 callback scenarios
(61,425 timed blocks). Four unmodified algorithm, wrap, native parity and
reconstruction tests passed. SHA256SUMS covers the executable pair and data.
