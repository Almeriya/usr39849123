#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
root="$RUNNER_TEMP/m03-r02"
source="$root/source"
donor=3c9300fed91e7fbb50b305d61193d1eb8bb6f0e5
mac=32c277b43dbb1381a7ff4d729c0769aa9fe2d801
raw_diagnostic=db3e13aa48504024d903d8eac77254705ca73848
fixture=Tests/AudioRegression/AudioRegressionTestsMain.cpp
diagnostic="$GITHUB_WORKSPACE/Tests/Qualification/M03R02"
mkdir -p "$root/evidence" "$root/replay"
case "$TEST_PLATFORM" in
    linux-x86_64)
        test "$(uname -s)" = Linux
        baseline=$donor
        juce_sha=3fb5cbc0340758596dac39f7c8de47d562b4896e
        platform_flags=(-DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++)
        runner=(xvfb-run -a -s '-screen 0 1600x1200x24' bash "$GITHUB_WORKSPACE/scripts/ci/run-linux.sh")
        ;;
    mac-x86_64|mac-arm64)
        test "$(uname -s)" = Darwin
        xcodebuild -version | grep -Fx 'Xcode 16.4'
        baseline=$mac
        juce_sha=e18f7f506c0b96f2c738a0bcd7fe6467a5005ad8
        platform_flags=("-DCMAKE_OSX_ARCHITECTURES=$TEST_ARCH" -DCMAKE_OSX_DEPLOYMENT_TARGET=11.0)
        runner=(/usr/bin/env)
        ;;
    *) exit 2 ;;
esac
git -C "$GITHUB_WORKSPACE" merge-base --is-ancestor "$baseline" "$GITHUB_SHA"
git -C "$GITHUB_WORKSPACE" worktree add --detach "$source" "$baseline"
test "$(git -C "$source" rev-parse HEAD)" = "$baseline"
git -C "$GITHUB_WORKSPACE" diff "$mac" "$raw_diagnostic" -- "$fixture" | git -C "$source" apply --index
test "$(git -C "$source" diff --cached --name-only)" = "$fixture"
git -C "$source" -c url.https://github.com/.insteadOf=git://github.com/ submodule update --init --recursive
git -C "$source" submodule status --recursive > "$root/submodules.txt"
git init -q "$root/JUCE"
git -C "$root/JUCE" fetch -q --depth 1 https://github.com/juce-framework/JUCE.git "$juce_sha"
git -C "$root/JUCE" checkout -q --detach FETCH_HEAD
test "$(git -C "$root/JUCE" rev-parse HEAD)" = "$juce_sha"
test -z "$(git -C "$root/JUCE" status --porcelain --untracked-files=all --ignored)"
cmake -S "$source" -B "$root/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON "-DSWARAXT_JUCE_DIR=$root/JUCE" \
    -DSWARA_BUILD_TESTS=ON -DSWARA_BUILD_STANDALONE=OFF -DSWARA_BUILD_SKIN_EDITOR=OFF \
    -DSWARAXT_SHARE_TEST_JUCE=ON -DSWARAXT_SHARE_TEST_PRODUCTION=ON \
    -DSWARA_RATE_RESEARCH_VARIANT=D "${platform_flags[@]}"
binary="$root/build/Tests/SwaraXTAudioParityTests_artefacts/Release/SwaraXTAudioParityTests"
replay() {
    local mode=$1
    local result
    cmake --build "$root/build" --target SwaraXTAudioParityTests --parallel 2
    mkdir "$root/replay/$mode"
    cd "$root/replay/$mode"
    if "${runner[@]}" "$binary" > "$root/replay-$mode.log" 2>&1; then
        result=0
    else
        result=$?
    fi
    python -B "$diagnostic/capture.py" "$root" "$source" "$binary" "$result" "$juce_sha" "$donor" "$mode"
}
export SWARAXT_R02_RAW_FILE="$root/evidence/test-g.f32le"
replay raw
if [[ "${SWARAXT_R02_ARITHMETIC_CONTROLS:-0}" == 1 ]]; then
    python -B "$diagnostic/controls.py" "$root" "$source" "$binary"
    exit 0
fi
git -C "$GITHUB_WORKSPACE" diff "$raw_diagnostic" "$GITHUB_SHA" -- "$fixture" \
    Source/Engine/M03R02Trace.h Source/Engine/SwaraXtEngine.cpp Source/Engine/Filter/SwaraXtFilter.h \
    Source/Engine/Filter/Circuit/Ir3109BoardCore.h Source/Engine/Filter/Circuit/Ir3109Pole.h \
    Source/Engine/SampleRate/PolyphaseHalfband2x.h | git -C "$source" apply --index
export SWARAXT_R02_RAW_FILE="$root/evidence/test-g-traced.f32le"
export SWARAXT_R02_TRACE_PREFIX="$root/evidence/test-g"
replay traced
cmp "$root/evidence/test-g.f32le" "$root/evidence/test-g-traced.f32le"
test -s "$root/evidence/test-g.ops.le"
test -s "$root/evidence/test-g.stages.le"
