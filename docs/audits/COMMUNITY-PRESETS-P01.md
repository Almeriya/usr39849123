<!-- SPDX-FileCopyrightText: 2026 MontroneDSP -->
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->

# Community preset expansion P01

The GitHub archive contains 486 Shruthi preset files from 19 contributor
directories. The inventory includes two ZIP banks containing 256 of those files.
The repository root contains a title-only README. The Shruthi subtree and both
ZIP banks contain preset files without redistribution terms. Contributor names
in the inventory come from directory labels unless independently verified.

| GitHub acquisition at `31f4fcfc5f32d4eb52a718b6fdac5436897cbb8c` | Count |
|---|---:|
| Downloaded Shruthi preset files | 486 |
| Exact file duplicates | 0 |
| Valid decoded presets | 485 |
| Distinct decoded states | 484 |
| Decoded duplicates, excluding names and framing | 1 |
| Invalid files | 1 |
| Valid presets with fidelity issues | 200 |
| Matches to the 40 existing Shruthi factory records by decoded state | 0 |
| Files pending redistribution clearance | 486 |
| Converted candidates and qualified presets | 0 |

The malformed file is `shruthi/rumperfilter/01_darkBell.syx`. Its patch transfer
is shorter than the firmware's 92-byte patch record. The fidelity issues include
oscillator variants, hardware-synchronized LFOs, omitted sequence data, and
secondary filter or effects settings without a verified board identity. A preset
may have multiple issues. Ambika data in the pinned upstream archive is outside
the importer and the counts above.

SyntHub publishes a count of 484 Shruthi entries. Its database rights statement
requires prior written permission for bulk extraction, and the device page
served an automated-access challenge on this workstation. Overlap between the
484 listings and the GitHub inventory is unknown. P01 has zero SyntHub preset
downloads.

- [GitHub source at the acquired revision](https://github.com/joegiralt/ambika-shruthi-instruments/tree/31f4fcfc5f32d4eb52a718b6fdac5436897cbb8c/shruthi)
- [SyntHub device count](https://synthub.roomi-fields.com/catalogue/)
- [SyntHub collection policy](https://synthub.roomi-fields.com/database-rights/)

## Local workflow

`Tools/prepare_community_presets.py` reads an immutable source archive and
emits the acquisition and quarantine manifests. It accepts a SHA-256 keyed
rights review file with the verified `author`, `license`, `evidence_url`,
`attribution` and `category` for each cleared payload. The optional
`display_name` transcribes hardware glyphs when needed. Additional, separately
acquired SysEx files can be reviewed using `--local-presets`. Each JSON array
entry supplies a path named `file` relative to the manifest and carries its
`source_url`, `directory`, and any known `author`, `bank` and `revision`.
The tool performs no network requests.

```bash
python -B Tools/prepare_community_presets.py \
  --archive "$P01_RESEARCH/acquisition/source-a/repository.tar.gz" \
  --revision 31f4fcfc5f32d4eb52a718b6fdac5436897cbb8c \
  --report-dir "$P01_RESEARCH/provenance"
```

`--qualification-catalog` writes source for a local audition candidate. A
candidate still needs its license notices, production-state and listening
comparison against the native and APVTS factory banks, and successful audio
qualification before promotion. Source and converted ownership notices remain
attached under the terms recorded in the provenance inventory.

The browser appends qualified entries under **Community Collection**, with
category submenus and author labels. The catalog is empty until a qualified
library exists. Community state uses a stable decoded-content identifier in
addition to the host program number. Existing factory program ranges and user
preset serialization continue to use their existing paths.

`SwaraXTFactoryPresetRender` links the same production archive used by the VST3.
It renders the factory programs across five MIDI pitches, varied velocities and
hold times, and a retrigger. It reports PCM fingerprints, peak, DC, RMS,
clipping, envelope-window energy, and maximum callback time. The
`--community` argument selects community programs and fails if the catalog is
empty. The source acquisition and quarantine remain local outside this checkout.
