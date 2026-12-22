// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Ui/SwaraXtPanels.h"

namespace swaraxt::ui {
class BoardPanel final : public juce::Component, private juce::ComboBox::Listener {
public:
    BoardPanel();
    ~BoardPanel() override;
    void attach(juce::AudioProcessorValueTreeState&);
    void resized() override;
    void showClouds(bool visible);
    bool showingClouds() const noexcept { return space_; }
    void lookAndFeelChanged() override;
    juce::ComboBox& fxCombo() noexcept { return fx_.combo(); }
    SvfSegments& rendererForTests() noexcept { return renderer_; }
    juce::TextButton& cloudsEnabledForTests() noexcept { return on_; }
    SwaraXtKnob& control1() noexcept { return control1_; }
    SwaraXtKnob& control2() noexcept { return control2_; }
    juce::ToggleButton& replayButton() noexcept { return replay_; }
private:
    void comboBoxChanged(juce::ComboBox*) override;
    void refreshContext();
    bool space_ = false;
    SvfSegments renderer_ { "FX Renderer", { "LEGACY", "FINE" }, SvfSegments::Style::compact };
    juce::TextButton on_ { "OFF" };
    SwaraXtKnob mix_ { "MIX" }, decay_ { "DECAY" }, damp_ { "DAMP" };
    SwaraXtSelector fx_ { "FX", {} };
    SwaraXtKnob control1_ { "" }, control2_ { "" };
    juce::ToggleButton replay_ { "Replay" };
    std::unique_ptr<juce::AudioProcessorValueTreeState::ComboBoxAttachment> fxAttachment_;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> control1Attachment_, control2Attachment_;
    std::unique_ptr<juce::ParameterAttachment> replayAttachment_, rendererAttachment_;
    std::unique_ptr<juce::AudioProcessorValueTreeState::ButtonAttachment> onAttachment_;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> mixAttachment_, decayAttachment_, dampAttachment_;
};
}
