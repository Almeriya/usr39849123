// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
// Independent raw probes. Write into a dedicated scratch directory.
#include <fstream>
#include <iostream>
#include <stdexcept>

#include "Engine/Clouds/CloudsReverb.h"
#include "Engine/DspBoard/BoardArithmetic.h"
#include "Engine/DspBoard/FineBoardProcessor.h"
using namespace swaraxt;
using namespace swaraxt::board;
namespace {
void put(std::ofstream& file, float sample) {
    if (!std::isfinite(sample))
        throw std::runtime_error("nonfinite probe");
    file.write(reinterpret_cast<const char*>(&sample), sizeof(sample));
}
void check(bool value) {
    if (!value)
        throw std::runtime_error("probe failed");
}
constexpr double tau = 6.283185307179586;
void stress(int fs) {
    FineBoardResponse response;
    response.prepare(fs);
    std::ofstream impulse("response-" + std::to_string(fs) + ".f32", std::ios::binary);
    for (int i = 0; i < 16384; ++i)
        put(impulse, response.process(i == 0 ? 1.f : 0.f));
    FineBoardProcessor fine;
    fine.prepare(fs);
    BoardControl c;
    for (int p = 0; p <= 16; ++p) {
        c.effect = effectFromChoice(p);
        for (unsigned block = 0; block < 1024; ++block) {
            c.cv1 = static_cast<uint8_t>(block * 37);
            c.cv2 = static_cast<uint8_t>(block / 32 % 2 ? 255 : block * 11);
            c.tempo = static_cast<uint8_t>(40 + block % 201);
            bool hd = (block / 256) % 2 == 0;
            fine.configure(c, hd);
            if (block % 249 == 0)
                fine.panic();
            for (unsigned n = 0; n < 40; ++n) {
                float x = (block / 8) % 2 ? 1.f : -1.f;
                float y = fine.process(x);
                check(std::isfinite(y) && std::abs(y) < 1024);
            }
        }
        fine.reset();
    }
}
} // namespace
int main() {
    for (int fs : {8000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000, 384000})
        stress(fs);
    constexpr int rate = 48000;
    FineBoardProcessor board;
    board.prepare(rate);
    BoardControl c;
    c.effect = Effect::delay;
    c.cv1 = 254;
    c.cv2 = 252;
    for (int hz : {997, 4000})
        for (bool hd : {false, true}) {
            board.reset();
            board.configure(c, hd);
            std::ofstream file("tone-" + std::to_string(hz) + (hd ? "-hd.f32" : "-legacy.f32"),
                               std::ios::binary);
            for (int i = 0; i < 3 * rate; ++i) {
                float dry = .125f * static_cast<float>(std::sin(tau * hz * i / rate));
                put(file, board.render(dry) - dry);
            }
        }
    for (int p : {6, 7, 8, 11, 12, 13, 14}) {
        c.effect = effectFromChoice(p);
        c.tempo = 120;
        c.cv1 = 192;
        board.reset();
        board.configure(c, true);
        std::ofstream file("echo-" + std::to_string(p) + ".f32", std::ios::binary);
        for (int i = 0; i < rate * 10; ++i)
            put(file, board.render(i == 0 ? 1.f : 0.f));
    }
    // Maximum feedback, signed DC and 30 s of dense tempo changes.
    c.effect = Effect::delay3_16;
    c.cv1 = 255;
    c.cv2 = 255;
    for (float sign : {-1.f, 1.f}) {
        board.reset();
        float peak = 0;
        for (int i = 0; i < rate * 32; ++i) {
            if (i % 53 == 0) {
                c.tempo = static_cast<uint8_t>(40 + (i / 53) % 201);
                board.configure(c);
            }
            float y = board.render(i < rate * 2 ? sign : 0.f);
            check(std::isfinite(y));
            peak = std::max(peak, std::abs(y));
        }
        std::cout << "Sync maximum feedback DC " << sign << " peak " << peak << '\n';
    }
    // End-to-end quiet-input transfer through the selected board arithmetic.
    std::ofstream floor("quiet.f32", std::ios::binary);
    c.effect = Effect::distortion;
    c.cv1 = c.cv2 = 0;
    board.reset();
    board.configure(c);
    for (int i = 0; i < rate; ++i) {
        float x = .001f * static_cast<float>(std::sin(tau * 997 * i / rate));
        put(floor, x);
        put(floor, std::round(x * 2048) / 2048);
        put(floor, board.render(x));
    }
    for (int d : {0, 104, 127}) {
        CloudsReverb tank;
        tank.prepare(32000);
        tank.configure(true, 127, d, 75);
        std::ofstream output("tank-" + std::to_string(d) + ".f32", std::ios::binary);
        std::ofstream input("input-" + std::to_string(d) + ".f32", std::ios::binary);
        for (int i = 0; i < 32000 * 24; ++i) {
            if (i % 32 == 0) {
                put(input, static_cast<float>(d) / 127);
                put(input, 52.f / 127);
                put(input, 1);
            }
            float x = i == 0 ? 1.f : 0.f;
            put(input, x);
            put(input, x);
            auto v = tank.wet(x);
            put(output, v.left);
            put(output, v.right);
        }
    }
}
