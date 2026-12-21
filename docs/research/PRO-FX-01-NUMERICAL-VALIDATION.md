# PRO-FX-01 · Numerical validation

MontroneDSP · SteamOS x86-64

## Method and evidence

The four standalone drivers under Tests/DesktopFx were compiled with Clang
20.1.8 using C++17, -O1, -g, -Wall, -Wextra, -Wpedantic, -Werror,
-fsanitize=address,undefined and -fno-sanitize-recover=all, including
BoardResources.cpp. They use the actual shipping kernel headers. Probes writes
little-endian float data, oracle.sh compiles the pinned upstream builds and
measure.py exports measurements.json and plots. The sanitizer claim is limited
to these drivers. The production plugin, full CTest build and callback runner
are separate optimized builds. The JUCE build has compiler warnings.

Test rates in kHz were 8, 22.05, 32, 44.1, 48, 88.2, 96, 176.4, 192 and
384. Processor comparisons cover 1, 16, 32, 64, 128, 256, 512, 1024, 2048,
47, 319 and 4097 frames against a prepared size of 128, with empty blocks
between calls to one instance only. A 2:1 change of master between simultaneous
instances produced less than 1e−6 absolute deviation from the expected ratio
through Fine distortion, HD plus Clouds, Clouds alone and Legacy Dub plus Clouds.
A second exercise at 48 kHz repeatedly enabled and bypassed Clouds with Off,
Legacy, Fine Legacy and HD, both oscillator modes and all six Classic/Dual
selections. L/R became identically mono after bypass. Panic cleared a live
post-release tail. Changing the prepared rate did not resurrect it.

## Reconstruction and precision

The independent magnitude reference evaluates the normalized Chebyshev
polynomial directly. The phase reference is the discrete Hilbert transform of
the mirrored log magnitude. This checks the minimum-phase digital fit, not a
claim that sampled analog phase above Nyquist is recoverable. Across 16,384-frame
impulses, the worst magnitude error was below 0.0131 dB through the lower of
16 kHz and 0.45 × Fs, and below 0.0245 dB through the lower of 19.1 kHz and
0.48 × Fs. Worst phase error in the latter band was 0.163 degrees or less.
All DC sums were within 1e−5 of unity.

A −60 dBFS 997 Hz sine compared with a 12-bit input grid yielded −78.00 dBFS
RMS error. Fine with zero distortion amounts reproduced the input exactly
before coloration. The −300 dB chart floor represents zero in that comparison.
This test isolates conversion error. It excludes the separate intentional
quantization of Crush and the transfer function of the selected response.

## Delay timing and aliasing

The 48 kHz tone probe uses 0.125 amplitude, X code 254, Y code 252 and no
feedback. It removes the dry sample before reconstruction and analyzes the last
second of three with a Hann window. At the /31 write clock of 1265.02 Hz the
dominant images match the folded frequency. The HD gate requires the largest
bin within two bins of the predicted fold to be below −120 dBFS.

| Input | Textured return peak | Textured folded level | HD peak | HD wanted | HD folded bin |
|---|---:|---:|---:|---:|---:|
| 997 Hz | 268 Hz | −35.94 dBFS | 997 Hz | −18.20 dBFS | −198.30 dBFS |
| 4000 Hz | 205 Hz | −46.32 dBFS | 4000 Hz | −18.20 dBFS | −261.02 dBFS |

The very low bin values are coherent FFT results at these frequencies. They
are not wideband noise-floor specifications. The textured comparator is Fine
with Legacy delay, not the original 8-bit board. Float storage alone leaves the
folding intact. The listening corpus also contains true Legacy board returns.

