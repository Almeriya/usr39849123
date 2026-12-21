// SPDX-FileCopyrightText: 2026 MontroneDSP
// SPDX-License-Identifier: GPL-3.0-or-later

#include "Plugin/PluginProcessor.h"
#include "Plugin/OriginalFactoryPresetData.h"
#include "Ui/SwaraXtLookAndFeel.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <stdexcept>

namespace {

constexpr int kRate = 48000;
constexpr int kBlock = 256;

struct Phrase {
    int note;
    juce::uint8 velocity;
    int hold;
    bool chord = false;
};

struct Metrics {
    std::uint64_t pcm = 14695981039346656037ull;
    double peak = 0.0;
    double sum = 0.0;
    double energy = 0.0;
    double firstEnergy = 0.0;
    double retriggerEnergy = 0.0;
    double releaseEnergy = 0.0;
    double maxCallbackUs = 0.0;
    unsigned invalid = 0;
    unsigned clipped = 0;
    unsigned samples = 0;

    void add(float sample, int position, int hold, int retrigger, int release)
    {
        std::uint32_t bits;
        static_assert(sizeof(bits) == sizeof(sample));
        std::memcpy(&bits, &sample, sizeof(bits));
        for (int bit = 0; bit < 32; bit += 8)
        {
            pcm ^= (bits >> bit) & 255u;
            pcm *= 1099511628211ull;
        }
        ++samples;
        if (!std::isfinite(sample))
        {
            ++invalid;
            return;
        }
        const double value = sample;
        const double squared = value * value;
        peak = std::max(peak, std::abs(value));
        sum += value;
        energy += squared;
        if (std::abs(value) >= 1.0) ++clipped;
        if (position < hold) firstEnergy += squared;
        if (position >= retrigger && position < release) retriggerEnergy += squared;
        if (position >= release) releaseEnergy += squared;
    }
};

Metrics render(int program, const Phrase& phrase, juce::AudioFormatWriter* writer = nullptr)
{
    SwaraXtAudioProcessor processor;
    processor.setFilterQuality(swaraxt::FilterQuality::normal);
    juce::String error;
    if (!processor.loadPresetEntry({ {}, {}, program, true }, error))
    {
        std::fprintf(stderr, "%s\n", error.toRawUTF8());
        throw std::runtime_error(error.toStdString());
    }
    processor.prepareToPlay(kRate, kBlock);
    juce::AudioBuffer<float> audio(2, kBlock);
    juce::MidiBuffer midi;
    const int retrigger = phrase.hold + kRate / 20;
    const int release = retrigger + phrase.hold / 2;
    Metrics metrics;
    for (int start = 0; start < release + kRate; start += kBlock)
    {
        midi.clear();
        audio.clear();
        const auto add = [&](int position, const juce::MidiMessage& event) {
            if (start <= position && position < start + kBlock)
                midi.addEvent(event, position - start);
        };
        add(31, juce::MidiMessage::noteOn(1, phrase.note, phrase.velocity));
        add(phrase.hold, juce::MidiMessage::noteOff(1, phrase.note));
        add(retrigger, juce::MidiMessage::noteOn(1, phrase.note, phrase.velocity));
        add(release, juce::MidiMessage::noteOff(1, phrase.note));
        if (phrase.chord)
        {
            for (const int interval : {3, 7})
            {
                add(31, juce::MidiMessage::noteOn(1, phrase.note + interval, phrase.velocity));
                add(phrase.hold, juce::MidiMessage::noteOff(1, phrase.note + interval));
                add(retrigger, juce::MidiMessage::noteOn(1, phrase.note + interval, phrase.velocity));
                add(release, juce::MidiMessage::noteOff(1, phrase.note + interval));
            }
        }
        const auto before = std::chrono::steady_clock::now();
        processor.processBlock(audio, midi);
        const auto elapsed = std::chrono::steady_clock::now() - before;
        metrics.maxCallbackUs = std::max(metrics.maxCallbackUs,
            std::chrono::duration<double, std::micro>(elapsed).count());
        if (writer != nullptr && !writer->writeFromAudioSampleBuffer(audio, 0, kBlock))
            throw std::runtime_error("could not write demo audio");
        for (int sample = 0; sample < kBlock; ++sample)
            for (int channel = 0; channel < audio.getNumChannels(); ++channel)
                metrics.add(audio.getSample(channel, sample), start + sample, phrase.hold, retrigger, release);
    }
    std::printf("%d\t%s\t%d\t%u\t%d\t%u\t%016llx\t%u\t%u\t%.9g\t%.9g\t%.9g\t%.9g\t%.9g\t%.9g\t%.3f\n",
                program, processor.getProgramName(program).toRawUTF8(),
                phrase.note, static_cast<unsigned>(phrase.velocity), phrase.hold, metrics.samples,
                static_cast<unsigned long long>(metrics.pcm), metrics.invalid, metrics.clipped,
                metrics.peak, metrics.sum / metrics.samples, std::sqrt(metrics.energy / metrics.samples),
                metrics.firstEnergy, metrics.retriggerEnergy, metrics.releaseEnergy, metrics.maxCallbackUs);
    processor.releaseResources();
    return metrics;
}

const juce::PopupMenu* findCollection(juce::Component& component, const juce::String& name)
{
    if (auto* combo = dynamic_cast<juce::ComboBox*>(&component))
    {
        for (juce::PopupMenu::MenuItemIterator items(*combo->getRootMenu()); items.next();)
            if (items.getItem().text == name && items.getItem().subMenu != nullptr)
                return items.getItem().subMenu.get();
    }
    for (auto* child : component.getChildren())
        if (auto* menu = findCollection(*child, name))
            return menu;
    return nullptr;
}

void checkFactoryCollection(juce::Component& editor,
                            const std::vector<SwaraXtAudioProcessor::PresetEntry>& entries,
                            const juce::String& name, int firstProgram, int endProgram)
{
    const auto* menu = findCollection(editor, name);
    if (menu == nullptr)
        throw std::runtime_error(name.toStdString() + " missing from the preset menu");

    std::vector<bool> found(static_cast<std::size_t>(endProgram - firstProgram), false);
    for (juce::PopupMenu::MenuItemIterator categories(*menu); categories.next();)
    {
        const auto& category = categories.getItem();
        if (category.text.isEmpty() || category.subMenu == nullptr || category.subMenu->getNumItems() == 0)
            throw std::runtime_error("Invalid factory category submenu");

        for (juce::PopupMenu::MenuItemIterator presets(*category.subMenu); presets.next();)
        {
            const auto& item = presets.getItem();
            const int program = item.itemID - 1;
            if (program < firstProgram || program >= endProgram)
                throw std::runtime_error("Unexpected program in factory category submenu");
            const auto index = static_cast<std::size_t>(program - firstProgram);
            const auto& entry = entries.at(static_cast<std::size_t>(program));
            if (found[index] || !entry.isFactory || entry.factoryIndex != program
                || entry.collection != name || entry.category != category.text
                || item.text != entry.name || item.customCallback == nullptr)
                throw std::runtime_error("Incorrect menu item for " + entry.name.toStdString());
            found[index] = true;
        }
    }

    if (std::find(found.begin(), found.end(), false) != found.end())
        throw std::runtime_error("Missing presets in " + name.toStdString());
}

void checkOriginalRecall()
{
    SwaraXtAudioProcessor source;
    const auto entries = source.getPresetEntries();
    {
        std::unique_ptr<juce::AudioProcessorEditor> editor(source.createEditor());
        const int originalStart = swaraxt::kOriginalFactoryPresetStart;
        checkFactoryCollection(*editor, entries, "Legacy Collection", 0, originalStart);
        checkFactoryCollection(*editor, entries, "Original Collection", originalStart,
                               originalStart + static_cast<int>(swaraxt::kOriginalPresetCount));
    }
    std::fprintf(stderr, "Legacy Collection browser lists all %d factory programs by category.\n",
                 swaraxt::kOriginalFactoryPresetStart);
    SwaraXtAudioProcessor restored;
    for (std::size_t i = 0; i < swaraxt::kOriginalPresetCount; ++i)
    {
        const auto& record = swaraxt::kOriginalPresets[i];
        const int program = swaraxt::kOriginalFactoryPresetStart + static_cast<int>(i);
        const auto& entry = entries.at(static_cast<std::size_t>(program));
        const auto failure = [&record](const char* reason) {
            throw std::runtime_error(std::string(record.name) + ": " + reason);
        };
        juce::String error;
        if (entry.name != record.name || entry.category != record.category
            || entry.collection != "Original Collection" || !source.loadPresetEntry(entry, error))
            failure("catalog or preset load mismatch");

        juce::MemoryBlock state;
        source.getStateInformation(state);
        restored.setStateInformation(state.getData(), static_cast<int>(state.getSize()));
        if (restored.getCurrentProgram() != program
            || !restored.sequenceState().toValueTree().isEquivalentTo(source.sequenceState().toValueTree()))
            failure("state recall mismatch");
        for (std::size_t j = 0; j < record.paramCount; ++j)
        {
            const auto param = record.params[j];
            const auto* expected = source.getApvts().getRawParameterValue(param.id);
            const auto* actual = restored.getApvts().getRawParameterValue(param.id);
            if (expected == nullptr || actual == nullptr
                || std::abs(expected->load() - param.value) > std::max(0.002, std::abs(param.value) * .00002)
                || std::abs(expected->load() - actual->load()) > .002f)
                failure(param.id);
        }
    }
    std::fprintf(stderr, "Original Collection browser and %zu state round trips passed.\n",
                 swaraxt::kOriginalPresetCount);
}

bool renderDemos(const juce::File& dir)
{
    if (dir.createDirectory().failed())
        throw std::runtime_error("could not create demo directory");
    constexpr std::array<const char*, 10> picks {
        "Copper Coil Punch", "Mercury Ribbon Vibrato", "Paper Relay Broken",
        "Quartz Lattice Pendulum", "Tectonic Glass Overtones", "Frosted Sundial Shimmer",
        "Nickel Chimes Bell", "Rubble Snare Tail", "Spectral Knot Alternation", "Comet Wake Approach"
    };
    bool passed = true;
    for (const auto* name : picks)
    {
        const auto* record = std::find_if(std::begin(swaraxt::kOriginalPresets),
                                          std::end(swaraxt::kOriginalPresets), [name](const auto& preset) {
            return std::strcmp(preset.name, name) == 0;
        });
        if (record == std::end(swaraxt::kOriginalPresets))
            throw std::runtime_error(std::string("missing demo preset ") + name);
        const auto file = dir.getChildFile(juce::String(name) + ".wav");
        if (file.exists())
            throw std::runtime_error("choose an empty demo directory");
        juce::WavAudioFormat format;
        std::unique_ptr<juce::OutputStream> stream(file.createOutputStream());
        auto writer = format.createWriterFor(stream, juce::AudioFormatWriterOptions()
            .withSampleRate(kRate).withNumChannels(2).withBitsPerSample(24));
        if (writer == nullptr)
            throw std::runtime_error("could not open demo audio");
        const juce::String category(record->category);
        const bool chord = category == "Arpeggios" || category == "Pads and Duo sounds";
        const int note = category == "Bass" || category == "Percussion" ? 48 : 60;
        const auto metrics = render(swaraxt::kOriginalFactoryPresetStart + static_cast<int>(
            record - std::begin(swaraxt::kOriginalPresets)), {note, 99, kRate * 2, chord}, writer.get());
        passed = metrics.invalid == 0 && metrics.clipped == 0 && metrics.peak > .0001 && passed;
    }
    return passed;
}

bool checkFonts()
{
    const swaraxt::ui::SwaraXtLookAndFeel lookAndFeel;
    const auto body = lookAndFeel.font(swaraxt::ui::TextRole::aboutBody).getTypefaceName();
    const auto heading = lookAndFeel.font(swaraxt::ui::TextRole::sectionHeader).getTypefaceName();
    std::printf("Body typeface: %s\nHeading typeface: %s\n", body.toRawUTF8(), heading.toRawUTF8());
    return body.startsWith("Adriatica Next 2P Fit") && heading == "Adriatica Next 2P Fit Cn";
}

}  // namespace

