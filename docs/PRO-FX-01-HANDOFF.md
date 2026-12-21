# SWARA PRO · Desktop FX listening preview

MontroneDSP · SteamOS x86-64 · Private engineering build

**For owner listening and host evaluation.** Existing sounds still use Legacy.
Choose **FX** in the GLOBAL panel, select **Delay FB**, raise **Amount** and
select **Fine**. Compare **Leg Dly** against **HD Dly**. Then switch to
**Clouds**, enable it and try the same part in stereo. Oscillator HD is
independent. Keep monitor gain low when exploring high feedback.

## Local delivery

The project root is `/run/media/deck/BUILD/SWARA-PRO-FX-01`. The isolated
worktree is `source/`, the Release tree is `build/`, and temporary files use
`tmp/`. The `baseline/` directory holds pre-change captures and their original
manifest. `review/` contains the following owner files. The preview keeps the
existing plugin identifier and Swara XT 1.4.2 version. Use a separate scan
location to avoid a host choosing an installed binary with the same identifier.

| File in review | Use |
|---|---|
| SWARA-PRO-FX-01-Linux-preview.zip | Linux standalone, VST3, notices and controls |
| preview/Standalone/Swara XT | Standalone executable |
| preview/VST3/Swara XT.vst3 | Complete x86-64 VST3 directory |
| SWARA-PRO-FX-01-Listening.zip | 52 stereo 48 kHz float32 WAVs, player, metrics and plots |
| SWARA-PRO-FX-01-Evidence.zip | Seven reports, revisions, checks, before/after logs, plots and 48 editor captures |
| SHA256SUMS | SHA-256 for all three ZIPs |
| audition/index.html | Switch between the three Delay FB examples with 1, 2 and 3 |
| listen/ | Raw takes at matched input and master settings with no normalization |
| gui/ | Editor snapshots for five skins, three sizes, loop and sequencing views |
| plots/ | Board transfer, alias spectra, echoes, precision, stereo field and timing |

From the review directory, run `sha256sum -c SHA256SUMS`. After extracting
the three packages into an empty folder, run the following command there.

```sh
sha256sum -c PREVIEW-SHA256SUMS LISTENING-SHA256SUMS EVIDENCE-CONTENTS.sha256
```

The additional manifest under baseline records the original on-disk freeze, including local executables
and raw audio omitted from the evidence ZIP.
The preview binaries have these SHA-256 values.

| Binary | SHA-256 |
|---|---|
| Standalone | `dc0081eb9dc16e511532d4ad26edd2ecd471a74445945f9557e738b7752c72f2` |
| VST3 module | `6dd70b9064c79b92b029f789d0431ad1337a3b4423b277f4e55415d201297523` |

## Source and checkpoints

Private repository `Almeriya/usr39849123`, local branch
`feature/pro-fx-01-desktop`, base `e86e394e6e783c5a43d9f2810031f210f1980750`.
Production revision `d42b24248f1d11d8b647cd14d9d6ffadfb3c9676`.
Qualification revision `a7cf0976f11184dbd02cfb1a2c9d91be98e790ec` uses
the identical Source tree `fc41c4399502c19519d8a9faec1ccd87d42ae9b2`.
The delivery revision including the handoff is in `review/REVISION.txt`.

| Revision | Scope |
|---|---|
| 5db4b60 | FX-00 source audit and frozen reference |
| 87c6d98 | FX-01A host-rate Fine board and response |
| 83a386f | FX-01B ROM-based HD delay |
| 89421f0 | FX-01C floating-point Clouds network |
| c86fae0 | FX-01D routing, gain, stereo output and protection |
| 65af8c5 through 260af0b | FX-01E editor, preset recall and FX Lock |
| e75dc4b through a7cf097 | FX-01F comparison tools, ownership correction and character tests |

The public FM1 source `fa20b23cf53e0134901a0341297acd61d9ade19f` stayed
read-only. The firmware contributed behavioral references. Desktop uses
the existing Shruthi ROMs at `56bfe78a27cd7430ab4531439d4efc2834353b17`.
Clouds `f4cfa7697095a28d292bff758beb51deb49b5a86` and stmlib
`e3bd7c9cc00e4364166f9905c0509b6ffd0535ec` supply the original tank and
modulation. Emilie Gillet's 2014 MIT notice is retained in the adapted header
and [third-party notices](../THIRD_PARTY_NOTICES.md) alongside the existing
project licenses. No third-party community preset sources were added.

## Evidence

- **Preservation.** All 852 Original and 285 historical phrase rows matched
  the frozen audio, MIDI-related inputs and statistics apart from elapsed
  time. All 341 program names, positions, historical parameter and sequence
  digests and Original IDs matched. All 222 common processor scenarios
  matched, including both oscillator modes, three Classic qualities, three
  Dual routings, all board choices, idle and longer renders. The 17 raw
  Legacy board captures matched byte for byte. Fine Off nulled against Off.
  See `review/preservation.json`, `matrix.csv` and the TSVs in both trees.
