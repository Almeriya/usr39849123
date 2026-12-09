// SPDX-FileCopyrightText: 2026 MontroneDSP
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

namespace swaraxt::r02 {
enum class Point : uint32_t {
    firmware = 1, nativeInput, nativeOutput, hostSrc, hostDc,
    control, exp2, tan, oversample, boardInput, feedbackArgument, feedbackTanh,
    solverInput, solverUpdate, traversalInput, otaTanh, otaEvaluation, otaPreview,
    otaCommit, couplingLow, couplingState, vcaTanh, boardOutput, allpass
};

inline std::FILE* stages = nullptr;
inline std::FILE* operations = nullptr;
inline uint32_t nativeSample = 0;
inline bool good = true;
inline constexpr uint32_t operationLimit = 1024;

inline bool start(const char* prefix)
{
    const std::string base(prefix);
    stages = std::fopen((base + ".stages.le").c_str(), "wb");
    operations = std::fopen((base + ".ops.le").c_str(), "wb");
    nativeSample = 0;
    good = stages != nullptr && operations != nullptr;
    return good;
}

inline bool finish()
{
    if (stages != nullptr)
        good = (std::fclose(stages) == 0) && good;
    if (operations != nullptr)
        good = (std::fclose(operations) == 0) && good;
    stages = operations = nullptr;
    return good;
}

inline void nextNative() noexcept
{
    if (stages != nullptr)
        ++nativeSample;
}

inline uint64_t bits(double value) noexcept
{
    uint64_t out;
    std::memcpy(&out, &value, sizeof(out));
    return out;
}

inline uint64_t bits(float value) noexcept
{
    uint32_t out;
    std::memcpy(&out, &value, sizeof(out));
    return out;
}

inline uint64_t bits(int value) noexcept { return static_cast<uint32_t>(value); }

template<typename... T>
void write(Point point, T... values) noexcept
{
    const auto id = static_cast<uint32_t>(point);
    auto* stream = id <= static_cast<uint32_t>(Point::hostDc) ? stages : operations;
    if (stream == nullptr || (stream == operations && nativeSample > operationLimit))
        return;
    const std::array<uint32_t, 3> header {id, nativeSample, sizeof...(T)};
    const std::array<uint64_t, sizeof...(T)> payload {bits(values)...};
    good = (std::fwrite(header.data(), sizeof(header[0]), header.size(), stream) == header.size()
        && std::fwrite(payload.data(), sizeof(payload[0]), payload.size(), stream) == payload.size()) && good;
}
} // namespace swaraxt::r02
