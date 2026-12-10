#!/bin/bash
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

root="$RUNNER_TEMP/swara-classic-research"
test -d "$root/raw" || exit 0
umask 077
archive="$root/private-research.tar.gz"
tar -czf "$archive" -C "$root" raw
SWARA_UPLOAD_PATHS="$archive" python3 -B scripts/macos/artifact_policy.py
openssl_bin="$(brew --prefix openssl@3)/bin/openssl"
"$openssl_bin" cms -encrypt -binary -aes-256-gcm -outform DER -in "$archive" \
  -out "$root/research.cms" Tools/Performance/Apple/evidence-recipient.txt
SWARA_UPLOAD_PATHS="$root/research.cms" python3 -B scripts/macos/artifact_policy.py
