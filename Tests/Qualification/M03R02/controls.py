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
FEEDBACK_CANDIDATE = '3e601efd35e65dea4f036201af4220a051e9ddbd'
GROUPS = {
    'board': (CORE, ('float process(float input, int iterations) noexcept',)),
    'coupling': (CORE, ('double previewLow(double x) const noexcept',
                       'double low(double x) noexcept')),
    'ota': (POLE, ('Evaluation evaluateStage(',)),
    'control': (CORE, ('void advanceControlSample() noexcept',)),
}


def insert(original, anchor, change):
    assert original.count(anchor) == 1, anchor
    return original.replace(anchor, change)


def scoped(original, signature):
    index = original.index('{', original.index(signature)) + 1
    return original[:index] + '\n' + PRAGMA + '\n' + original[index:]


def scoped_groups(inputs, names):
    changes = {}
    for name in names:
        path, signatures = GROUPS[name]
        text = changes.get(path, inputs[path])
        for signature in signatures:
            text = scoped(text, signature)
        changes[path] = text
    return changes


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
        if os.environ.get('SWARAXT_R02_FEEDBACK_ONLY') == '1':
            workspace = Path(os.environ['GITHUB_WORKSPACE'])
            feedback = subprocess.check_output(['git','show',f'{FEEDBACK_CANDIDATE}:{CORE}'],
                                               cwd=workspace,text=True,timeout=60)
            replay('feedback', {CORE:feedback})
            outcomes['feedback']['production_candidate'] = FEEDBACK_CANDIDATE
        elif replay('engine', {CM:inputs[CM] + ENGINE_CONTROL}):
            names = tuple(GROUPS)
            for name in ('ota', 'board', 'coupling'):
                if replay(name, scoped_groups(inputs, (name,))):
                    break
            else:
                if replay('circuit', scoped_groups(inputs, names)):
                    for remove in ('control','coupling','ota','board'):
                        remaining = tuple(name for name in names if name != remove)
                        if remaining and replay('plus-'.join(remaining), scoped_groups(inputs, remaining)):
                            names = remaining
    finally:
        (root/'evidence/control-results.json').write_text(json.dumps(outcomes,indent=2)+'\n')


if __name__ == '__main__':
    controls(*map(Path,sys.argv[1:]))
