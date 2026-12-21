// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#include <iostream>
#include <stdexcept>

#include "Engine/DspBoard/FineBoardProcessor.h"
using namespace swaraxt::board;
static void check(bool ok) {
    if (!ok)
        throw std::runtime_error("HD delay invariant");
}
int main() {
    for (double fs :
         {8000., 22050., 32000., 44100., 48000., 88200., 96000., 176400., 192000., 384000.}) {
        HdDelay line;
        line.prepare(fs);
        BoardControl c;
        c.cv2 = 255;
        double maxError = 0;
        for (int p : {6, 7, 8, 11, 12, 13, 14})
            for (int x : {0, 87, 255}) {
                c.effect = effectFromChoice(p);
                c.cv1 = static_cast<unsigned char>(x);
                c.tempo = static_cast<unsigned char>(x == 0 ? 40 : x == 87 ? 127 : 240);
                int k = c.tempo * (p == 11 ? 12 : p == 12 ? 9 : p == 13 ? 6 : 4) / 4 - 40;
                double frames = p <= 8 ? resources::lut_res_delay_duration[x] *
                                             resources::lut_res_delay_decimation[x]
                                       : resources::lut_res_tap_delay_duration[k] *
                                             resources::lut_res_tap_delay_decimation[k];
                double d = fs * (frames * 510 / 20000000.);
                int base = static_cast<int>(d);
                line.reset();
                line.configure(c);
                double dark = 0;
                for (int i = 0; i < base + 6; ++i) {
                    double h = 0;
                    if (i >= base - 1 && i <= base + 2) {
                        h = 1;
                        for (int j = base - 1; j <= base + 2; ++j)
                            if (j != i)
                                h *= (d - j) / (i - j);
                    }
                    dark = h + std::pow(.625, 44100 / fs) * (dark - h);
                    double expected = (p == 8 ? dark : h) * 255 / 256;
                    double actual = line.process(i == 0 ? 1.f : 0.f) - (i == 0 ? 1 : 0);
                    maxError = std::max(maxError, std::abs(actual - expected));
                }
            }
        check(maxError < 2.e-6);
        c.effect = Effect::delay3_16;
        c.cv1 = 255;
        line.reset();
        for (int i = 0; i < fs * 4; ++i) {
            if (i % 37 == 0) {
                c.tempo = static_cast<unsigned char>(40 + (i / 37) % 201);
                line.configure(c);
            }
            float v = line.process(i < fs ? ((i / 71) % 2 ? 1.f : -1.f) : 0.f);
            check(std::isfinite(v) && std::abs(v) < 324);
        }
        line.reset();
        line.configure(c);
        for (int i = 0; i < fs * 1.3; ++i)
            check(line.process(0) == 0);
        std::cout << fs << " cubic peak error " << maxError << '\n';
    }
}
