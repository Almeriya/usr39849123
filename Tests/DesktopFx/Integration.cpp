// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#include <iostream>
#include <stdexcept>

#include "Plugin/FxParameters.h"
#include "Plugin/PluginProcessor.h"

namespace {
using namespace swaraxt;
using P = SwaraXtAudioProcessor;
using Values = std::array<int, 9>;
constexpr Values patch{8, 99, 53, 1, 1, 1, 77, 115, 31};
constexpr Values alternate{3, 101, 17, 0, 1, 0, 13, 45, 122};
void require(bool ok, const char* why) {
    if (!ok)
        throw std::runtime_error(why);
}
void set(P& p, const char* id, float value) {
    auto* a = p.getApvts().getParameter(id);
    require(a != nullptr, "parameter exists");
    a->setValueNotifyingHost(a->convertTo0to1(value));
}
void write(P& p, const Values& v) {
    for (size_t i = 0; i < v.size(); ++i)
        set(p, fxParameterIds[i], static_cast<float>(v[i]));
}
Values read(P& p) {
    Values v{};
    for (size_t i = 0; i < v.size(); ++i)
        v[i] = getParameterInt(p.getApvts(), fxParameterIds[i]);
    return v;
}
void restore(P& p, const juce::MemoryBlock& bytes) {
    p.setStateInformation(bytes.getData(), static_cast<int>(bytes.getSize()));
}
void states() {
    P p;
    juce::String e;
    juce::TemporaryFile fixture(".swaraxtpreset");
    auto file = fixture.getFile();
    auto name = file.getFileNameWithoutExtension();
    p.setUserPresetDirectoryForTests(file.getParentDirectory());
    p.setFxLocked(true);
    write(p, patch);
    set(p, "mod.row1.amount", 22);
    require(p.saveUserPreset(name, true, e), "save with lock");
    juce::MemoryBlock session;
    p.getStateInformation(session);
    write(p, alternate);
    set(p, "mod.row1.amount", 0);
    require(p.loadPresetEntry({name, file, -1, false}, e) && read(p) == alternate &&
                getParameterInt(p.getApvts(), "mod.row1.amount") == 22,
            "locked sound and incoming matrix");
    p.setFxLocked(false);
    p.setSequenceLocked(true);
    require(p.loadPresetEntry({name, file, -1, false}, e) && read(p) == patch && p.sequenceLocked(),
            "unlocked sound and protected sequence");
    write(p, alternate);
    require(p.saveUserPreset(name, true, e), "overwrite");
    auto xml = juce::AudioProcessor::getXmlFromBinary(session.getData(),
                                                      static_cast<int>(session.getSize()));
    auto tree = juce::ValueTree::fromXml(*xml);
    auto previousDelaySelection = tree.createCopy();
    previousDelaySelection.getChildWithProperty("id", IDs::delayMode).setProperty("value", 0, nullptr);
    juce::MemoryBlock bytes;
    juce::AudioProcessor::copyXmlToBinary(*previousDelaySelection.createXml(), bytes);
    restore(p, bytes);
    require(p.fxLocked() && !p.sequenceLocked() && read(p) == patch,
            "project restores both locks and canonicalizes the retired delay selection");
    for (int i = 0; i < p.getNumPrograms(); ++i)
        require(p.loadPresetEntry({{}, {}, i, true}, e) && read(p) == patch, "locked factory");
    p.setFxLocked(false);
    require(p.loadPresetEntry({name, file, -1, false}, e) && read(p) == alternate,
            "overwrite persists");
    for (const char* corrupt : {"nan", "-1", "12.5", "128", "1e", ""}) {
        auto invalid = tree.createCopy();
        invalid.getChildWithProperty("id", IDs::cloudsMix).setProperty("value", corrupt, nullptr);
        juce::AudioProcessor::copyXmlToBinary(*invalid.createXml(), bytes);
        restore(p, bytes);
        require(p.lastRestoreResult() == P::RestoreResult::invalid && read(p) == alternate,
                "atomic rejection");
    }
    auto duplicate = tree.createCopy();
    duplicate.addChild(duplicate.getChildWithProperty("id", IDs::fxRenderer).createCopy(), -1,
                       nullptr);
    juce::AudioProcessor::copyXmlToBinary(*duplicate.createXml(), bytes);
    restore(p, bytes);
    require(p.lastRestoreResult() == P::RestoreResult::invalid && read(p) == alternate,
            "duplicate rejection");
    tree.removeProperty("fxLocked", nullptr);
    for (size_t i = 3; i < 9; ++i)
        tree.removeChild(tree.getChildWithProperty("id", fxParameterIds[i]), nullptr);
    juce::AudioProcessor::copyXmlToBinary(*tree.createXml(), bytes);
    write(p, patch);
    p.setFxLocked(true);
    restore(p, bytes);
    require(!p.fxLocked() && read(p) == Values{8, 99, 53, 0, 1, 0, 54, 104, 75},
            "old session defaults");
    require(file.replaceWithData(bytes.getData(), bytes.getSize()),
            "write historical sound fixture");
    write(p, patch);
    require(p.loadPresetEntry({name, file, -1, false}, e) &&
                read(p) == Values{8, 99, 53, 0, 1, 0, 54, 104, 75},
            "old sound defaults");
    for (int i = 0; i < p.getNumPrograms(); ++i) {
        write(p, patch);
        require(p.loadPresetEntry({{}, {}, i, true}, e), "factory recall");
        auto v = read(p);
        require(v[3] == 0 && v[4] == 1 && v[5] == 0 && v[6] == 54 && v[7] == 104 && v[8] == 75,
                "factory isolation");
    }
    auto old = juce::SystemStats::getEnvironmentVariable("SWARA_FX_OLD_SESSION", {});
    if (old.isNotEmpty()) {
        juce::MemoryBlock original;
        require(juce::File(old).loadFileAsData(original), "load frozen state");
        write(p, patch);
        restore(p, original);
        require(p.getCurrentProgram() == 57 && read(p) == Values{0, 47, 14, 0, 1, 0, 54, 104, 75},
                "pinned P01 project");
    }
}
void prepare(P& p, double rate, int program, float volume, bool fine, bool clouds) {
    set(p, IDs::master, volume);
    set(p, IDs::dspFxProgram, static_cast<float>(program));
    set(p, IDs::fxRenderer, fine ? 1.f : 0.f);
    set(p, IDs::cloudsOn, clouds ? 1.f : 0.f);
    set(p, IDs::dspFxParam1, 87);
    set(p, IDs::dspFxParam2, 57);
    p.prepareToPlay(rate, 128);
}
void compare(double rate, int program, bool fine, bool clouds) {
    P a, b;
    prepare(a, rate, program, .5f, fine, clouds);
    prepare(b, rate, program, .25f, fine, clouds);
    bool stereo = false;
    float peak = 0, error = 0;
    for (int repeat = 0; repeat < 3; ++repeat)
        for (int n : {1, 16, 32, 64, 128, 256, 512, 1024, 2048, 47, 319, 4097}) {
            juce::AudioBuffer<float> x(2, n), y(2, n);
            juce::MidiBuffer ma, mb;
            if (!repeat && n == 1)
                ma.addEvent(juce::MidiMessage::noteOn(1, 48, juce::uint8(99)), 0);
            mb = ma;
            juce::AudioBuffer<float> empty(2, 0);
            juce::MidiBuffer silence;
            a.processBlock(empty, silence);
            a.processBlock(x, ma);
            b.processBlock(y, mb);
            for (int i = 0; i < n; ++i) {
                stereo |= std::abs(x.getSample(0, i) - x.getSample(1, i)) > 1.e-7f;
                for (int c = 0; c < 2; ++c) {
                    auto v = x.getSample(c, i), w = y.getSample(c, i);
                    require(std::isfinite(v) && std::isfinite(w), "finite stereo samples");
                    peak = std::max(peak, std::abs(v));
                    error = std::max(error, std::abs(v - 2 * w));
                }
            }
        }
    require(peak > 1.e-6f && error < 1.e-6f, "master scaling, two instances and empty blocks");
    require(stereo == clouds, "stereo topology");
}
void routeMasterOwnership() {
    for (double rate : {32000., 48000., 192000.}) {
        for (bool initiallyOn : {false, true}) {
            P full, half;
            set(full, IDs::cloudsMix, 0);
            set(half, IDs::cloudsMix, 0);
            prepare(full, rate, 0, .5f, false, initiallyOn);
            prepare(half, rate, 0, .25f, false, initiallyOn);
            float peak = 0.f, error = 0.f;
            bool clouds = initiallyOn;
            for (int block = 0; block < 192; ++block) {
                if (block >= 32 && block % 16 == 0) {
                    clouds = !clouds;
                    set(full, IDs::cloudsOn, clouds ? 1.f : 0.f);
                    set(half, IDs::cloudsOn, clouds ? 1.f : 0.f);
                }
                constexpr std::array<int, 7> sizes{47, 1, 128, 19, 256, 511, 64};
                const int frames = sizes[static_cast<size_t>(block) % sizes.size()];
                juce::AudioBuffer<float> a(2, frames), b(2, frames);
                juce::MidiBuffer ma, mb;
                if (block == 0) {
                    ma.addEvent(juce::MidiMessage::noteOn(1, 48, juce::uint8(99)), 0);
                    mb = ma;
                }
                full.processBlock(a, ma);
                half.processBlock(b, mb);
                for (int channel = 0; channel < 2; ++channel) {
                    for (int i = 0; i < frames; ++i) {
                        const float x = a.getSample(channel, i);
                        const float y = b.getSample(channel, i);
                        require(std::isfinite(x) && std::isfinite(y), "finite switching samples");
                        peak = std::max(peak, std::abs(x));
                        error = std::max(error, std::abs(x - 2.f * y));
                    }
                }
            }
            std::cout << "Clouds bypass " << rate << " initially on " << initiallyOn
                      << " peak " << peak << " master scaling error " << error << std::endl;
            require(peak > .01f && error < 1.e-6f,
                    "route transition must apply master gain once");
        }
    }
}
void activeTailOwnership() {
    for (bool fine : {false, true}) {
        P p;
        prepare(p, 48000, fine ? 7 : 0, .5f, fine, !fine);
        juce::AudioBuffer<float> sample(2, 1);
        juce::MidiBuffer midi;
        midi.addEvent(juce::MidiMessage::noteOn(1, 48, juce::uint8(99)), 0);
        p.processBlock(sample, midi);
        require(std::isinf(p.getTailLengthSeconds()), "active desktop tail");
        set(p, IDs::dspFxProgram, 0);
        set(p, IDs::cloudsOn, 0);
        require(std::isinf(p.getTailLengthSeconds()), "unconsumed desktop tail");
        midi.clear();
        p.processBlock(sample, midi);
        require(std::isinf(p.getTailLengthSeconds()), "desktop tail during handoff");
        juce::AudioBuffer<float> block(2, 512);
        for (int i = 0; i < 16; ++i)
            p.processBlock(block, midi);
        require(std::isfinite(p.getTailLengthSeconds()), "retired desktop tail");
    }
}
void switching() {
    // Board Off, Legacy and Fine share a timeline with the same held note.
    // Wait beyond the output queue, route fades and first diffuse stereo taps.
    for (int renderer : {0, 1})
        for (int filter = 0; filter < 6; ++filter) {
            P p;
            set(p, IDs::synthesisHd, static_cast<float>(renderer));
            p.setFilterQuality(static_cast<FilterQuality>(filter % 3));
            p.setExperimentalSvfEnabled(filter >= 3);
            if (filter >= 3)
                p.setExperimentalSvfRouting(static_cast<ShruthiSvfDualRouting>(filter - 3));
            prepare(p, 48000, 0, .35f, false, false);
            juce::AudioBuffer<float> audio(2, 256);
            juce::MidiBuffer midi;
            midi.addEvent(juce::MidiMessage::noteOn(1, 41, juce::uint8(103)), 17);
            for (int route : {0, 1, 2, 1, 0}) {
                set(p, IDs::dspFxProgram, route == 0 ? 0.f : 7.f);
                set(p, IDs::fxRenderer, route == 2 ? 1.f : 0.f);
                for (bool enabled : {true, false}) {
                    set(p, IDs::cloudsOn, enabled ? 1.f : 0.f);
                    float difference = 0;
                    for (int block = 0; block < 32; ++block) {
                        p.processBlock(audio, midi);
                        midi.clear();
                        for (int i = 0; i < 256; ++i) {
                            const float l = audio.getSample(0, i), r = audio.getSample(1, i);
                            require(std::isfinite(l) && std::isfinite(r),
                                    "nonfinite route transition");
                            if (block >= 20)
                                difference = std::max(difference, std::abs(l - r));
                        }
                    }
                    require(enabled ? difference > 1.e-7f : difference == 0.f,
                            "Clouds switch stereo and exact mono return");
                }
            }
        }
}
void cloudsOwnership() {
    // Mute the send mix so that reverb cannot mask a lost recording.
    for (bool fine : {false, true})
        for (bool initiallyOn : {false, true}) {
            P p;
            set(p, IDs::cloudsMix, 0);
            prepare(p, 48000, 15, .4f, fine, initiallyOn);
            set(p, IDs::dspFxParam1, 54);
            set(p, IDs::dspFxParam2, 0);
            juce::AudioBuffer<float> audio(2, 256);
            juce::MidiBuffer midi;
            float peakBefore = 0, peakAfter = 0;
            for (int i = 0; i < 430; ++i) {
                midi.clear();
                if (i == 0)
                    midi.addEvent(juce::MidiMessage::noteOn(1, 48, juce::uint8(103)), 17);
                if (i == 130) {
                    set(p, IDs::dspFxParam2, 50);
                    midi.addEvent(juce::MidiMessage::noteOff(1, 48), 0);
                }
                if (i == 270)
                    set(p, IDs::cloudsOn, initiallyOn ? 0.f : 1.f);
                p.processBlock(audio, midi);
                if (i >= 160 && i < 270)
                    peakBefore = std::max(peakBefore, audio.getMagnitude(0, 256));
                if (i >= 315)
                    peakAfter = std::max(peakAfter, audio.getMagnitude(0, 256));
            }
            require(peakBefore > .01f && peakAfter > .5f * peakBefore,
                    "downstream Clouds switch erased recorded board audio");
            std::cout << "fine " << fine << " clouds initially " << initiallyOn
                      << " replay before " << peakBefore << " after " << peakAfter << '\n';
        }
}
void release() {
    P p;
    prepare(p, 48000, 8, .35f, true, true);
    juce::AudioBuffer<float> x(2, 256);
    float late = 0;
    for (int i = 0; i < 1000; ++i) {
        juce::MidiBuffer m;
        if (i == 0)
            m.addEvent(juce::MidiMessage::noteOn(1, 43, juce::uint8(111)), 0);
        if (i == 60)
            m.addEvent(juce::MidiMessage::noteOff(1, 43), 0);
        if (i == 800)
            m.addEvent(juce::MidiMessage::controllerEvent(1, 120, 0), 0);
        p.processBlock(x, m);
        if (i > 400 && i < 800)
            late = std::max(late, x.getMagnitude(0, 256));
        if (i > 803)
            require(x.getMagnitude(0, 256) < 1.e-7f, "panic clears tail");
    }
    require(late > 1.e-6f, "post-release energy");
    p.releaseResources();
    p.prepareToPlay(96000, 64);
    juce::MidiBuffer m;
    p.processBlock(x, m);
    require(x.getMagnitude(0, 256) < 1.e-7f, "rate change clears previously owned effects");
}
} // namespace
int main() {
    juce::ScopedJuceInitialiser_GUI gui;
    try {
        states();
        std::cout << "state migration and all factory locks passed\n";
        for (double rate :
             {8000., 22050., 32000., 44100., 48000., 88200., 96000., 176400., 192000., 384000.}) {
            compare(rate, 1, true, false);
            compare(rate, 7, true, true);
            compare(rate, 0, false, true);
            compare(rate, 8, false, true);
            std::cout << rate << " master, stereo and partitions passed\n";
        }
        routeMasterOwnership();
        activeTailOwnership();
        cloudsOwnership();
        switching();
        std::cout
            << "Both oscillator modes, six filter configurations and repeated bypass passed\n";
        release();
        std::cout << "tail, panic and rate changes passed\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