- **State and integration.** All 341 factory selections ran locked and
  unlocked. The old project fixture was loaded from the baseline processor.
  A separate XML comparison removed only the six additions and the project
  FX lock before matching the remaining tree. Saving, overwrite, malformed
  records, lock independence, two simultaneous processors, zero-sized blocks,
  oversized buffers, rate changes and panic were exercised. Forty sequencer
  MIDI events had identical byte and sample-position hashes with and without
  the new effects. The fixed Clouds toggle retained active loop playback on
  both renderers. See `logs/final-ownership.log` and `logs/recapture.log`.
- **Audio.** For the longest free time probe, Fine Legacy folded 997 and
  4000 Hz to 268 and 205 Hz. HD kept the intended peaks and reduced both
  folded bins below −120 dBFS. The uncompressed Clouds reference and desktop
  decay estimates agreed within 1% in the measured window. The maximum
  48 kHz impulse retired after 375.972 seconds. Intentional Crush, raw delay
  and Legacy textures remain available. No master limiter was added.
- **Real time.** On this Intel Linux processor the final uncontented run
  had zero misses in 20,827 callbacks. The worst elapsed time was 4875.576 µs
  against a 5333.333 µs period. Under compilation load four callbacks missed
  that deadline. The separate 105,300-block capture had three misses.
  Output matched between timing runs. These are processor measurements,
  excluding live host and audio-driver overhead.

## Qualification

The local build uses Clang 20.1.8, lld, CMake/Ninja Release and JUCE 9.0.4,
with shared test JUCE and production object groups. The standalone, VST3,
SwaraXTDesktopFxCapture, SwaraXTFactoryPresetRender and SwaraXTQualificationTests
targets share the same source. The historical session fixture uses
SWARA_FX_OLD_SESSION and snapshots use SWARA_BOARD_GUI_OUTPUT.

- **Final CTest run, 169 of 169 passed in 436.20 s.** No registered case
  was disabled or skipped. The sixteen requested legacy targets also passed
  in their own run. The optional heap probes ran separately in the editor
  test and both variants of the filter stress test.
- Four host-restore cases retain the suite's known-defect label. Injecting
  parameter, sequence, post or metadata faults reported an incomplete restore
  while saving a complete incoming state in each case. No exception escaped
  and a clean retry succeeded. Keep the existing warning treatment.
- The initial full run passed 166/169. Correctness expected the older version
  hint on the six new parameters. Dual SVF GUI expected a flat legacy menu.
  Workflow expected the previous font families. The last two test commits
  pin hint 4 for the six new IDs, all 57 category-ordered IDs and the fitted
  Adriatica Next 2P Fit and 2P Fit Cn families. The frozen and final program
  browser and font probes produced identical logs. The original PCM references,
  menu, font assets and production code stayed unchanged during these fixes.
  Both runs are included in the evidence ZIP as full and complete logs and XML.
- Across 159,200 directly instrumented calls in five separate Linux test
  executables, no linked heap allocations, frees, mutex locks or trylocks
  were observed inside processBlock. All 49 raw audio captures matched the
  uninstrumented run exactly. See the performance report for coverage limits.
- Final pluginval strictness 10, seed 13001, reported 31/31 cases successful.
  Its format-specific larger-block case skipped internally. The direct
  processor test processed 4097 frames after preparing for 128.
- Four standalone drivers passed ASan and UBSan with warnings treated as
  errors. The full JUCE binaries used Release options and emit warnings.
  Full-plugin sanitization was outside the measured coverage.
- The preview and listening archives passed byte checks for all 99 items,
  plus both manifests. All 52 embedded recordings matched the
  exported WAV bytes. Browser playback was not verified. The embedded
  browser blocked opening the local file.

## Decisions still open

Listen to all programs and check the stereo sum, Dub damping, delay movement
and long tail before deciding on any new-instance default. Do not normalize
the comparisons. The preserved historical phrases include 60 over-unity
samples across Follow!, pulsar, 1996 Sub Bass and Sport Sub. The Original
Collection had none. Deliberately extreme sustained input and high feedback
can exceed unity. At 255/256 the longest sync loop remained audible after
eight minutes. Topology changes can fade out an old program. A Clouds-only
switch preserves the Legacy board's recording, with a short route fade.

Native macOS, AU, Apple Silicon, Windows, live DAW suspension, host undo/redo
and owner listening remain open. Active Fine programs and Clouds use a
conservative infinite tail report. A host may continue processing silent
instances. Confirm real-device callback margins under contention before
release. This delivery remains local, without installation, merge, CI or
publication.

## Engineering reports

- [Discovery and program correspondence](research/PRO-FX-01-DISCOVERY.md)
- [Signal path and memory](research/PRO-FX-01-ARCHITECTURE.md)
- [Numerical validation](research/PRO-FX-01-NUMERICAL-VALIDATION.md)
- [Listening guide](research/PRO-FX-01-SONIC-COMPARISON.md)
- [Callback results](research/PRO-FX-01-PERFORMANCE.md)
- [Parameter and state migration](research/PRO-FX-01-STATE-MIGRATION.md)
