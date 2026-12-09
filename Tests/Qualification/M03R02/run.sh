#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
root="$RUNNER_TEMP/m03-r02"
source="$root/source"
donor=3c9300fed91e7fbb50b305d61193d1eb8bb6f0e5
mac=32c277b43dbb1381a7ff4d729c0769aa9fe2d801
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
        runner=()
        ;;
    *) exit 2 ;;
esac
git -C "$GITHUB_WORKSPACE" merge-base --is-ancestor "$baseline" "$GITHUB_SHA"
git -C "$GITHUB_WORKSPACE" worktree add --detach "$source" "$baseline"
test "$(git -C "$source" rev-parse HEAD)" = "$baseline"
git -C "$GITHUB_WORKSPACE" diff "$mac" "$GITHUB_SHA" -- "$fixture" | git -C "$source" apply
test "$(git -C "$source" diff --name-only)" = "$fixture"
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
cmake --build "$root/build" --target SwaraXTAudioParityTests --parallel 2
binary="$root/build/Tests/SwaraXTAudioParityTests_artefacts/Release/SwaraXTAudioParityTests"
export SWARAXT_R02_RAW_FILE="$root/evidence/test-g.f32le"
cd "$root/replay"
set +e
"${runner[@]}" "$binary" > "$root/replay.log" 2>&1
result=$?
set -e
python -B "$diagnostic/capture.py" "$root" "$source" "$binary" "$result" "$juce_sha" "$donor"
