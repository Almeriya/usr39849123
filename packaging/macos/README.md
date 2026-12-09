# SWARA XT 1.4.2 macOS Universal distribution

Hosted CI builds the immutable Universal candidate and produces ad-hoc sealed
packages for qualification. Production distribution uses the exact candidate
that passed the full hosted gate. With owner authorization, apply Developer ID
signing, notarize the customer artifacts and staple the installer on the
authorized local Mac.

## Assets

- `SwaraXT-macOS-Universal-v1.4.2.zip`: AU and VST3 bundles, skin examples,
  decorations, GPL license, font/artwork licenses, copyright, source notice.
- `SwaraXT-macOS-Universal-v1.4.2.pkg`: system-wide AU/VST3 installation.

Manual ZIP bundle layout: `Swara XT 1.4.2 macOS/AU/Swara XT.component`,
`VST3/Swara XT.vst3`, `Skin Examples/`, `Documentation/`.

The PKG installs to `/Library/Audio/Plug-Ins/Components/Swara XT.component`
and `/Library/Audio/Plug-Ins/VST3/Swara XT.vst3`. It has no post-install
scripts. Installation requires administrator authorization through macOS.

The manual ZIP is for users who prefer to install the whole AU/VST3 bundle
themselves, preserving its contents and signature. macOS 11.0 or newer is
the deployment target; actual host compatibility needs native testing.

## Qualification and package generation

The pre-existing `.github/workflows/macos-qualification.yml` universal-build
stage compiles one arm64/x86_64 candidate, checks both bundles and ad-hoc
seals, writes `unsigned-universal/provenance.json` and its SHA-256 inventory.

`scripts/macos/package_release_candidate.py` consumes **only that exact
candidate**. Inputs are the source checkout, pinned JUCE checkout, candidate
bundle directory, candidate full commit SHA, version 1.4.2, and a new output
directory. It refuses mismatched provenance, missing bundles, altered files,
incorrect identities or architecture slices, invalid signatures or dirty
source trees. The ZIP/PKG are roundtrip inspected and checksummed. CI never
touches already installed user plugins.

CI creates QA assets with ad-hoc signatures. Keep QA assets, hash inventories
and qualification evidence separate from the customer installer and manual ZIP.
Production uses the existing installer receipt `com.MontroneDSP.SwaraXT.Plugins.pkg`
and the full hosted gate, including native audio references, CTest and AU/VST3
host validation.

## Corresponding source

Provide GPLv3 corresponding source separately through the established source
availability procedure. Use the exact qualified macOS revision, recursive
Shruthi dependencies, JUCE 9.0.1 and build-local Apple compatibility overlays.
See `packaging/SOURCE.txt` for notices and build instructions. The separate CI
QA source archive records its dependency and source revisions for verification.
