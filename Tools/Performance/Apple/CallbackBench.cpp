// SPDX-FileCopyrightText: 2026 MontroneDSP
// SPDX-License-Identifier: GPL-3.0-or-later
#include <CoreFoundation/CoreFoundation.h>
#include <JuceHeader.h>
#include "Source/Plugin/SwaraXtParameterLayout.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iterator>
#include <memory>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
#include <time.h>
#include <type_traits>
#include <vector>

namespace
{
using namespace swaraxt::IDs;
using Clock = std::chrono::steady_clock;
using Nanoseconds = std::chrono::nanoseconds;
using State = juce::MemoryBlock;

void require(bool condition, const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

// Only the wrapper-specific state envelope changes. The embedded XML is the
// plugin's ordinary project state, including quality and the filter selection.
void editVstState(State& wrapped, const std::function<void(juce::XmlElement&)>& edit)
{
    auto envelope = juce::AudioProcessor::getXmlFromBinary(wrapped.getData(), static_cast<int>(wrapped.getSize()));
    require(envelope != nullptr && envelope->hasTagName("VST3PluginState"), "Unexpected VST3 state envelope");
    auto* section = envelope->getChildByName("IComponent");
    State component;
    require(section != nullptr && component.fromBase64Encoding(section->getAllSubText()) && component.getSize() > 9,
            "Missing VST3 component state");
    auto xml = juce::AudioProcessor::getXmlFromBinary(component.getData(), static_cast<int>(component.getSize()));
    require(xml != nullptr, "Invalid VST3 component XML");
    const auto* bytes = static_cast<const char*>(component.getData());
    const size_t coreSize = 9u + static_cast<size_t>(juce::ByteOrder::littleEndianInt(bytes + 4));
    require(coreSize <= component.getSize() && bytes[coreSize - 1] == '\0', "Invalid VST3 component state length");
    edit(*xml);
    State updated;
    juce::AudioProcessor::copyXmlToBinary(*xml, updated);
    updated.append(bytes + coreSize, component.getSize() - coreSize);
    section->deleteAllChildElements();
    section->addTextElement(updated.toBase64Encoding());
    juce::AudioProcessor::copyXmlToBinary(*envelope, wrapped);
}

struct ReleaseCF
{
    void operator()(CFTypeRef object) const noexcept { if (object != nullptr) CFRelease(object); }
};

template <class T>
using OwnedCF = std::unique_ptr<std::remove_pointer_t<T>, ReleaseCF>;

void editAuState(State& wrapped, const std::function<void(juce::XmlElement&)>& edit)
{
    const OwnedCF<CFDataRef> bytes(CFDataCreate(nullptr, static_cast<const UInt8*>(wrapped.getData()),
                                             static_cast<CFIndex>(wrapped.getSize())));
    const OwnedCF<CFPropertyListRef> plist(CFPropertyListCreateWithData(nullptr, bytes.get(),
        kCFPropertyListMutableContainers, nullptr, nullptr));
    require(plist && CFGetTypeID(plist.get()) == CFDictionaryGetTypeID(), "Invalid AU state dictionary");
    auto* dictionary = static_cast<CFMutableDictionaryRef>(const_cast<void*>(plist.get()));
    const auto key = CFSTR("jucePluginState");
    const auto component = static_cast<CFDataRef>(CFDictionaryGetValue(dictionary, key));
    require(component != nullptr && CFGetTypeID(component) == CFDataGetTypeID(), "Missing AU component state");
    auto xml = juce::AudioProcessor::getXmlFromBinary(CFDataGetBytePtr(component), static_cast<int>(CFDataGetLength(component)));
    require(xml != nullptr, "Invalid AU component XML");
    edit(*xml);
    State updated;
    juce::AudioProcessor::copyXmlToBinary(*xml, updated);
    const OwnedCF<CFDataRef> newComponent(CFDataCreate(nullptr, static_cast<const UInt8*>(updated.getData()),
                                                     static_cast<CFIndex>(updated.getSize())));
    CFDictionarySetValue(dictionary, key, newComponent.get());
    const OwnedCF<CFDataRef> serialized(CFPropertyListCreateData(nullptr, dictionary,
                                                               kCFPropertyListBinaryFormat_v1_0, 0, nullptr));
    require(serialized != nullptr, "Could not serialize AU state");
    wrapped.replaceAll(CFDataGetBytePtr(serialized.get()), static_cast<size_t>(CFDataGetLength(serialized.get())));
}

int integer(const char* text, int minimum, int maximum)
{
    char* end = nullptr;
    const auto value = std::strtol(text, &end, 10);
    require(end != text && *end == '\0' && value >= minimum && value <= maximum, "Invalid benchmark arguments");
    return static_cast<int>(value);
}

int64_t cpuTime()
{
    timespec stamp{};
    require(clock_gettime(CLOCK_THREAD_CPUTIME_ID, &stamp) == 0, "Could not read thread CPU clock");
    return int64_t(stamp.tv_sec) * 1000000000 + stamp.tv_nsec;
}

int64_t nanos(Clock::duration elapsed) { return std::chrono::duration_cast<Nanoseconds>(elapsed).count(); }

struct Scene
{
    const char* name;
    float resonance = 0.45f;
    int preset = 0;
    int note = 48;
};

constexpr Scene scenes[] = {
    {"fresh-idle"}, {"settled-idle"}, {"zero-resonance", 0.0f}, {"moderate-resonance"},
    {"maximum-resonance", 1.0f}, {"self-oscillation", 0.96f, 10}, {"driven-bass", 0.72f, 9, 36},
    {"fast-cutoff-lfo"}, {"continuous-cutoff"}, {"cutoff-envelope"}, {"release"}, {"retrigger"},
    {"fx-delay", 0.72f, 9}, {"fx-crush-delay", 0.25f, 1}, {"dual-svf"},
    {"feedback-transition"}, {"quality-transition"}
};

juce::XmlElement& parameter(juce::XmlElement& state, const char* id)
{
    for (auto* child : state.getChildIterator())
        if (child->hasTagName("PARAM") && child->getStringAttribute("id") == id)
            return *child;
    throw std::runtime_error(std::string("Missing serialized parameter ") + id);
}

using StateEditor = void (*)(State&, const std::function<void(juce::XmlElement&)>&);

struct Instance
{
    std::unique_ptr<juce::AudioPluginInstance> plugin;
    juce::AudioBuffer<float> audio;
    juce::MidiBuffer midi;
    juce::AudioProcessorParameter* cutoffAutomation = nullptr;
    juce::AudioProcessorParameter* resonanceAutomation = nullptr;
};

void configure(Instance& instance, StateEditor editState, const Scene& scene, int quality, bool original)
{
    auto& plugin = *instance.plugin;
    require(scene.preset < plugin.getNumPrograms(), "Factory program unavailable in host");
    plugin.setCurrentProgram(scene.preset);
    require(plugin.getCurrentProgram() == scene.preset, "Factory preset did not load");
    const std::string_view mode = scene.name;
    const bool dual = mode == "dual-svf";
    const int fx = mode == "fx-delay" ? 6 : mode == "fx-crush-delay" ? 9 : 0;
    State wrapped;
    plugin.getStateInformation(wrapped);
    editState(wrapped, [&](juce::XmlElement& xml) {
        require(xml.getIntAttribute("currentProgram", -1) == scene.preset && xml.getStringAttribute("presetName").isNotEmpty(),
                "Factory sound not reflected in serialized state");
        xml.setAttribute("filterQuality", quality);
        auto* selection = xml.getChildByName("FILTER_SELECTION");
        require(selection != nullptr, "Missing serialized filter model");
        selection->setAttribute("model", dual ? 1 : 0);
        const auto set = [&](const char* id, double value) { parameter(xml, id).setAttribute("value", value); };
        set(filterResonance, scene.resonance);
        if (scene.preset == 0) set(filterCutoff, 900.0);
        set(seqMode, 0.0);
        set(synthesisHd, original ? 0.0 : 1.0);
        set(dspFxProgram, fx);
        if (mode == "cutoff-envelope") {
            set(filterEnvDepth, 62.0);
            set(env1Attack, 22.0);
            set(env1Decay, 85.0);
        }
        if (mode == "fast-cutoff-lfo") {
            // Shruthi MOD_SRC_LFO_2=1 and MOD_DST_FILTER_CUTOFF=0.
            set(lfo2Rate, 124.0);
            set("mod.row1.source", 1.0);
            set("mod.row1.destination", 0.0);
            set("mod.row1.amount", 52.0);
        }
        if (mode == "driven-bass") {
            set(mixSub, 110.0);
            set(postMixer, 0.0);
        }
        if (mode == "settled-idle") set(env2Release, 0.0);
    });
    plugin.setStateInformation(wrapped.getData(), static_cast<int>(wrapped.getSize()));
    plugin.getStateInformation(wrapped);
    editState(wrapped, [&](juce::XmlElement& xml) {
        require(xml.getIntAttribute("currentProgram", -1) == scene.preset
                && xml.getIntAttribute("filterQuality", -1) == quality, "Preset or Classic quality restore failed");
        const auto* selection = xml.getChildByName("FILTER_SELECTION");
        require(selection != nullptr && selection->getIntAttribute("model", -1) == (dual ? 1 : 0),
                "Filter model restore failed");
        require(parameter(xml, synthesisHd).getDoubleAttribute("value") == (original ? 0.0 : 1.0)
                && parameter(xml, dspFxProgram).getDoubleAttribute("value") == fx
                && static_cast<float>(parameter(xml, filterResonance).getDoubleAttribute("value")) == scene.resonance,
                "Audio parameter restore failed");
    });
    if (mode == "continuous-cutoff" || mode == "feedback-transition") {
        auto*& automation = mode == "continuous-cutoff" ? instance.cutoffAutomation : instance.resonanceAutomation;
        const auto* name = mode == "continuous-cutoff" ? "Filter Cutoff" : "Filter Resonance";
        for (auto* candidate : plugin.getParameters())
            if (candidate->getName(64) == name) automation = candidate;
        require(automation != nullptr && automation->isAutomatable(), "Missing host automation parameter");
    }
}

void schedule(Instance& instance, const Scene& scene, int block, int warm, int frames, int rate)
{
    const std::string_view mode = scene.name;
    const int releaseBlock = mode == "settled-idle" ? -warm + rate / (8 * frames) : 0;
    instance.audio.clear();
    instance.midi.clear();
    if (mode != "fresh-idle" && block == -warm)
        instance.midi.addEvent(juce::MidiMessage::noteOn(1, scene.note, (juce::uint8)100), 0);
    if ((mode == "settled-idle" || mode == "release") && block == releaseBlock)
        instance.midi.addEvent(juce::MidiMessage::noteOff(1, scene.note), frames - 1);
    if (mode == "retrigger" && block >= 0) {
        if (block % 16 == 0) instance.midi.addEvent(juce::MidiMessage::noteOff(1, scene.note), frames - 1);
        if (block % 16 == 1) instance.midi.addEvent(juce::MidiMessage::noteOn(1, scene.note, (juce::uint8)100), frames - 1);
    }
    if (mode == "quality-transition" && block > 0 && block % 64 == 0)
        instance.midi.addEvent(juce::MidiMessage::noteOn(1, scene.note, (juce::uint8)100), 0);
    if (auto* resonance = instance.resonanceAutomation) {
        if ((block + warm) % 80 == 0) {
            constexpr std::array<float, 4> levels {0.0f, 0.5f, 1.0f, 0.0f};
            resonance->setValueNotifyingHost(levels[static_cast<size_t>((block + warm) / 80) % levels.size()]);
        }
    }
    if (auto* cutoff = instance.cutoffAutomation) {
        const auto t = (block + warm) % 80;
        const float ramp = static_cast<float>(t <= 40 ? t : 80 - t) / 40.0f;
        cutoff->setValueNotifyingHost(0.35f + ramp * 0.42f);
    }
}

void write(const std::string& path, const void* data, size_t size)
{
    std::ofstream file(path, std::ios::binary);
    file.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
    file.close();
    require(file.good(), "Could not write benchmark evidence");
}

struct Timing { int64_t wall, cpu; };

double percentile(std::vector<int64_t> data, double fraction)
{
    std::sort(data.begin(), data.end());
    return static_cast<double>(data[static_cast<size_t>(static_cast<double>(data.size() - 1) * fraction)]);
}
}

int main(int argc, char** argv)
{
    try {
        if (argc == 4 && std::string_view(argv[1]) == "AU" && std::string_view(argv[3]) == "--discover-only") {
            const juce::ScopedJuceInitialiser_GUI gui;
            juce::AudioUnitPluginFormat format;
            juce::OwnedArray<juce::PluginDescription> types;
            format.findAllTypesForFile(types, argv[2]);
            if (types.isEmpty()) {
                std::puts("AU_DISCOVERY_PENDING");
                return 2;
            }
            require(types.size() == 1 && types[0]->name == "Swara XT" && types[0]->version == "1.4.2"
                    && types[0]->manufacturerName == "MontroneDSP", "Unexpected discovered AU identity");
            std::puts("AU_DISCOVERY_EXACT_PASS");
            return 0;
        }
        require(argc >= 10 && argc <= 12, "Arguments: AU|VST3 BUNDLE SCENE QUALITY RATE BLOCK INSTANCES CALLBACKS OUTPUT_PREFIX [--timing-only] [--original]");
        const std::string_view format = argv[1], sceneName = argv[3], qualityName = argv[4];
        const auto* scene = std::find_if(std::begin(scenes), std::end(scenes), [&](const Scene& candidate) { return sceneName == candidate.name; });
        require(scene != std::end(scenes), "Unknown benchmark workload");
        const int quality = qualityName == "Eco" ? 2 : qualityName == "Normal" ? 1 : qualityName == "High" ? 0 : -1;
        require(quality >= 0, "Unknown benchmark quality");
        const int rate = integer(argv[5], 48000, 96000);
        const int frames = integer(argv[6], 32, 256);
        const int count = integer(argv[7], 1, 8);
        const int callbacks = integer(argv[8], 1, 20000);
        require(rate == 48000 || rate == 96000, "Unsupported benchmark rate");
        require(frames == 32 || frames == 128 || frames == 256, "Unsupported benchmark block size");
        const std::string prefix = argv[9];
        bool capture = true, original = false;
        for (int i = 10; i < argc; ++i) {
            const std::string_view flag = argv[i];
            if (flag == "--timing-only") capture = false;
            else if (flag == "--original") original = true;
            else throw std::runtime_error("Unsupported benchmark option");
        }
        const juce::ScopedJuceInitialiser_GUI gui;
        juce::AudioPluginFormatManager manager;
        if (format == "VST3") manager.addFormat(std::make_unique<juce::VST3PluginFormat>());
        else if (format == "AU") manager.addFormat(std::make_unique<juce::AudioUnitPluginFormat>());
        else throw std::runtime_error("Unsupported benchmark format");
        const StateEditor editState = format == "VST3" ? editVstState : editAuState;
        juce::OwnedArray<juce::PluginDescription> types;
        manager.getFormat(0)->findAllTypesForFile(types, argv[2]);
        require(types.size() == 1 && types[0]->name == "Swara XT" && types[0]->version == "1.4.2"
                && types[0]->manufacturerName == "MontroneDSP", "Expected one SWARA XT 1.4.2 plugin");
        std::vector<Instance> instances(static_cast<size_t>(count));
        for (auto& instance : instances) {
            juce::String error;
            instance.plugin = manager.createPluginInstance(*types[0], static_cast<double>(rate), frames, error);
            require(instance.plugin != nullptr, "Plugin instance creation failed");
            configure(instance, editState, *scene, quality, original);
            instance.plugin->setNonRealtime(false);
            instance.plugin->prepareToPlay(static_cast<double>(rate), frames);
            require(instance.plugin->getTotalNumOutputChannels() == 2, "Expected stereo output");
            require(instance.plugin->getLatencySamples() == (rate == 48000 ? 18 : 35), "Unexpected benchmark plugin latency");
            instance.audio.setSize(std::max(2, instance.plugin->getTotalNumInputChannels()), frames);
            instance.midi.ensureSize(512);
        }
        std::vector<Timing> timings(static_cast<size_t>(callbacks));
        std::vector<float> audio;
        if (capture) audio.reserve(static_cast<size_t>(callbacks) * count * frames * 2u);
        std::vector<int64_t> emptyWall(1024), emptyCpu(1024);
        for (size_t i = 0; i < emptyWall.size(); ++i) {
            const auto beforeCpu = cpuTime();
            const auto before = Clock::now();
            const auto after = Clock::now();
            emptyCpu[i] = cpuTime() - beforeCpu;
            emptyWall[i] = nanos(after - before);
        }
        const int warmSamples = sceneName == "fresh-idle" ? 0 : sceneName == "settled-idle" ? 2 * rate : rate / 3;
        const int warm = (warmSamples + frames - 1) / frames;
        uint64_t hash = 14695981039346656037ull;
        float peak = 0.0f, warmPeak = 0.0f;
        int activeQuality = quality;
        for (int block = -warm; block < callbacks; ++block) {
            if (sceneName == "quality-transition" && block > 0 && block % 64 == 0) {
                activeQuality = (activeQuality + 1) % 3;
                for (auto& instance : instances) {
                    State wrapped;
                    instance.plugin->getStateInformation(wrapped);
                    editState(wrapped, [&](juce::XmlElement& xml) { xml.setAttribute("filterQuality", activeQuality); });
                    instance.plugin->setStateInformation(wrapped.getData(), static_cast<int>(wrapped.getSize()));
                }
            }
            for (auto& instance : instances) schedule(instance, *scene, block, warm, frames, rate);
            const auto beforeCpu = cpuTime();
            const auto before = Clock::now();
            for (auto& instance : instances) instance.plugin->processBlock(instance.audio, instance.midi);
            const auto elapsed = nanos(Clock::now() - before);
            const auto elapsedCpu = cpuTime() - beforeCpu;
            if (block >= 0) timings[static_cast<size_t>(block)] = {elapsed, elapsedCpu};
            for (const auto& instance : instances)
                for (int channel = 0; channel < 2; ++channel) {
                    const float* samples = instance.audio.getReadPointer(channel);
                    if (block >= 0 && capture) audio.insert(audio.end(), samples, samples + frames);
                    for (int frame = 0; frame < frames; ++frame) {
                        const float value = samples[frame];
                        require(std::isfinite(value), "Nonfinite benchmark audio");
                        if (block < 0) { warmPeak = std::max(warmPeak, std::abs(value)); continue; }
                        peak = std::max(peak, std::abs(value));
                        uint32_t bits;
                        std::memcpy(&bits, &value, sizeof bits);
                        hash = (hash ^ bits) * 1099511628211ull;
                    }
                }
        }
        if (sceneName == "fresh-idle") require(warmPeak == 0.0f && peak == 0.0f, "Fresh idle unexpectedly made noise");
        else if (sceneName == "settled-idle") require(warmPeak > 1e-5f, "Settled idle never sounded before note-off");
        else require(peak > 1e-5f, "Active workload was silent");
        std::ofstream trace(prefix + ".csv");
        trace << "callback,wall_ns,thread_cpu_ns,deadline_miss\n";
        std::vector<int64_t> wall, cpu;
        wall.reserve(timings.size()); cpu.reserve(timings.size());
        int misses = 0;
        const double deadline = 1.0e9 * frames / rate;
        for (size_t i = 0; i < timings.size(); ++i) {
            const auto [wallTime, cpuTimeNs] = timings[i];
            const bool missed = static_cast<double>(wallTime) > deadline;
            trace << i << ',' << wallTime << ',' << cpuTimeNs << ',' << missed << '\n';
            misses += missed;
            wall.push_back(wallTime); cpu.push_back(cpuTimeNs);
        }
        trace.close(); require(trace.good(), "Could not write callback trace");
        State state;
        instances.front().plugin->getStateInformation(state);
        State componentState;
        editState(state, [&](juce::XmlElement& xml) {
            require(xml.getIntAttribute("filterQuality", -1) == activeQuality, "Quality changed during benchmark");
            juce::AudioProcessor::copyXmlToBinary(xml, componentState);
        });
        if (capture) write(prefix + ".audio.f32le", audio.data(), audio.size() * sizeof(float));
        // Archive the effective component state independently of the host envelope.
        write(prefix + ".state", componentState.getData(), componentState.getSize());
        for (auto& instance : instances) instance.plugin->releaseResources();
        std::printf("{\"format\":\"%s\",\"scene\":\"%s\",\"quality\":\"%s\",\"synthesis\":\"%s\",\"rate\":%d,\"frames\":%d,\"instances\":%d,\"callbacks\":%d,"
                    "\"median_ns\":%.0f,\"p95_ns\":%.0f,\"p99_ns\":%.0f,\"max_ns\":%.0f,\"median_thread_cpu_ns\":%.0f,\"p99_thread_cpu_ns\":%.0f,"
                    "\"empty_wall_ns\":%.0f,\"empty_cpu_ns\":%.0f,\"deadline_misses\":%d,\"peak\":%.9g,\"warm_peak\":%.9g,\"audio_hash\":\"%016llx\"}\n",
                    argv[1], scene->name, argv[4], original ? "Original" : "HD", rate, frames, count, callbacks,
                    percentile(wall, .5), percentile(wall, .95), percentile(wall, .99), percentile(wall, 1.0),
                    percentile(cpu, .5), percentile(cpu, .99), percentile(emptyWall, .5), percentile(emptyCpu, .5),
                    misses, static_cast<double>(peak), static_cast<double>(warmPeak), static_cast<unsigned long long>(hash));
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL: %s\n", error.what());
        return 1;
    }
}
