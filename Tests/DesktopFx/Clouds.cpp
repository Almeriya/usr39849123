// Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
#include <iostream>
#include <stdexcept>

#include "Engine/Clouds/CloudsReverb.h"
using namespace swaraxt;
int main() {
    CloudsReverb tank;
    for (double fs :
         {8000., 22050., 32000., 44100., 48000., 88200., 96000., 176400., 192000., 384000.}) {
        tank.prepare(fs);
        tank.configure(true, 127, 127, 0);
        auto first = tank.wet(1);
        // Four input and two signed diffuser feed-through gains, no delayed terms yet.
        if (std::abs(first.left + .8 * .97 * std::pow(.7, 6)) > 1.e-6 && fs == 32000.)
            return 1;
        double ll = 0, rr = 0, lr = 0, peak = 0;
        for (int i = 1; i < fs * 3; ++i) {
            if (i % 211 == 0)
                tank.configure(true, 127, 127, (i / 211) % 128);
            auto v = tank.process(i > fs ? 0 : ((i / 53) % 2 ? 1.f : -1.f));
            ll += v.left * v.left;
            rr += v.right * v.right;
            lr += v.left * v.right;
            peak = std::max(peak, std::abs(static_cast<double>(v.left)));
        }
        double r = lr / std::sqrt(ll * rr);
        if (!(std::abs(r) < .995 && peak < 100))
            throw std::runtime_error("tank failed");
        std::cout << fs << " correlation " << r << " peak " << peak << '\n';
        tank.reset();
        tank.configure(true, 127, 104, 75);
        for (int i = 0; i < fs; ++i) {
            auto v = tank.wet(0);
            if (v.left != 0 || v.right != 0)
                return 2;
        }
    }
    tank.prepare(32000);
    tank.configure(true, 127, 104, 75);
    for (int i = 0; i < 32000 * 60; ++i)
        tank.process(i == 0 ? 1.f : 0.f);
    if (tank.draining())
        return 3;
}
