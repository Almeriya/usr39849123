# PRO-FX-01 · Session and sound compatibility

MontroneDSP · Desktop engineering preview

## Automation contract

The original 95 positions and synthesis HD at index 95 stay in place. Board
program is still Off plus sixteen choices. X remains 0–127 and Y remains 0–63.
Both CV destinations still come from the patch matrix. The following six
parameters append with JUCE version hint 4. The project keeps its existing
versioned state container.

| Zero-based index | Host ID | Domain | Default when missing |
|---:|---|---|---|
| 96 | fx.renderer | Legacy / Fine | Legacy |
| 97 | fx.delayMode | Legacy / HD | HD |
| 98 | clouds.on | Boolean | Off |
| 99 | clouds.mix | 0–127 | 54 |
| 100 | clouds.decay | 0–127 | 104 |
| 101 | clouds.damp | 0–127 | 75 |

HD delay is inert until Fine and an eligible program are selected. Fresh
instances, all 57 older assignments and the 284 Original sounds remain on
Legacy with Clouds disabled. No catalog data or program slots are repurposed.

## Restore transaction

Before APVTS replacement, all nine effects fields are checked on the incoming
tree. Missing entries use explicit defaults. Duplicate, malformed, fractional
and out-of-range values are rejected before publication. This includes malformed
FX entries in a sound even when the recipient has locked its FX. Unknown
parameters follow the existing schema policy. The project property fxLocked
defaults to false and remains independent of sequenceLocked. It is not a
tenth automation parameter.

| Operation | Behavior |
|---|---|
| Recall sound with FX Lock off | Load program, X/Y and all six new settings, including missing-field defaults |
| Recall sound with FX Lock on | Preserve these nine values while loading the source matrix and other unlocked data |
| Factory recall with FX Lock on | Exclude FX from the reset pass and from explicit native and APVTS assignments |
| Save or overwrite a sound | Store the actual nine controls, omit the project FX lock |
| Restore a project | Load the stored settings and both locks, irrespective of the live lock |
| Panic or prepare | Audio histories are transient. Preset records contain no delay, loop or tank samples |

The existing factory ID lookup still resolves the Original collection. A host
reassertion of the current program retains the existing no-reload behavior.
APVTS was constructed without a local UndoManager. Host undo/redo remains a
host-level check. No extra undo stack or local state format was introduced.

## Acceptance checks

The integration executable exercises all 341 factory selections locked and
unlocked, sound save while locked, an overwrite, incoming matrix values,
independent sequence protection, project rollback, malformed values, duplicate
records and migration of a historical sound fixture. Its optional
SWARA_FX_OLD_SESSION input was set to the project serialized by the actual
unmodified P01 processor at program 57. It must restore Legacy, board Off, X 47,
Y 14, HD delay dormant, Clouds Off and 54 / 104 / 75. A separate capture hashes
the historical parameter prefix and sequence for every program. Whole serialized
hashes intentionally change because six records and a project property were
added. The comparison also strips exactly those additions from one project and
checks the complete remaining XML tree.
