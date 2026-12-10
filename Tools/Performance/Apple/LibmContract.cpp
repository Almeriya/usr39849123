// SPDX-FileCopyrightText: 2026 MontroneDSP
// SPDX-License-Identifier: GPL-3.0-or-later
#include <array>
#include <cerrno>
#include <cfenv>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#if defined(__x86_64__)
#include <xmmintrin.h>
#endif

#pragma STDC FENV_ACCESS ON

namespace
{
std::uint64_t bits(double value)
{
    std::uint64_t result;
    std::memcpy(&result, &value, sizeof result);
    return result;
}

std::uint64_t runtimeStatus()
{
#if defined(__x86_64__)
    return _mm_getcsr();
#elif defined(__arm64__)
    std::uint64_t value;
    asm volatile("mrs %0, FPSR" : "=r"(value));
    return value;
#endif
}
}

int main()
{
    const double least = std::numeric_limits<double>::denorm_min();
    const double normal = std::numeric_limits<double>::min();
    const double inf = std::numeric_limits<double>::infinity();
    const double nan = std::numeric_limits<double>::quiet_NaN();
    double (*volatile tanhRuntime)(double) = std::tanh;
    double (*volatile tanRuntime)(double) = std::tan;
    double (*volatile exp2Runtime)(double) = std::exp2;
    const std::array<double, 22> inputs {0., -0., least, -least, normal, -normal, 1.e-20, -1.e-20,
        .001, -.001, .125, -.125, .5, -.5, 1., -1., 19., -19., inf, -inf, nan, -nan};
    std::fenv_t saved;
    std::fegetenv(&saved);
    std::puts("function,rounding,preset_flags,argument_bits,bias_bits,result_bits,flags,hardware,errno");
    for (const int rounding : {FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO}) {
        std::fesetround(rounding);
        for (const int preset : {0, FE_INEXACT}) {
            for (const auto argument : inputs) {
                for (const auto bias : {0., -0.}) {
                    std::feclearexcept(FE_ALL_EXCEPT);
                    if (preset) std::feraiseexcept(preset);
                    errno = 0;
                    volatile double gain = 68000. * bias;
                    volatile double result = gain * tanhRuntime(argument);
                    const auto flags = std::fetestexcept(FE_ALL_EXCEPT);
                    const auto hardware = runtimeStatus();
                    const auto error = errno;
                    std::printf("zero-times-tanh,%d,%d,%016llx,%016llx,%016llx,%d,%llx,%d\n", rounding, preset,
                        (unsigned long long)bits(argument), (unsigned long long)bits(bias),
                        (unsigned long long)bits(result), flags, (unsigned long long)hardware, error);
                }
                for (const bool exponential : {false, true}) {
                    std::feclearexcept(FE_ALL_EXCEPT);
                    if (preset) std::feraiseexcept(preset);
                    errno = 0;
                    volatile double result = exponential ? exp2Runtime(argument) : tanRuntime(argument);
                    const auto flags = std::fetestexcept(FE_ALL_EXCEPT);
                    const auto hardware = runtimeStatus();
                    const auto error = errno;
                    std::printf("%s,%d,%d,%016llx,,%016llx,%d,%llx,%d\n", exponential ? "exp2" : "tan", rounding, preset,
                        (unsigned long long)bits(argument), (unsigned long long)bits(result),
                        flags, (unsigned long long)hardware, error);
                }
            }
        }
    }
    std::fesetenv(&saved);
}
