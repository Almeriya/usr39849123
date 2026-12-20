// SPDX-FileCopyrightText: 2026 MontroneDSP
// SPDX-License-Identifier: GPL-3.0-or-later

#include "Plugin/PluginProcessor.h"
#include "Ui/SwaraXtLookAndFeel.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>

namespace {

constexpr int kRate = 48000;
constexpr int kBlock = 256;

struct Phrase {
    int note;
    juce::uint8 velocity;
    int hold;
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

bool render(int program, const Phrase& phrase, bool communityOnly)
{
    SwaraXtAudioProcessor processor;
    processor.setFilterQuality(swaraxt::FilterQuality::normal);
    juce::String error;
    if (!processor.loadPresetEntry({ {}, {}, program, true }, error))
    {
        std::fprintf(stderr, "%s\n", error.toRawUTF8());
        return false;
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
        const auto before = std::chrono::steady_clock::now();
        processor.processBlock(audio, midi);
        const auto elapsed = std::chrono::steady_clock::now() - before;
        metrics.maxCallbackUs = std::max(metrics.maxCallbackUs,
            std::chrono::duration<double, std::micro>(elapsed).count());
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
    return metrics.invalid == 0 && (!communityOnly || (metrics.clipped == 0 && metrics.peak > 1.0e-5));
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

int main(int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    if (argc == 2 && std::strcmp(argv[1], "--fonts") == 0)
        return checkFonts() ? 0 : 1;
    const bool communityOnly = argc == 2 && std::strcmp(argv[1], "--community") == 0;
    if (argc != 1 && !communityOnly)
    {
        std::fprintf(stderr, "Usage: %s [--community | --fonts]\n", argv[0]);
        return 2;
    }
    SwaraXtAudioProcessor catalog;
    const int legacyCount = swaraxt::kUserFactoryPresetStart + static_cast<int>(swaraxt::kUserFactoryPresetCount);
    const int start = communityOnly ? legacyCount : 0;
    const int end = communityOnly ? catalog.getNumPrograms() : legacyCount;
    if (start == end)
        std::fprintf(stderr, "No community presets available to render.\n");
    std::puts("program\tname\tnote\tvelocity\thold_samples\tpcm_samples\tpcm_fnv1a64\tinvalid\tclipped\tpeak\tdc\trms\tfirst_energy\tretrigger_energy\trelease_energy\tmax_callback_us");
    bool passed = true;
    for (int program = start; program < end; ++program)
        for (const auto& phrase : {Phrase{36, 52, kRate / 8}, Phrase{60, 91, kRate / 2},
                                  Phrase{84, 120, kRate}, Phrase{0, 1, kRate / 8},
                                  Phrase{127, 127, kRate / 8}})
            passed = render(program, phrase, communityOnly) && passed;
    return passed && start != end ? 0 : 1;
}
