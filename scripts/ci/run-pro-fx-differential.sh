#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

baseline=fc7a8ebc36889f7bbdb4e616452c7bb559c0a957
candidate=b05b67b31ce56934358c6220f6d32b0ff52a5a77
root="$RUNNER_TEMP/pro-150-linux-differential"
evidence="$RUNNER_TEMP/arith-differential/evidence"
mkdir -p "$evidence" "$root"
cd "$GITHUB_WORKSPACE"
test "$(git rev-parse HEAD^)" = "$candidate"
test "$(git rev-parse "$baseline^{tree}")" = 97b3d8a101925ce14b071657aff825e994de1a88
test "$(git rev-parse "$candidate^{tree}")" = 6bf9ae634f6d5fdbf2092269f6807031076e24a7
git diff --exit-code "$baseline" "$candidate" -- Tests/DesktopFx/Capture.cpp Tests/DesktopFx/CallbackTiming.h
printf '%s\n' "$baseline $candidate" > "$evidence/revisions.txt"

juce=3fb5cbc0340758596dac39f7c8de47d562b4896e
git clone --filter=blob:none --no-checkout https://github.com/juce-framework/JUCE.git "$root/JUCE"
git -C "$root/JUCE" checkout --detach "$juce"
test "$(git -C "$root/JUCE" rev-parse HEAD)" = "$juce"
{
    uname -a
    gcc --version
    g++ --version
    sha256sum "$(readlink -f "$(command -v g++)")"
    sha256sum "$(g++ -print-prog-name=cc1plus)"
    cmake --version
    printf 'JUCE %s\nRunner image %s\n' "$juce" "${ImageVersion:-unknown}"
} > "$evidence/toolchain.txt"

for side in baseline candidate; do
    case "$side" in
        baseline) revision="$baseline" ;;
        candidate) revision="$candidate" ;;
    esac
    src="$root/$side"
    build="$root/$side-build"
    git worktree add --detach "$src" "$revision"
    git -C "$src" -c url.https://github.com/.insteadOf=git://github.com/ submodule update --init --recursive
    git -C "$src" show -s --format='%H %T' HEAD > "$evidence/$side-source.txt"
    git -C "$src" submodule status --recursive | cut -d'(' -f1 > "$evidence/$side-dependencies.txt"
    if grep -Eq '^[-+U]' "$evidence/$side-dependencies.txt"; then exit 1; fi
    cmake -S "$src" -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++ -DSWARAXT_JUCE_DIR="$root/JUCE" \
        -DSWARA_BUILD_TESTS=ON -DSWARA_BUILD_STANDALONE=OFF -DSWARA_BUILD_SKIN_EDITOR=OFF \
        -DSWARAXT_SHARE_TEST_JUCE=ON -DSWARAXT_SHARE_TEST_PRODUCTION=ON \
        > "$evidence/$side-configure.log" 2>&1 || { tail -n 40 "$evidence/$side-configure.log"; exit 1; }
    cmake --build "$build" --parallel 2 --target SwaraXTDesktopFxCapture \
        > "$evidence/$side-build.log" 2>&1 || { tail -n 40 "$evidence/$side-build.log"; exit 1; }
    cp "$build/Tests/SwaraXTDesktopFxCapture" "$root/$side-capture"
    sha256sum "$root/$side-capture" > "$evidence/$side-binary.txt"
    mkdir "$evidence/$side"
    (cd "$evidence/$side" && "$root/$side-capture" --extended > corpus.csv)
    test "$(find "$evidence/$side" -maxdepth 1 -name '*.f32' | wc -l)" = 48
    test "$(grep -c '^matrix-' "$evidence/$side/corpus.csv")" = 204
    test "$(wc -l < "$evidence/$side/parameters.tsv")" = 341
    test "$(wc -l < "$evidence/$side/states.tsv")" = 341
    (cd "$evidence/$side" && sha256sum -- *.f32 corpus.csv parameters.tsv states.tsv session.bin > ../"$side"-content.sha256)
done
diff -u "$evidence/"{baseline,candidate}-dependencies.txt
diff -u "$evidence/"{baseline,candidate}-content.sha256

i=0
for side in baseline candidate candidate baseline; do
    i=$((i + 1))
    path="$evidence/timing-$i-$side"
    mkdir "$path"
    (cd "$path" && "$root/$side-capture" --timing > audio.txt)
    test -s "$path/timings.csv"
done
for path in "$evidence"/timing-*; do
    cmp "$path/audio.txt" "$evidence/timing-1-baseline/audio.txt"
done
printf '48 exact PCM files, 204 render cases, 341 state and parameter records, and four matched timing transcripts\n' \
    > "$evidence/PASS.txt"
