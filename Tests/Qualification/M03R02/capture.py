# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the synthetic raw render against the admitted Test G fingerprint."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import struct
import subprocess
import sys

EXPECTED = 'e2deb3e0b8c44d33'
ARM64 = '095d043fec5eb515'
CASE = 'Test G filter high resonance'
PINS = {
    'third_party/shruthi-1': '56bfe78a27cd7430ab4531439d4efc2834353b17',
    'third_party/shruthi-1/avrlib': 'af7266e5b48ae20c0f83d4352c75c1068545cffc',
    'third_party/shruthi-1/tools': '1c8c71c42a2290975153972de9b66a51f21fd7b0',
}


def command(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True, timeout=120).strip()


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quantized(sample):
    scaled = min(8.0, max(-8.0, sample)) * 8388608.0
    return int(math.copysign(math.floor(abs(scaled) + 0.5), scaled))


def fingerprint(path):
    digest = 1469598103934665603
    samples = struct.unpack('<44100f', path.read_bytes())
    assert all(map(math.isfinite, samples)), 'Nonfinite synthetic render'
    for sample in samples:
        for byte in struct.pack('<i', quantized(sample)):
            digest = ((digest ^ byte) * 1099511628211) & ((1 << 64) - 1)
    return f'{digest:016x}'


def assembly(build, output):
    commands = command('ninja', '-C', build, '-t', 'commands', 'SwaraXTAudioParityTests')
    engine, = [shlex.split(line) for line in commands.splitlines()
               if '/Source/Engine/SwaraXtEngine.cpp' in line and ' -c ' in line]
    original = engine.copy()
    for flag in ('-o', '-MT', '-MF'):
        if flag in engine:
            i = engine.index(flag)
            del engine[i:i + 2]
    for flag in ('-c', '-MMD', '-MD'):
        if flag in engine:
            engine.remove(flag)
    subprocess.run([*engine, '-S', '-o', output], cwd=build, check=True, timeout=180)
    return original, command(engine[0], '--version')


def main():
    root, source, binary = map(Path, sys.argv[1:4])
    exit_code, juce, donor, mode = sys.argv[4:]
    assert mode in ('raw', 'traced')
    suffix = '' if mode == 'raw' else '-traced'
    platform = os.environ['TEST_PLATFORM']
    raw = root / f'evidence/test-g{suffix}.f32le'
    actual = fingerprint(raw)
    expected = ARM64 if platform == 'mac-arm64' else EXPECTED
    assert actual == expected, ('Original failure or reference changed', actual, expected)
    logs = (root / f'replay-{mode}.log').read_text()
    assert re.findall(r'^GOLDEN classic ' + CASE + r' samples=44100 hash=(\w+)$', logs, re.M) == [actual]
    failures = re.findall(r'^FAIL: (.*)$', logs, re.M)
    assert failures == ([CASE] if platform == 'mac-arm64' else []), failures
    assert int(exit_code) == (1 if failures else 0), exit_code
    submodules = (root / 'submodules.txt').read_text().splitlines()
    assert all(row.startswith(' ') for row in submodules)
    assert {row.split()[1]: row.split()[0] for row in submodules} == PINS
    assembly_name = 'firmware-compile.s' if mode == 'raw' else 'firmware-traced.s'
    compile_argv, compiler = assembly(root/'build', root/'evidence'/assembly_name)
    fixture = source/'Tests/AudioRegression/AudioRegressionTestsMain.cpp'
    metadata = {
        'platform': platform,
        'baseline': command('git', 'rev-parse', 'HEAD', cwd=source),
        'baseline_tree': command('git', 'rev-parse', 'HEAD^{tree}', cwd=source),
        'diagnostic_sha': os.environ['GITHUB_SHA'],
        'diagnostic_patch_sha256': hashlib.sha256(
            subprocess.check_output(['git', 'diff', '--cached', '--binary'], cwd=source)
        ).hexdigest(),
        'qualification_donor': donor,
        'fixture_sha256': sha256(fixture),
        'renderer_sha256': sha256(binary),
        'raw_sha256': sha256(raw),
        'fingerprint': actual,
        'pinned_fingerprint': EXPECTED,
        'juce': juce,
        'submodules': PINS,
        'compiler': compiler,
        'compile_argv': compile_argv,
        'os': command('uname','-sr'),
        'host_rate': 44100,
        'release_sample': 26460,
        'samples': 44100,
    }
    (root/f'evidence/source{suffix}.json').write_text(json.dumps(metadata, indent=2)+'\n')
    print(f'{platform} verified {actual}, {raw.stat().st_size} raw bytes')


if __name__ == '__main__':
    main()
