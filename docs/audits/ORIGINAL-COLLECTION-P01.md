<!-- SPDX-FileCopyrightText: 2026 MontroneDSP -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->

# SWARA PRO Original Collection

The collection contains 284 independently authored presets across ten musical
categories. Each of the 71 named designs has four treatments with different
oscillator relationships, articulation, modulation, mix processing, or
rhythm. The sequenced patches include 32 authored patterns.

The only musical brief borrowed from P01 is its category list. The generator
uses the native control schema and its own recipes, names, and motifs. Its
inputs contain zero acquired patches, patch metadata, and audio examples.
The output is licensed under GPL-3.0-or-later.

| Category | Presets |
|---|---:|
| Bass | 36 |
| Leads | 32 |
| Sequences | 32 |
| Arpeggios | 28 |
| Drones | 24 |
| Pads and Duo sounds | 28 |
| FM and metallic textures | 28 |
| Percussion | 28 |
| Experimental | 24 |
| Sound effects | 24 |

Open the factory selector and choose **Original Collection**. The first 57
program slots retain their previous assignments. The new programs use the
existing APVTS preset loader and sequence state, with stable IDs for DAW
session recall. The external Community Collection has its existing rights
gate.

## Reproduce the catalog

```bash
python -B Tools/generate_original_factory_presets.py \
  --header "$P01_BUILD/OriginalFactoryPresetData.h" \
  --manifest "$P01_BUILD/original-presets.json"
cmp "$P01_BUILD/OriginalFactoryPresetData.h" Source/Plugin/OriginalFactoryPresetData.h
```

The manifest records each name, category, parameter state, sequence, and state
digest. `SwaraXTFactoryPresetRender --original` checks the native browser,
round-trips each sound through plug-in state, and renders three phrases per
preset. `--demos` writes ten WAVs from the same engine, one per category.
