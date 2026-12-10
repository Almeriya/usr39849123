// SPDX-FileCopyrightText: 2026 MontroneDSP
// SPDX-License-Identifier: GPL-3.0-or-later
#include "Ir3109SolverReference.h"
#include <array>
#include <cfenv>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <type_traits>

namespace
{
template <class Value>
void record(Value value)
{
    static_assert(std::is_arithmetic_v<Value>);
    if (std::fwrite(&value, sizeof(value), 1, stdout) != 1)
        std::exit(2);
}
}

int main(int argc, char** argv)
{
    if (argc > 2) return 2;
    if (argc == 2 && ((argv[1][0] != '1' && argv[1][0] != '2') || argv[1][1] != '\0')) return 2;
    const int training = argc == 2 ? argv[1][0] - '0' : 0;
    using swaraxt::Ir3109BoardCore;
    using swaraxt::Ir3109SolverAccess;
    constexpr double nativeRate = 20000000.0 / 510.0;
    const float least = std::numeric_limits<float>::denorm_min();
    const float inf = std::numeric_limits<float>::infinity();
    const std::array<float, 8> special {0.0f, -0.0f, least, -least, inf, -inf,
                                      std::numeric_limits<float>::quiet_NaN(), 0.125f};
    for (const int rounding : {FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO}) {
        if (training != 0 && rounding != FE_TONEAREST) continue;
        if (std::fesetround(rounding) != 0) return 2;
        for (const auto rate : {2.0 * nativeRate, 4.0 * nativeRate, 192000.0}) {
            for (const double resonance : {0.0, 0.45, 0.96, 1.0}) {
                Ir3109BoardCore board;
                board.prepare(rate);
                for (int step = 0; step < (training != 0 ? 8192 : 4096); ++step) {
                    const double cv = training != 0 ? 1.0 + ((step + training * 151) % 941) / 256.0
                                                       : 1.5 + (step % 541) / 192.0;
                    const int budget = std::array<int, 3> {2, 4, 8}[static_cast<size_t>(step / 317) % 3];
                    const float input = training != 0 ? static_cast<float>((step * (31 + training * 17)) % 175 - 87) / 192.0f
                        : step < 8 ? special[static_cast<size_t>(step)]
                        : step < 2048 || step >= 3584 ? static_cast<float>((step * 593) % 311 - 155) / 128.0f : 0.0f;
                    std::feclearexcept(FE_ALL_EXCEPT);
                    board.setTargets(900, resonance, step < 2048 || step >= 3584 ? .8 : 0., cv);
                    const float output = board.process(input, budget);
                    const int flags = std::fetestexcept(FE_ALL_EXCEPT);
                    const auto& solver = board.solverTraceForTests();
                    record(output);
                    for (auto coefficient : Ir3109SolverAccess::cutoffCoefficients(board)) record(coefficient);
                    for (auto state : Ir3109SolverAccess::state(board)) record(state);
                    for (auto value : {solver.mixer, solver.compensation, solver.bias, solver.initial, solver.estimate,
                                       solver.lastResidual, solver.filtered, solver.rawOutput}) record(value);
                    record(solver.used);
                    record(static_cast<unsigned char>(solver.stopped));
                    record(flags);
                }
            }
        }
    }
    std::fesetround(FE_TONEAREST);
    return std::fflush(stdout) != 0;
}
