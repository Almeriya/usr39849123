// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#include "Ui/SwaraXtBoardPanel.h"
#include "Plugin/SwaraXtParameterLayout.h"
#include <array>

namespace swaraxt::ui {
BoardPanel::BoardPanel()
{
    addAndMakeVisible(fx_);
    addAndMakeVisible(renderer_);
    addChildComponent(delay_);
    addChildComponent(on_);
    on_.setClickingTogglesState(true);
    on_.setTitle("Clouds stereo reverb");
    on_.setTooltip("Enable Clouds after the board effects");
    on_.onStateChange = [this] { on_.setButtonText(on_.getToggleState() ? "ON" : "OFF"); };
    for (auto* knob : { &mix_, &decay_, &damp_ }) addChildComponent(*knob);
    for (auto* control : { &control1_, &control2_ }) addAndMakeVisible(*control);
    addChildComponent(replay_);
    replay_.setTooltip("Unchecked: record. Checked: replay. Recorded audio is transient and is cleared on preset/state load.");
    fx_.combo().addListener(this);
    lookAndFeelChanged();
    refreshContext();
}

BoardPanel::~BoardPanel()
{
    fx_.combo().removeListener(this);
}

void BoardPanel::attach(juce::AudioProcessorValueTreeState& apvts)
{
    if (fxAttachment_) return;
    // The parameter's choice list is the single UI/host source of ordering.
    const auto attachChoice = [&apvts](juce::ComboBox& combo, const char* id) {
        const auto* parameter = dynamic_cast<juce::AudioParameterChoice*>(apvts.getParameter(id));
        jassert(parameter != nullptr);
        combo.addItemList(parameter->choices, 1);
        return std::make_unique<juce::AudioProcessorValueTreeState::ComboBoxAttachment>(apvts, id, combo);
    };
    rendererAttachment_ = std::make_unique<juce::ParameterAttachment>(
        *apvts.getParameter(IDs::fxRenderer), [this](float v) {
            renderer_.setSelectedIndex(static_cast<int>(v));
            refreshContext();
        });
    delayAttachment_ = std::make_unique<juce::ParameterAttachment>(
        *apvts.getParameter(IDs::delayMode), [this](float v) {
            delay_.setSelectedIndex(static_cast<int>(v));
        });
    renderer_.onSelect = [this](int i) { rendererAttachment_->setValueAsCompleteGesture(static_cast<float>(i)); };
    delay_.onSelect = [this](int i) { delayAttachment_->setValueAsCompleteGesture(static_cast<float>(i)); };
    rendererAttachment_->sendInitialUpdate();
    delayAttachment_->sendInitialUpdate();
    using State = juce::AudioProcessorValueTreeState;
    onAttachment_ = std::make_unique<State::ButtonAttachment>(apvts, IDs::cloudsOn, on_);
    mixAttachment_ = std::make_unique<State::SliderAttachment>(apvts, IDs::cloudsMix, mix_.slider());
    decayAttachment_ = std::make_unique<State::SliderAttachment>(apvts, IDs::cloudsDecay, decay_.slider());
    dampAttachment_ = std::make_unique<State::SliderAttachment>(apvts, IDs::cloudsDamp, damp_.slider());
    mix_.slider().setDoubleClickReturnValue(true, 54);
    decay_.slider().setDoubleClickReturnValue(true, 104);
    damp_.slider().setDoubleClickReturnValue(true, 75);
    fxAttachment_ = attachChoice(fx_.combo(), IDs::dspFxProgram);
    control1Attachment_ = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(apvts, IDs::dspFxParam1, control1_.slider());
    control2Attachment_ = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(apvts, IDs::dspFxParam2, control2_.slider());
    // ParameterAttachment uses RAW values. The existing 0..63 domain maps to
    // native CV2 in steps of four; replay begins at CV2=128, not raw 0.5.
    replayAttachment_ = std::make_unique<juce::ParameterAttachment>(
        *apvts.getParameter(IDs::dspFxParam2), [this](float value) {
            replay_.setToggleState(value >= 32, juce::dontSendNotification);
        });
    replay_.onClick = [this] {
        replayAttachment_->setValueAsCompleteGesture(replay_.getToggleState() ? 63.0f : 0.0f);
    };
    replayAttachment_->sendInitialUpdate();
    control1_.slider().setDoubleClickReturnValue(true, 64);
    control2_.slider().setDoubleClickReturnValue(true, 0);
    refreshContext();
}

void BoardPanel::resized()
{
    auto area = getLocalBounds();
    auto space = area;
    on_.setBounds(space.removeFromLeft(66).reduced(3, 0).withSizeKeepingCentre(60, 23));
    mix_.setBounds(space.removeFromLeft(space.getWidth() / 3));
    decay_.setBounds(space.removeFromLeft(space.getWidth() / 2));
    damp_.setBounds(space);
    auto choices = area.removeFromLeft(124);
    fx_.setBounds(choices.removeFromTop(35));
    choices.removeFromTop(1);
    renderer_.setBounds(choices.removeFromTop((choices.getHeight() - 1) / 2));
    choices.removeFromTop(1);
    delay_.setBounds(choices);
    area.removeFromLeft(6);
    control1_.setBounds(area.removeFromLeft((area.getWidth() - 4) / 2));
    area.removeFromLeft(4);
    control2_.setBounds(area);
    replay_.setBounds(area.withSizeKeepingCentre(area.getWidth(), 24));
}

void BoardPanel::comboBoxChanged(juce::ComboBox*) { refreshContext(); }

void BoardPanel::lookAndFeelChanged()
{
    replay_.setColour(juce::ToggleButton::textColourId, Palette::cream());
    replay_.setColour(juce::ToggleButton::tickColourId, Palette::accent());
    replay_.setColour(juce::ToggleButton::tickDisabledColourId, Palette::muted());
}

void BoardPanel::showClouds(bool visible)
{
    space_ = visible;
    refreshContext();
}

void BoardPanel::refreshContext()
{
    // Public Off precedes the 16 source programs. Tempo delays use CV1 as
    // feedback, whereas free delays use it as time; CV2 is additive amount.
    static constexpr std::array<std::array<const char*, 2>, 17> names {{
        {{ "", "" }}, {{ "FOLD", "FUZZ" }}, {{ "RATE", "BITS" }},
        {{ "TIME", "FEEDBACK" }}, {{ "TIME", "FEEDBACK" }}, {{ "FREQUENCY", "MIX" }},
        {{ "TIME", "AMOUNT" }}, {{ "TIME", "AMOUNT" }}, {{ "TIME", "AMOUNT" }},
        {{ "TIME", "AMOUNT" }}, {{ "TIME", "AMOUNT" }},
        {{ "FEEDBACK", "AMOUNT" }}, {{ "FEEDBACK", "AMOUNT" }},
        {{ "FEEDBACK", "AMOUNT" }}, {{ "FEEDBACK", "AMOUNT" }},
        {{ "TIME / PITCH", "" }}, {{ "PITCH", "MIX" }}
    }};
    const auto choice = juce::jlimit(0, 16, fx_.combo().getSelectedItemIndex());
    const auto& context = names[static_cast<std::size_t>(choice)];
    control1_.setLabel(context[0]);
    control2_.setLabel(context[1]);
    control1_.slider().setTooltip(context[0]);
    control2_.slider().setTooltip(context[1]);
    fx_.setVisible(!space_);
    renderer_.setVisible(!space_);
    const bool delay = (choice >= 6 && choice <= 8) || (choice >= 11 && choice <= 14);
    delay_.setVisible(!space_ && delay && renderer_.selectedIndex() == 1);
    control1_.setVisible(!space_ && choice != 0);
    control2_.setVisible(!space_ && choice != 0 && choice != 15);
    replay_.setVisible(!space_ && choice == 15);
    on_.setVisible(space_);
    for (auto* knob : { &mix_, &decay_, &damp_ }) knob->setVisible(space_);
}
}
