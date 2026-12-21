// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>

#include "Plugin/OriginalFactoryPresetData.h"
#include "Plugin/PluginProcessor.h"
using namespace swaraxt;
using Processor = SwaraXtAudioProcessor;
static void set(Processor& p, const char* id, float v) {
    auto* a = p.getApvts().getParameter(id);
    if (!a)
        throw std::runtime_error(id);
    a->setValueNotifyingHost(a->convertTo0to1(v));
}
struct Hash {
    uint64_t value = 14695981039346656037ull;
    void add(const void* ptr, size_t n) {
        auto* data = static_cast<const unsigned char*>(ptr);
        for (size_t i = 0; i < n; ++i)
            value = (value ^ data[i]) * 1099511628211ull;
    }
};
static void run(const std::string& tag, int program, int fx, int hd, int filter, bool fine,
                bool clouds, bool delayHD, int blocks, bool save, bool rapid = false,
                bool idle = false) {
    Processor p;
    juce::String error;
    if (!p.loadPresetEntry({{}, {}, program, true}, error))
        throw std::runtime_error(error.toStdString());
    set(p, IDs::synthesisHd, float(hd));
    p.setFilterQuality(static_cast<FilterQuality>(filter % 3));
    p.setExperimentalSvfEnabled(filter >= 3);
    if (filter >= 3)
        p.setExperimentalSvfRouting(static_cast<ShruthiSvfDualRouting>(filter - 3));
    set(p, IDs::dspFxProgram, float(fx));
    set(p, IDs::dspFxParam1, fx == 15 ? 54.f : 110.f);
    set(p, IDs::dspFxParam2, fx == 15 ? 0.f : 42.f);
    set(p, IDs::seqMidiOut, 1);
    set(p, IDs::master, .48f);
    if (fine)
        set(p, "fx.renderer", 1);
    if (fine && !delayHD)
        set(p, "fx.delayMode", 0);
    if (clouds)
        set(p, "clouds.on", 1);
    if (rapid) {
        set(p, "clouds.decay", 127);
        set(p, IDs::dspFxParam2, 63);
    }
    if (tag.find("sequence-") == 0) {
        set(p, IDs::seqMode, shruthi::SEQUENCER_MODE_SEQ);
        set(p, IDs::seqClockMode, 0);
        set(p, IDs::seqTempo, 160);
        p.sequenceState().setPitchMode(0);
    }
    p.prepareToPlay(48000, 256);
    juce::AudioBuffer<float> audio(2, 256);
    juce::MidiBuffer midi;
    midi.ensureSize(4096);
    Hash pcm, events;
    double sum = 0, energy = 0, peak = 0;
    int eventCount = 0;
    std::ofstream raw;
    if (save)
        raw.open(tag + ".f32", std::ios::binary);
    std::ofstream trace("callback.csv", std::ios::app);
    for (int b = 0; b < blocks; ++b) {
        midi.clear();
        if (!idle && b < 375) {
            constexpr int notes[] = {36, 43, 48, 39, 55, 43, 53, 38};
            int note = notes[(b / 47) % 8];
            if (b % 47 == 0)
                midi.addEvent(juce::MidiMessage::noteOn(1, note, juce::uint8(103)), 17);
            if (b % 47 == 31)
                midi.addEvent(juce::MidiMessage::noteOff(1, note), 41);
        }
        if (fx == 15 && b == 160)
            set(p, IDs::dspFxParam2, 63);
        if (rapid && b % 3 == 0)
            set(p, IDs::dspFxParam1, float((b * 37) % 128));
        auto t = std::chrono::steady_clock::now();
        p.processBlock(audio, midi);
        auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                      std::chrono::steady_clock::now() - t)
                      .count();
        trace << tag << ',' << b << ',' << ns << '\n';
        for (const auto meta : midi) {
            events.add(meta.data, size_t(meta.numBytes));
            events.add(&meta.samplePosition, sizeof(int));
            ++eventCount;
        }
        for (int i = 0; i < 256; ++i)
            for (int ch = 0; ch < 2; ++ch) {
                float v = audio.getSample(ch, i);
                if (!std::isfinite(v))
                    throw std::runtime_error("nonfinite");
                pcm.add(&v, 4);
                sum += v;
                energy += double(v) * v;
                peak = std::max(peak, std::abs(double(v)));
                if (save)
                    raw.write(reinterpret_cast<char*>(&v), 4);
            }
    }
    std::cout << tag << ',' << pcm.value << ',' << events.value << ',' << eventCount << ',' << peak
              << ',' << sum / (blocks * 512) << ',' << std::sqrt(energy / (blocks * 512))
              << std::endl;
}
#if JUCE_LINUX
#include "CallbackTiming.h"
#endif
int main(int argc, char** argv) {
    juce::ScopedJuceInitialiser_GUI gui;
#if JUCE_LINUX
    if (argc == 2 && std::string(argv[1]) == "--timing")
        return benchmark();
#else
    juce::ignoreUnused(argv);
#endif
    std::ofstream("callback.csv", std::ios::trunc).close();
    std::cout << std::setprecision(12);
    std::ofstream catalog("parameters.tsv"), states("states.tsv");
    Processor p;
    for (int program = 0; program < p.getNumPrograms(); ++program) {
        juce::String error;
        if (!p.loadPresetEntry({{}, {}, program, true}, error))
            return 2;
        juce::MemoryBlock state;
        p.getStateInformation(state);
        Hash h;
        h.add(state.getData(), state.getSize());
        auto seq = p.sequenceState().toValueTree().toXmlString();
        Hash music;
        music.add(seq.toRawUTF8(), seq.getNumBytesAsUTF8());
        for (auto* param : p.getParameters()) {
            if (param->getParameterIndex() >= 96)
                break;
            float v = param->getValue();
            music.add(&v, 4);
        }
        auto id = program >= 57 ? kOriginalPresets[program - 57].id : "legacy";
        catalog << program << '\t' << id << '\t' << p.getProgramName(program) << '\t' << music.value
                << '\n';
        states << program << '\t' << h.value << '\n';
        if (program == 57) {
            std::ofstream file("session.bin", std::ios::binary);
            file.write((const char*)state.getData(), std::streamsize(state.getSize()));
        }
    }
    for (int hd = 0; hd < 2; ++hd)
        for (int filter = 0; filter < 6; ++filter)
            for (int fx = 0; fx <= 16; ++fx)
                run("matrix-" + std::to_string(hd) + "-" + std::to_string(filter) + "-" +
                        std::to_string(fx),
                    57, fx, hd, filter, false, false, false, 200, false);
    run("idle", 57, 0, 1, 1, false, false, false, 1500, false, false, true);
    for (int fx = 0; fx <= 16; ++fx)
        run("legacy-" + std::to_string(fx), 57, fx, 1, 1, false, false, false, 1125, true);
    if (argc > 1) {
        for (int fx = 0; fx <= 16; ++fx)
            run("fine-" + std::to_string(fx), 57, fx, 1, 1, true, false, true, 1125, true);
        run("fine-legacy", 57, 7, 1, 1, true, false, false, 1125, true);
        run("sequence-dry", 57, 0, 1, 1, false, false, false, 1500, true);
        run("sequence-space", 57, 7, 1, 1, true, true, true, 1500, true);
        run("dry-long", 57, 0, 1, 1, false, false, false, 2250, true);
        run("clouds", 57, 0, 1, 1, false, true, false, 2250, true);
        run("combined", 57, 8, 1, 1, true, true, true, 2250, true);
        run("rapid", 57, 11, 1, 0, true, true, true, 1875, true, true);
        for (int program : {129, 181, 237, 301}) {
            run("dry-" + std::to_string(program), program, 0, 1, 1, false, false, false, 1500,
                true);
            run("space-" + std::to_string(program), program, 7, 1, 1, true, true, true, 1500, true);
        }
    }
}
