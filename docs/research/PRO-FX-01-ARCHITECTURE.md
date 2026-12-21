# PRO-FX-01 · Signal path and ownership

MontroneDSP · Desktop engineering preview

Read [Discovery](PRO-FX-01-DISCOVERY.md) for the frozen reference and program table.
The three switches are independent. Synthesis HD still selects the oscillator renderer.
Fine selects a host-rate board. Delay HD affects only seven time-based programs inside Fine.
Clouds has its own enable and works downstream of any of these combinations.

## Routing at steady state

| Board | Clouds | Native, after filter and VCA | After the existing SRC |
|---|---|---|---|
| Off, either renderer | Off | Existing quality and master gain | Existing conditional protection and mono copy |
| Legacy effect | Off | Code conversion, original board, v03, master and program/quality gain | Existing DC recurrence and mono copy |
| Off or Legacy | On | Same board choice and quality/program gains, unity master | Clouds, final level, separate L/R high-pass states |
| Fine effect | Either | Floating-point voice and quality/program gains, unity master | Fine, one Fine response, optional Clouds, final level and protection |

No board response is applied at Off. A stereo block uses one mono stream up to
the tank. There is no second SRC, delay compensation, lookahead buffer, parallel
dry conversion or additional hardware block. The board contribution always
precedes the Clouds send. Neither delay feedback nor reverb feedback sees the
master control. Post-path master motion takes 4 ms at the prepared clock.
The native gain state still follows its control so switching back does not
resurrect an earlier level. A route change deliberately uses the existing
120-native-sample program fade on each side of the safe boundary. Fine also
ramps its buffered return. A topology handoff can interrupt an old program's
tail. Switching only Clouds on a Legacy board preserves the loop, feedback
line and DAC history during the master handoff. The handoff does not duplicate both boards to crossfade complete effect histories.

## Board

The native voice supplies modulated X/Y and rounded tempo on its 40-frame grid.
The Fine renderer consumes the latest control on the processing side of the
existing converter. Control boundaries can precede their associated audio by
the converter history. No extra block is queued. A voice can stop synthesizing
while host samples keep the wet branch running. Dormant control ticks still
advance modulation and board CV. Legacy terminal-bias retirement remains on the
native branch. With Legacy plus Clouds, a separate detector may observe the
constant source, while the audible DC pole is applied only once per output.

The program table, ROM and X/Y meaning remain those in the discovery document.
The Fine Legacy delay deliberately retains the slow data clock and held return.
Crush applies its signed mask explicitly. Crush Delay retains raw clock images
with floating-point storage. A comb uses a convex read and a signed gain up to
255/256. Pitch reads two windows a half-period apart. Loop record owns the
rolling input below Y code 128. Replay uses recorded pitch and period. Panic
holds a valid take until a replay control change. Selecting another algorithm
invalidates its contents.

The analog target is the DC-normalized, fourth-order, 3 dB Chebyshev response at
19 kHz. During prepare, matched conjugate poles provide stability and a 32-tap
minimum-phase factor corrects the residual log-magnitude error over 512 bins.
Both section states and the short correction use double precision. No fixed
44.1 kHz coefficient set is reused. A float delay line and a float audio path
avoid introducing another board-wide quantizer.

## HD delay

For duration N and decimation M from the ROM, the fractional distance is
N × M × 510 × host rate / 20,000,000. The legacy tempo mapping, including its
integer rounding, survives. Each head holds a four-point Lagrange return and
a separate two-point convex feedback read. Only the latter recirculates. A
transition lasts round(512 × host rate / 44,100) samples. Requests during it
replace the waiting destination. Wet level and feedback each slew at most
44,100 / (256 × host rate) per sample. The loop retains poles 0.125 or 0.625
at 44.1 kHz, raised to 44,100 / host rate. Dub also filters the audible return.
The ordinary first echo has no Dub pole. The fixed feedback values are 0,
85/256 and 224/256. Sync uses X/256. There is no automatic attenuation or clipper.

## Stereo tank

The original 32 kHz tap offsets are 112, 161, 240, 398, 1652, 2037, 3410,
1912, 1662 and 4781 frames. Delay endpoints and the additional write at 100
scale to the nearest host frame. The fractional 10 + 60 × LFO and 4680 + 100 ×
LFO reads scale continuously. The original approximate stmlib recurrences use
rounded coefficients 2 − 67/8388608 and 2 − 25/8388608 at 1 kHz. The host
interpolates successive positions, which differs slightly from the original
stepped modulation. The four input allpasses use 0.7 with summed mono drive
0.4. The stereo branches maintain their opposing allpass signs, cross-feed,
damping states and doubled returns. The mix is linear with wet fraction
0.54 × Mix/127. Feedback is 0.35 + 0.63 × Decay/127. The damping update gain is
1 − (0.03 + 0.37 × Damp/127)^(32,000 / host rate). All 128 settings are
precomputed. Slews track the FM1 control speeds in seconds.

Tank and delay vectors resize only during prepare. Ring age masks unwritten
locations after reset, including adjacent interpolator samples. The first
diffuser also accounts for the displaced write. Quiet retirement requires
half a second without a tank write over 1e−10. Explicit bypass retires wet
state. Panic discards the wet network and declicks over 1 ms. The two DC
histories collapse to one mono result with Clouds off. No firmware worker,
interrupt, watchdog or fixed-point packing is used.

| Host rate | General line floats | HD floats | Tank floats | Total sample storage in bytes |
|---|---:|---:|---:|---:|
| 8 kHz | 1280 | 9008 | 4112 | 57600 |
| 44.1 kHz | 1280 | 49637 | 22572 | 293956 |
| 48 kHz | 1280 | 54026 | 24569 | 319500 |
| 96 kHz | 2510 | 108047 | 49115 | 638688 |
| 192 kHz | 5018 | 216089 | 98210 | 1277268 |
| 384 kHz | 10032 | 432174 | 196400 | 2554424 |

These are vector payloads per prepared instance, excluding fixed state, allocator
overhead and the unchanged instrument. Capacity is reserved even in compatibility
mode to allow sample-stream automation. No flash, UI or file operations run in
the kernels. Rate reduction in the intentional character programs is bounded to
five ticks per frame at the lowest supported rate. No new locks are used.