int main(int argc, char** argv) try
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    if (argc == 2 && std::strcmp(argv[1], "--fonts") == 0)
        return checkFonts() ? 0 : 1;
    if (argc == 2 && std::strcmp(argv[1], "--recall-original") == 0)
    {
        checkOriginalRecall();
        return 0;
    }
    if (argc == 3 && std::strcmp(argv[1], "--demos") == 0)
        return renderDemos(juce::File(juce::String(argv[2]))) ? 0 : 1;
    const bool communityOnly = argc == 2 && std::strcmp(argv[1], "--community") == 0;
    const bool originalOnly = argc == 2 && std::strcmp(argv[1], "--original") == 0;
    if (argc != 1 && !communityOnly && !originalOnly)
    {
        std::fprintf(stderr, "Usage: %s [--community | --original | --recall-original | --fonts | --demos DIR]\n",
                     argv[0]);
        return 2;
    }
    if (originalOnly)
        checkOriginalRecall();
    SwaraXtAudioProcessor catalog;
    const int legacyCount = swaraxt::kOriginalFactoryPresetStart;
    const int originalEnd = legacyCount + static_cast<int>(swaraxt::kOriginalPresetCount);
    const int start = communityOnly ? originalEnd : (originalOnly ? legacyCount : 0);
    const int end = communityOnly ? catalog.getNumPrograms() : (originalOnly ? originalEnd : legacyCount);
    if (start == end)
        std::fprintf(stderr, "No community presets available to render.\n");
    std::puts("program\tname\tnote\tvelocity\thold_samples\tpcm_samples\tpcm_fnv1a64\tinvalid\tclipped\tpeak\tdc\trms\tfirst_energy\tretrigger_energy\trelease_energy\tmax_callback_us");
    bool passed = true;
    for (int program = start; program < end; ++program)
    {
        if (originalOnly)
        {
            const juce::String category(swaraxt::kOriginalPresets[program - legacyCount].category);
            const bool chord = category == "Arpeggios" || category == "Pads and Duo sounds";
            bool audible = false;
            for (const auto& phrase : {Phrase{42, 64, kRate * 3 / 10},
                                      Phrase{60, 94, kRate * 9 / 10, chord},
                                      Phrase{78, 118, kRate * 11 / 10}})
            {
                const auto metrics = render(program, phrase);
                passed = metrics.invalid == 0 && metrics.clipped == 0
                    && std::abs(metrics.sum / metrics.samples) < .05 && passed;
                audible |= metrics.peak > .0001;
            }
            passed = audible && passed;
            continue;
        }
        for (const auto& phrase : {Phrase{36, 52, kRate / 8}, Phrase{60, 91, kRate / 2},
                                  Phrase{84, 120, kRate}, Phrase{0, 1, kRate / 8},
                                  Phrase{127, 127, kRate / 8}})
        {
            const auto metrics = render(program, phrase);
            passed = passed && metrics.invalid == 0 &&
                (!communityOnly || (metrics.clipped == 0 && metrics.peak > 1.0e-5));
        }
    }
    return passed && start != end ? 0 : 1;
}
catch (const std::exception& error)
{
    std::fprintf(stderr, "%s\n", error.what());
    return 1;
}
