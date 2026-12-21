# PRO-FX-01 · Linux callback measurements

MontroneDSP · SteamOS 3.8.16 · Intel Core i5-8265U · x86-64

## Scope

Clang 20.1.8 Release builds use the production shared code. The Apple bench
is a native macOS host. Its source and workflow are protected. The Linux runner
adapts its one-third-second active warmup, wall and thread clocks, block deadline,
raw traces and separate scene runs. It invokes the real processor directly.
The numbers exclude an audio driver, host scheduling, GUI painting and plugin
wrapper overhead. AU, Apple Silicon, Intel macOS and Windows timing remain untested.

The timing pass uses 48 kHz stereo, 256 frames, a 5333.333 µs block period,
63 warmup callbacks, 1024 measured main callbacks per scene and a separate
375-block release plus 512-block late window for each sounding scene.
The idle case starts silent. MIDI scheduling, parameter writes, file I/O and
hashing are outside the clock interval. The wall interval includes the two
thread-clock reads. Timing records are preallocated. No outliers are discarded.

## Final main window without concurrent compilation

All figures below are wall time in microseconds. The final column counts
callbacks over one block period in the main window.

| Scene | Mean | p95 | p99 | Max | Misses |
|---|---:|---:|---:|---:|---:|
| Fresh idle | 52 | 72 | 84 | 104 | 0 |
| Off, Normal | 1512 | 1797 | 1918 | 3440 | 0 |
| Legacy Delay FB | 1522 | 1811 | 1946 | 3511 | 0 |
| Fine Distortion | 1456 | 1836 | 2216 | 3929 | 0 |
| Fine Legacy Delay FB | 1318 | 1557 | 1637 | 3316 | 0 |
| Fine HD Delay FB | 1307 | 1537 | 1628 | 3075 | 0 |
| Clouds alone | 1444 | 1840 | 2111 | 3387 | 0 |
| Fine HD Dub and Clouds | 1305 | 1537 | 1657 | 3360 | 0 |
| Off, High | 2000 | 2336 | 2449 | 4220 | 0 |
| High, moving HD heads and Clouds | 2051 | 2377 | 2496 | 3916 | 0 |
| High, sync feedback and Clouds | 2047 | 2400 | 2515 | 3953 | 0 |

The corrected build completed all 20,827 callbacks inside the period,
including warmup, release and late windows. The narrowest margin was
457.8 µs on Fine Legacy Delay FB, outside the main window. At High quality
the stress scenes drove both board CVs at matrix depth 63, used full panel
amount, maximum Clouds Mix and Decay, and altered X or tempo. Late-window
mean / p99 / maximum were 764 / 1347 / 3283 for HD, 754 / 1247 / 1383 for
Clouds and 636 / 1086 / 1135 for their combination, with zero misses.
These are elapsed post-release windows. Some voice controls may still be awake.

## Concurrent load and interpretation

With the qualification compiler busy, the corrected build missed four
of 20,827 periods in both wall and thread clocks. Clouds alone missed once
(6408 µs), the moving HD case once (5451 µs) and the sync case twice
(maximum 5457 µs). All 11 audio hashes matched across runs. This result
leaves real-time reliability under contention open.

Before the Clouds-only ownership correction, the same test had zero misses
with compilation paused and 19 wall misses under load including four in
dry High. Eight of the 19 also exceeded the budget on the thread clock.
The earlier quiet maximum was 4992 µs. The scenes do not exercise a live
Clouds switch and all output hashes were identical across both revisions.
Load differed. These figures do not demonstrate a speedup from the fix.

A separate frozen P01 capture measured 61,425 callbacks, with no wall misses.
Its settled Off mean / p95 / p99 / max were 1256 / 1507 / 1592 / 1861 µs.
The corrected processor matrix plus listening capture measured 105,300
callbacks alongside the build. Three missed the wall deadline, in Legacy
delay programs 6, 6 and 11. The earlier capture had four misses, retained
separately. These wall counts are independent of the two timing runs. Different concurrent loads, warmups and extra scenes prevent
using that difference as an estimate of DSP overhead. The two distributions
are retained in performance.tsv, callback.csv and the baseline directory.
Scene ordering and CPU frequency changes also make small changes between
individual timing rows unreliable as speedup estimates.

## Reproduction and limits

The release target SwaraXTDesktopFxCapture --timing writes timings.csv, two
float stress renders and stdout hashes in an empty working directory. Save
each run under review/bench with the loaded or serial prefix, save stdout
as the corresponding -hashes.csv and run timing.py from review. The TSVs
retain mean, median, p95, p99, max and all misses by phase for both clocks.
The loaded and serial output hash lists must agree. See plots/timing-*.png.

The new delay and tank lines use prepared capacity. Switching invalidates
history by age. Fine and Clouds process on the host clock while the native
voice may sleep. The original dormant branch is retained with new processing
off. A sleeping voice alone does not establish a silent tank. The current
tail declaration is deliberately conservative, reporting infinite for any
active Fine program or enabled Clouds and using the existing estimates
elsewhere. JUCE VST3 maps infinity to kInfiniteTail. This can prevent a host
from suspending even a short Fine program. Measure host-specific behavior
before release. The board and tank do not require full-memory clears in
processBlock. The DSP tests and pluginval allocation check supplement the
source audit. This is not a full instrumented RT-sanitizer run.

## Additional allocation and locking checks

The normal CTest runs left the optional heap counter unloaded. For a separate
Linux check, the existing Release objects were linked again with test-only
symbol wrappers. The wrappers count direct calls to the processor and track
the test thread within each call. They cover malloc, calloc, realloc, free,
the linked C++ new and delete variants, pthread_mutex_lock and
pthread_mutex_trylock. All three audited filter executables detected a deliberate
allocation before auditing their switching loops.

| Test executable | Observed processBlock calls | Allocations | Releases | Mutex lock or trylock |
|---|---:|---:|---:|---:|
| Desktop FX integration | 10,881 | 0 | 0 | 0 |
| Dual SVF GUI | 14,457 | 0 | 0 | 0 |
| Dual SVF Section 2 | 14,581 | 0 | 0 | 0 |
| Dual SVF headless | 13,981 | 0 | 0 | 0 |
| Full processor capture | 105,300 | 0 | 0 | 0 |
| Total | 159,200 | 0 | 0 | 0 |

The full capture covers both renderer families, all 16 programs,
Off, active sequencing, stereo tails and rapid parameter changes. All 49 raw
float files and the matrix, parameter, session and state records matched the
uninstrumented capture byte for byte. Timings from this additional run were excluded from the benchmark.

See audit/ in the evidence archive for probes and output. This covers direct
references in the linked objects. It cannot observe every internal call in
external shared libraries, every use of atomics or waits in a real host.
No instrumentation is linked into the preview or the timing runs.
