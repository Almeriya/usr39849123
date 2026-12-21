#!/usr/bin/env bash
# Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
# Run in a scratch directory with the raw Probes inputs. Read-only upstream.
set -eu
test "$(git -C "$U" rev-parse HEAD)" = f4cfa7697095a28d292bff758beb51deb49b5a86
test "$(git -C "$U/stmlib" rev-parse HEAD)" = e3bd7c9cc00e4364166f9905c0509b6ffd0535ec
test "$(git -C "$M" rev-parse HEAD)" = fa20b23cf53e0134901a0341297acd61d9ade19f
mkdir -p control/clouds/dsp/fx
# Keep the release oracle intact. A second build selects the original
# template's uncompressed storage and only changes the backing element type.
sed 's/FORMAT_12_BIT/FORMAT_32_BIT/g; s/uint16_t\*/float*/g' "$U/clouds/dsp/fx/reverb.h" > control/clouds/dsp/fx/reverb.h
sed 's/uint16_t store/float store/' "$M/host/clouds_original.cpp" > control/float.cpp
clang++ -std=c++17 -DTEST -O2 -I"$U" "$M/host/clouds_original.cpp" -o upstream
clang++ -std=c++17 -DTEST -O2 -Icontrol -I"$U" control/float.cpp -o uncompressed
for decay in 0 104 127; do
    ./upstream 1 < input-"$decay".f32 > upstream-"$decay".f32
    ./uncompressed 1 < input-"$decay".f32 > float-"$decay".f32
done