For all seven HD programs an independent four-node polynomial evaluated the
first return at three ROM indices or tempos per rate. Maximum sample error was
9.10e−8 or less. The independent moving-head test evaluated a continuous
two-tone recording with requests at the start, quarter and midpoint of a
handoff. Maximum error was 1.44e−7. A queued intermediate destination was
correctly superseded. Wrap, tempo changes every 37 frames, restart on dirty RAM
and silent replay after reset were checked. At 48 kHz, the sums of successive
echo windows reproduced 0, 85/256, 224/256 and 192/256 for the four sync cases
within 0.0001. See Discovery for the inherited ROM tempo errors.

A 32-second signed stress probe changed BPM every 53 frames and held +1 or −1
for the initial two seconds. The absolute peak reached 7.48538 before final
level and DC protection. At maximum 255/256 feedback, 40 BPM and 3/16, a
separate eight-minute impulse test fell from a peak of 0.826072 to 0.006123
over the last ten seconds. This loop was still sounding. Hot, sustained inputs
can exceed unity. Preserve monitoring headroom. There is no hidden limiter.
The board stress sweep also traversed all programs at all ten rates, alternating
polarity and changing controls, delay selection and panic. A dedicated loop
test checked record monitoring, replay, panic hold, CV rearm and ownership loss.

## Clouds reference

The upstream control is the original reverb header and FM1 host harness. A
second upstream build substitutes the existing FORMAT_32_BIT template and
matching backing element type. The DSP equations remain unchanged. The two
references separate storage truncation from topology. Tests use a 32 kHz
impulse, Damp 75, equal input channels and the raw stereo tank. Each analysis
uses 24 seconds of returned audio and reverse-integrated total L/R energy.
The table reports 3 × the interval from −5 to −25 dB, in seconds.

| Decay | Upstream packed | Upstream float | Desktop | Desktop L/R correlation |
|---|---:|---:|---:|---:|
| 0 | 1.270 | 1.815 | 1.815 | 0.22192 |
| 104 | 2.703 | 10.449 | 10.451 | 0.11234 |
| 127 | 3.745 | 55.223 | 55.231 | 0.05780 |

These are windowed T20 extrapolations. In particular 55 seconds exceeds the
analysis window and cannot be treated as a measured complete RT60. The float
reference and desktop agreed within 1% in extrapolation and energy and within
0.01 absolute correlation. Their first channel split was sample 1652.
Interpolating between modulation ticks and using desktop controls causes small
residual differences. The longer float tail is intentional.

A separate 48 kHz maximum-decay, Damp 0 impulse had not yet retired at the
initial six-minute checkpoint. Peak amplitude over seconds 350–360 was
1.32949e−10. Extending observation to eight minutes without changing DSP
measured the last nonzero frame at 375.972 seconds. The default decay also
retired within a one-minute 32 kHz test. The tests reject nonfinite results,
stale memory and a lost stereo field. Synthetic full-scale alternating input
can push the raw mixed output over unity. Listening adjudication remains open.

## Program identity and routing regression

The expanded Transitions test evaluates all 4,095 half-code fold/fuzz
interpolants against double-precision ROM coordinates. The native clock
probe checks signed crush and the dry and held samples of both raw delays
at the shortest and longest clock settings, through their second returns.
Across all ten rates, the first comb echo's time centroid and the signed
second echo matched the physical delay and feedback. The unity-ratio
pitch impulse appeared at half a window less one sample. The ring sweep
at X = 128 matched the direct phase calculation to within 6.04e−8 over
8,192 frames at each rate. These assertions run before the analog response.
Comb times shorter than one host frame at very low rates use a one-frame
minimum. A host cannot reproduce frequencies above its Nyquist limit.

The first integration preview reset Legacy board memory on a Clouds-only
switch. With a recorded loop in replay and reverb Mix at zero, the peak
dropped from 0.113459 to 6.81e−7 on enable and 4.25e−6 on disable.
The new guard preserves the native effect and DAC states across that master
placement change. Program and renderer changes retain their reset policy.
The processor regression records a fresh take for each direction and board
and requires substantial replay energy after the switch. The actual peaks
are retained in the final ownership log. A short routing fade still applies.
