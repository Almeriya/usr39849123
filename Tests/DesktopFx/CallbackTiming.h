// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
// Linux adaptation of the Apple CallbackBench timing windows. Release processor,
// no host wrapper. Never include in the plugin or a real-time callback.
#pragma once
#include <ctime>

namespace {
int64_t cpuTime() {
    timespec t{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t))
        throw std::runtime_error("thread clock unavailable");
    return static_cast<int64_t>(t.tv_sec) * 1000000000 + t.tv_nsec;
}
void timing(const std::string& tag, int program, bool fine, bool clouds, bool high = false) {
    constexpr int frames = 256, rate = 48000, warm = (rate / 3 + frames - 1) / frames;
    constexpr int active = 1024, drain = 375, late = 512;
    const bool idle = tag == "idle";
    const bool stress = tag == "ceiling" || tag == "motion";
    Processor p;
    juce::String error;
    if (!p.loadPresetEntry({{}, {}, 57, true}, error))
        throw std::runtime_error(error.toStdString());
    p.setFilterQuality(high ? FilterQuality::high : FilterQuality::normal);
    set(p, IDs::synthesisHd, 1);
    set(p, IDs::master, .48f);
    set(p, IDs::dspFxProgram, static_cast<float>(program));
    set(p, IDs::dspFxParam1, stress ? 127.f : 110.f);
    set(p, IDs::dspFxParam2, stress ? 63.f : 42.f);
    set(p, IDs::fxRenderer, fine ? 1.f : 0.f);
    set(p, IDs::delayMode, tag == "textured" ? 0.f : 1.f);
    set(p, IDs::cloudsOn, clouds ? 1.f : 0.f);
    if (stress) {
        set(p, IDs::cloudsDecay, 127);
        set(p, IDs::cloudsMix, 127);
        set(p, "mod.row1.source", shruthi::MOD_SRC_LFO_1);
        set(p, "mod.row1.destination", shruthi::MOD_DST_CV_1);
        set(p, "mod.row1.amount", 63);
        set(p, "mod.row2.source", shruthi::MOD_SRC_LFO_2);
        set(p, "mod.row2.destination", shruthi::MOD_DST_CV_2);
        set(p, "mod.row2.amount", 63);
    }
    p.prepareToPlay(rate, frames);
    juce::AudioBuffer<float> audio(2, frames);
    juce::MidiBuffer midi;
    midi.ensureSize(4096);
    struct Time {
        int64_t wall, cpu;
    };
    const int count = idle ? active : active + drain + late;
    std::vector<Time> times(static_cast<size_t>(count + warm));
    std::vector<float> output(times.size() * frames * 2);
    using Clock = std::chrono::steady_clock;
    for (int b = -warm; b < count; ++b) {
        midi.clear();
        if (!idle) {
            if (b == -warm)
                midi.addEvent(juce::MidiMessage::noteOn(1, 39, juce::uint8(103)), 0);
            if (b == 0)
                midi.addEvent(juce::MidiMessage::noteOff(1, 39), 0);
            if (b >= 0 && b < active) {
                const int note = 36 + (b / 64) % 12;
                if (b % 64 == 0)
                    midi.addEvent(juce::MidiMessage::noteOn(1, note, juce::uint8(103)), 17);
                if (b % 64 == 55)
                    midi.addEvent(juce::MidiMessage::noteOff(1, note), 41);
                if (tag == "motion" && b % 3 == 0)
                    set(p, IDs::dspFxParam1, static_cast<float>((b * 37) % 128));
                if (tag == "ceiling" && b % 11 == 0)
                    set(p, IDs::seqTempo, static_cast<float>(40 + (b * 53) % 201));
            }
        }
        const auto start = Clock::now();
        const auto t = cpuTime();
        p.processBlock(audio, midi);
        const auto cpu = cpuTime() - t;
        const auto wall =
            std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
        const auto index = static_cast<size_t>(b + warm);
        times[index] = {wall, cpu};
        for (int n = 0; n < frames; ++n)
            for (int ch = 0; ch < 2; ++ch) {
                const auto x = audio.getSample(ch, n);
                if (!std::isfinite(x) || (idle && x != 0))
                    throw std::runtime_error("nonfinite callback or fresh idle leak");
                output[(index * frames + static_cast<size_t>(n)) * 2 + static_cast<size_t>(ch)] = x;
            }
    }
    std::ofstream trace("timings.csv", std::ios::app);
    for (int b = -warm; b < count; ++b) {
        const auto& t = times[static_cast<size_t>(b + warm)];
        trace << tag << ',' << b << ','
              << (b < 0                ? "warm"
                  : b < active         ? "main"
                  : b < active + drain ? "release"
                                       : "late")
              << ',' << t.wall << ',' << t.cpu << '\n';
    }
    if (stress)
        std::ofstream(tag + ".f32", std::ios::binary)
            .write(reinterpret_cast<const char*>(output.data()),
                   static_cast<std::streamsize>(output.size() * sizeof(float)));
    Hash digest;
    digest.add(output.data(), output.size() * sizeof(float));
    std::cout << tag << ',' << digest.value << std::endl;
}
int benchmark() {
    std::ofstream("timings.csv", std::ios::trunc).close();
    timing("idle", 0, false, false);
    timing("dry", 0, false, false);
    timing("legacy", 7, false, false);
    timing("fine", 1, true, false);
    timing("textured", 7, true, false);
    timing("hd", 7, true, false);
    timing("clouds", 0, false, true);
    timing("combined", 8, true, true);
    timing("highDry", 0, false, false, true);
    timing("motion", 7, true, true, true);
    timing("ceiling", 14, true, true, true);
    return 0;
}
} // namespace
