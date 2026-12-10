#!/bin/bash
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

checkout=$(pwd -P)
tools="$checkout/Tools/Performance/Apple"
root="$RUNNER_TEMP/swara-classic-research"
base=104a7b5f10935980be4990bf2b1178ce552fc0c7
test "$GITHUB_REF" = "refs/heads/ci/classic-apple-perf-probe/$GITHUB_SHA"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test -z "$(git status --porcelain)"
test "$(git merge-base "$base" HEAD)" = "$base"
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(uname -m)" = arm64
test "$(xcodebuild -version | head -1)" = 'Xcode 16.4'
test "$(sw_vers -productVersion | cut -d. -f1)" = 15
while IFS= read -r path; do
  case "$path" in
    Tools/Performance/Apple/*|.github/workflows/macos-classic-apple-perf-r01.yml) ;;
    *) exit 1 ;;
  esac
done < <(git diff --name-only "$base" HEAD)

mkdir -p "$root/raw" "$root/generated"
raw="$root/raw"
git worktree add --detach "$root/baseline" "$base"
source="$root/baseline"
test "$(git -C "$source" rev-parse 'HEAD^{tree}')" = debe4a1483a7b244ef5b5d63a2cdd4cc2e514507
sed 's/^#cmakedefine /#define /' \
  "$source/cmake/RateConversionConfig.h.in" > "$root/generated/RateConversionConfig.h"
cp "$root/generated/RateConversionConfig.h" "$raw/"
{
  printf 'Research SHA %s\nRun %s attempt %s\nBaseline %s\n' "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$base"
  xcodebuild -version
  xcrun clang++ --version
  uname -m
  sw_vers
} > "$raw/provenance.txt"

flags=(-std=c++17 -O3 -flto -arch arm64 -mmacosx-version-min=11.0
       -DSWARAXT_ENABLE_IR3109_SOLVER_TESTS=1 -DSWARAXT_IR3109_SOLVER_TRACE=1
       -I "$root/generated" -I "$source/Source" -I "$source/Tests/Filter" "$tools/BoardReplay.cpp")
{
  set -x
  xcrun clang++ "${flags[@]}" -o "$root/uninstrumented"
  xcrun clang++ "${flags[@]}" -fprofile-instr-generate -o "$root/instrumented"
  LLVM_PROFILE_FILE="$raw/train-1.profraw" "$root/instrumented" 1 > /dev/null
  LLVM_PROFILE_FILE="$raw/train-2.profraw" "$root/instrumented" 2 > /dev/null
  xcrun llvm-profdata merge -o "$raw/training.profdata" "$raw/train-1.profraw" "$raw/train-2.profraw"
  xcrun llvm-profdata show --counts "$raw/training.profdata" > "$raw/profile-metadata.txt"
  xcrun clang++ "${flags[@]}" "-fprofile-instr-use=$raw/training.profdata" \
    -Werror=profile-instr-out-of-date -o "$root/profile-guided"
  "$root/uninstrumented" | gzip -n > "$raw/held-out-uninstrumented.bin.gz"
  "$root/profile-guided" | gzip -n > "$raw/held-out-profile-guided.bin.gz"
  cmp "$raw/held-out-uninstrumented.bin.gz" "$raw/held-out-profile-guided.bin.gz"
  test "$(lipo -archs "$root/uninstrumented")" = arm64
  test "$(lipo -archs "$root/profile-guided")" = arm64
  stat -f '%N %z' "$root/uninstrumented" "$root/profile-guided" > "$raw/executable-sizes.txt"
  shasum -a 256 "$root/uninstrumented" "$root/profile-guided" "$raw"/*.bin.gz > "$raw/sha256.txt"
} > "$raw/pgo-build-and-replay.log" 2>&1
printf 'NATIVE_ARM64_PGO_CIRCUIT_REPLAY_MATCHED\n' | tee "$raw/decision.txt"
