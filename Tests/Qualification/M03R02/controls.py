# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay demonstrated ARM64 arithmetic differences in an owned test build."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

from capture import CASE, EXPECTED, command, fingerprint, sha256

CORE = 'Source/Engine/Filter/Circuit/Ir3109BoardCore.h'
POLE = 'Source/Engine/Filter/Circuit/Ir3109Pole.h'
CM = 'Tests/CMakeLists.txt'
ENGINE_CONTROL = '''
set_source_files_properties("${CMAKE_SOURCE_DIR}/Source/Engine/SwaraXtEngine.cpp"
    PROPERTIES COMPILE_OPTIONS "-ffp-contract=off")
'''
PRAGMA = '#pragma clang fp contract(off)'


def insert(original, anchor, change):
    assert original.count(anchor) == 1, anchor
    return original.replace(anchor, change)


def scoped(original, signature):
    index = original.index('{', original.index(signature)) + 1
    return original[:index] + '\n' + PRAGMA + original[index:]


def board_functions(original):
    for signature in ('float process(float input, int iterations) noexcept',
                      'double previewLow(double x) const noexcept',
                      'void advanceControlSample() noexcept'):
        original = scoped(original, signature)
    return original


def vca_expression(original):
    anchor = '        vcaCv_ += vcaAlpha_ * (vcaTarget_ - vcaCv_);'
    return insert(original, anchor, '        {\n' + PRAGMA + '\n    ' + anchor + '\n        }')


def controls(root, source, binary):
    inputs = {path:(source/path).read_text() for path in (CORE, POLE, CM)}
    original = json.loads((root/'evidence/source.json').read_text())
    assert original['platform'] == 'mac-arm64'
    outcomes = {}

    def replay(name, changes):
        for path, text in inputs.items():
            path = source/path
            desired = changes.get(path.relative_to(source).as_posix(), text)
            if path.read_text() != desired:
                path.write_text(desired)
        build = root/'build'
        output = root/f'control-{name}.log'
        with output.open('w') as stream:
            result = subprocess.run(['cmake','--build',build,'--target','SwaraXTAudioParityTests','--parallel','2'],
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=600)
        if result.returncode:
            print(output.read_text()[-8000:])
            result.check_returncode()
        commands = command('ninja','-C',build,'-t','commands','SwaraXTAudioParityTests')
        argv, = [shlex.split(line) for line in commands.splitlines()
                 if '/Source/Engine/SwaraXtEngine.cpp' in line and ' -c ' in line]
        assert ('-ffp-contract=off' in argv) == (name == 'engine')
        directory = root/'replay'/name
        directory.mkdir()
        audio = root/'evidence'/f'test-g-{name}.f32le'
        run = subprocess.run([binary],cwd=directory,
                             env={**os.environ,'SWARAXT_R02_RAW_FILE':str(audio)},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
        assert run.returncode in (0, 1)
        actual = fingerprint(audio)
        failures = re.findall(r'^FAIL: (.*)$',run.stdout,re.M)
        assert re.findall(r'^GOLDEN classic ' + CASE + r' samples=44100 hash=(\w+)$',run.stdout,re.M)==[actual]
        outcome = {'fingerprint':actual,'raw_sha256':sha256(audio),'binary_sha256':sha256(binary),
                   'source_sha256':{path:sha256(source/path) for path in inputs},'test_failures':failures,
                   'compile_argv':argv,'exit_code':run.returncode,
                   'matches_pinned':actual == EXPECTED,'matches_original_raw':sha256(audio) == original['raw_sha256']}
        outcomes[name] = outcome
        print(f'{name}: {actual}, failures={failures}',flush=True)
        return outcome['matches_pinned'] and not failures and run.returncode==0

    try:
        engine = replay('engine', {CM:inputs[CM] + ENGINE_CONTROL})
        vca = replay('vca', {CORE:vca_expression(inputs[CORE])})
        if not vca:
            control = replay('control', {CORE:scoped(inputs[CORE], 'void advanceControlSample() noexcept')})
            if not control and engine:
                replay('circuit', {CORE:board_functions(inputs[CORE]),
                                   POLE:scoped(inputs[POLE], 'Evaluation evaluateStage(')})
    finally:
        (root/'evidence/control-results.json').write_text(json.dumps(outcomes,indent=2)+'\n')


if __name__ == '__main__':
    controls(*map(Path,sys.argv[1:]))
