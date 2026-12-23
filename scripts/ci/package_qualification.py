# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind a distribution build to the completed native gate for its source."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys

from desktop import LINUX_PROFILES, WINDOWS_PROFILES

REPO = 'Almeriya/usr39849123'


def verify(platform, revision, run_id, directory):
    if (platform not in ('windows', 'linux') or not re.fullmatch(r'[0-9a-f]{40}', revision)
            or not re.fullmatch(r'[1-9][0-9]*', run_id)):
        raise ValueError('Invalid native qualification coordinates')
    if os.environ['GITHUB_REPOSITORY'] != REPO or os.environ['GITHUB_SHA'] != revision:
        raise RuntimeError('Distribution environment does not match the reviewed Pro source')

    run = json.loads(subprocess.check_output(
        ['gh', 'api', f'repos/{REPO}/actions/runs/{run_id}'], text=True, timeout=60))
    if (run['head_sha'] != revision or run['repository']['full_name'] != REPO
            or run['head_repository']['full_name'] != REPO
            or run['path'] != f'.github/workflows/{platform}-qualification.yml'
            or run['status'] != 'completed' or run['conclusion'] != 'success'):
        raise RuntimeError('The selected native qualification did not pass for the reviewed Pro source')

    directory.mkdir()
    subprocess.run(['gh', 'run', 'download', run_id, '--repo', REPO,
                    '--name', f'gate-{platform}-{revision}', '--dir', directory],
                   check=True, timeout=120)
    report = json.loads((directory / f'{platform}-gate.json').read_text(encoding='utf-8-sig'))
    if platform == 'windows':
        expected = {f'{compiler}-{profile}' for compiler, profile in WINDOWS_PROFILES}
        decision, os_name = 'WINDOWS_PORTABLE_GATE_PASS', 'Windows'
    else:
        expected = {f'{compiler}-{profile}' for compiler, profile in LINUX_PROFILES}
        decision, os_name = 'NATIVE_CI_MATRIX_PASS', 'Linux'
    if (report['source_sha'] != revision or report['run_id'] != run_id
            or report['decision'] != decision or report['platform'] != os_name
            or report['profiles'] != dict.fromkeys(expected, 'PASS')):
        raise RuntimeError('Incomplete native package admission evidence')
    print(f'{platform} qualification {run_id} admitted for {revision}')


if __name__ == '__main__':
    platform, revision, run_id, directory = sys.argv[1:]
    verify(platform, revision, run_id, Path(directory))
