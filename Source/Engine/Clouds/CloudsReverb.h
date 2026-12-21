// Copyright 2014 Emilie Gillet.
//
// Author: Emilie Gillet (emilie.o.gillet@gmail.com)
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in
// all copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
// THE SOFTWARE.
//
// See http://creativecommons.org/licenses/MIT/ for more information.
// Desktop adaptation Copyright 2026 MontroneDSP.
// Derived from Clouds reverb.h, fx_engine.h and stmlib cosine_oscillator.h.
// See THIRD_PARTY_NOTICES.md for immutable source revisions.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace swaraxt {
struct StereoFrame {
    float left, right;
};

class CloudsReverb {
    // Rounded stmlib approximate oscillator coefficients, not ideal sines.
    // Keep the product rounded separately even on FMA-capable processors.
    struct Motion {
        float coefficient, y0, y1;
        double from = 1, to = 1;
        explicit Motion(int code) noexcept
            : coefficient(2.f - static_cast<float>(code) / 8388608.f), y0(.5f),
              y1(.25f * coefficient) {}
        void tick() noexcept {
            volatile float product = coefficient * y0;
            const float next = product - y1;
            y1 = y0;
            y0 = next;
            from = to;
            to = std::clamp(.5f + y1, -.005f, 1.005f);
        }
        double value(double phase) const noexcept { return from + (to - from) * phase; }
    };
    Motion smear{67}, shimmer{25};
    std::vector<float> memory;
    std::array<unsigned, 10> base{}, tail{};
    std::array<float, 128> poles{};
    double scale{}, phase{}, increment{};
    unsigned size{}, cursor{}, age{}, rewrite{}, quiet{}, retire{};
    float lpL{}, lpR{}, mix{}, feedback{}, pole{}, mixGoal{}, timeGoal{}, poleGoal{}, step{};
    bool running{}, enabled{}, initial = true;

    unsigned index(unsigned line, unsigned distance) const noexcept {
        const unsigned p = cursor + base[line] + distance;
        return p >= size ? p - size : p;
    }
    void write(unsigned line, float x, unsigned offset = 0) noexcept {
        memory[index(line, offset)] = std::abs(x) < 1.e-24f ? 0 : x;
        if (std::abs(x) > 1.e-10f)
            quiet = 0;
    }
    float tap(unsigned line, double offset) const noexcept {
        const auto n = static_cast<unsigned>(offset);
        const float a = age >= n ? memory[index(line, n)] : 0.f;
        const float b = age > n ? memory[index(line, n + 1)] : 0.f;
        return a + (b - a) * static_cast<float>(offset - n);
    }
    float end(unsigned i) const noexcept {
        // The first diffuser writes at two offsets on every frame.
        return age + (i == 0 ? rewrite : 0) >= tail[i] ? memory[index(i, tail[i])] : 0.f;
    }
    float allpass(unsigned i, float x, float g) noexcept {
        const float delayed = end(i);
        const float sum = x + g * delayed;
        write(i, sum);
        return delayed - g * sum;
    }
    void clearTank() noexcept {
        age = cursor = quiet = 0;
        lpL = lpR = 0;
        phase = 1;
        smear = Motion(67);
        shimmer = Motion(25);
        running = false;
    }

public:
    void prepare(double rate) {
        scale = rate / 32000;
        increment = 1000 / rate;
        step = static_cast<float>(44100 / (32768 * rate));
        constexpr unsigned lengths[] = {112, 161, 240, 398, 1652, 2037, 3410, 1912, 1662, 4781};
        size = 0;
        for (unsigned i = 0; i < 10; ++i) {
            base[i] = size;
            tail[i] = static_cast<unsigned>(std::round(lengths[i] * scale));
            size += tail[i] + 2;
        }
        rewrite = static_cast<unsigned>(std::round(100 * scale));
        retire = static_cast<unsigned>(std::ceil(.5 * rate));
        for (unsigned i = 0; i < 128; ++i)
            poles[i] = static_cast<float>(1 - std::pow(.03 + .37 * i / 127, 1 / scale));
        memory.assign(size, 0);
        reset();
    }
    void reset() noexcept {
        clearTank();
        initial = true;
        enabled = false;
        mix = mixGoal = 0;
    }
    void configure(bool on, int amount, int decay, int damp) noexcept {
        enabled = on;
        mixGoal = on ? .54f * static_cast<float>(std::clamp(amount, 0, 127)) / 127 : 0;
        timeGoal = .35f + .63f * static_cast<float>(std::clamp(decay, 0, 127)) / 127;
        poleGoal = poles[static_cast<unsigned>(std::clamp(damp, 0, 127))];
        if (initial) {
            feedback = timeGoal;
            pole = poleGoal;
            mix = mixGoal;
            initial = false;
        }
    }
    bool active() const noexcept { return enabled || mix > 0; }
    bool draining() const noexcept { return running; }
    StereoFrame wet(float mono) noexcept {
        if (phase >= 1) {
            phase -= 1;
            smear.tick();
            shimmer.tick();
        }
        cursor = cursor ? cursor - 1 : size - 1;
        // Interpolate at the host clock between original 1 kHz positions.
        write(0, tap(0, (10 + 60 * smear.value(phase)) * scale), rewrite);
        float diffuse = .4f * mono;
        for (unsigned i = 0; i < 4; ++i)
            diffuse = allpass(i, diffuse, .7f);
        const float leftIn =
            diffuse + feedback * tap(9, (4680 + 100 * shimmer.value(phase)) * scale);
        phase += increment;
        lpL += pole * (leftIn - lpL);
        const float l = allpass(5, allpass(4, lpL, -.7f), .7f);
        write(6, l);
        lpR += pole * (diffuse + feedback * end(6) - lpR);
        const float r = allpass(8, allpass(7, lpR, .7f), -.7f);
        write(9, r);
        if (age < size)
            ++age;
        return {2 * l, 2 * r};
    }
    StereoFrame process(float mono) noexcept {
        mix += std::clamp(mixGoal - mix, -80 * step, 80 * step);
        feedback += std::clamp(timeGoal - feedback, -23 * step, 23 * step);
        pole += std::clamp(poleGoal - pole, -20 * step, 20 * step);
        if (!active()) {
            if (running)
                clearTank();
            return {mono, mono};
        }
        if (mono != 0)
            running = true;
        if (!running)
            return {0, 0};
        const auto y = wet(mono);
        if (++quiet > retire)
            clearTank();
        return {mono + mix * (y.left - mono), mono + mix * (y.right - mono)};
    }
};
} // namespace swaraxt
