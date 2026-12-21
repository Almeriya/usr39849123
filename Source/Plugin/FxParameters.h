// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Plugin/SwaraXtParameterLayout.h"
#include <array>

namespace swaraxt {
inline constexpr std::array<const char*, 9> fxParameterIds {
    IDs::dspFxProgram, IDs::dspFxParam1, IDs::dspFxParam2, IDs::fxRenderer, IDs::delayMode,
    IDs::cloudsOn, IDs::cloudsMix, IDs::cloudsDecay, IDs::cloudsDamp
};
inline bool isFxParameter(juce::StringRef id) noexcept
{
    for (const auto* candidate : fxParameterIds)
        if (id == juce::StringRef(candidate)) return true;
    return false;
}
}
