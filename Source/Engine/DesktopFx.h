// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Clouds/CloudsReverb.h"
#include "DspBoard/FineBoardProcessor.h"
#include "SampleRate/HostResampler.h"

namespace swaraxt {
// The native voice may go dormant while this host-clock stage owns a tail.
// No lookahead, no second resampler and no dependency on callback size.
class DesktopFx {
    board::FineBoardProcessor board;
    CloudsReverb clouds;
    DcBlocker left, right;
    float gain{}, target{}, delta{}, fadeStep{}, level{1}, levelTarget{1};
    int ramp{}, remaining{};
    bool stereo{};
    StereoFrame last{}, panicStart{};
    int panicLength{}, panicRemaining{};

public:
    struct Route {
        bool fine{}, post{};
        bool operator!=(Route other) const noexcept {
            return fine != other.fine || post != other.post;
        }
    };
    void prepare(double rate) {
        board.prepare(rate);
        clouds.prepare(rate);
        left.prepare(rate);
        right.prepare(rate);
        ramp = static_cast<int>(std::ceil(.004 * rate));
        panicLength = static_cast<int>(std::ceil(.001 * rate));
        fadeStep = static_cast<float>(board::sampleRate / (rate * 120));
        reset();
    }
    void reset() noexcept {
        board.reset();
        clouds.reset();
        left.reset();
        right.reset();
        remaining = panicRemaining = 0;
        last = {};
        stereo = false;
        level = levelTarget = 1;
    }
    void panic() noexcept {
        board.panic();
        clouds.reset();
        left.reset();
        right.reset();
        if (!panicRemaining) {
            panicStart = last;
            panicRemaining = panicLength;
        }
    }
    void master(float value, bool snap) noexcept {
        if (snap) {
            gain = target = value;
            remaining = 0;
        } else if (value < target || value > target) {
            target = value;
            remaining = ramp;
            delta = (target - gain) / static_cast<float>(ramp);
        }
    }
    void fadeOut() noexcept { levelTarget = 0; }
    bool boardMuted() const noexcept { return level == 0; }
    bool cloudsActive() const noexcept { return clouds.active(); }
    const DcBlocker& outputDc() const noexcept { return left; }
    void setOutputDc(const DcBlocker& previous) noexcept { left = right = previous; }
    void change(bool wasPost, bool isPost, float volume) noexcept {
        board.reset();
        if (wasPost != isPost) {
            reset();
            master(volume, true);
        }
        level = 0;
        levelTarget = 1;
    }
    void reverb(bool on, int mix, int decay, int damp) noexcept {
        clouds.configure(on, mix, decay, damp);
    }
    void control(board::BoardControl c) noexcept { board.configure(c); }
    StereoFrame process(float input, bool fine) noexcept {
        if (remaining > 0) {
            gain += delta;
            if (!--remaining)
                gain = target;
        }
        level += std::clamp(levelTarget - level, -fadeStep, fadeStep);
        float mono = fine ? board.process(input) * level : input;
        auto pair = clouds.process(mono);
        if (clouds.active() && !stereo)
            right = left;
        stereo = clouds.active();
        pair.left = left.process(pair.left * gain);
        pair.right = stereo ? right.process(pair.right * gain) : pair.left;
        if (panicRemaining) {
            const auto t = static_cast<float>(panicRemaining--) / static_cast<float>(panicLength);
            float weight = t * t * (3 - 2 * t);
            pair.left += panicStart.left * weight;
            pair.right += panicStart.right * weight;
        }
        if (!std::isfinite(pair.left) || !std::isfinite(pair.right)) {
            reset();
            return {};
        }
        return last = pair;
    }
};
} // namespace swaraxt
