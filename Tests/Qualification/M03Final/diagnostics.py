# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded hosted replay of the two failed full qualification cases."""
from argparse import Namespace
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

SOURCE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(SOURCE / 'scripts/macos'))
from ci import Campaign
from policy import digest, require
from source_profile_142 import DONOR_SHA

BASELINE = '69a5d4f4791a775244494f9376b3d38bc7ba5fab'
WORKFLOW_CASE = 'SwaraXTWorkflowTests'
GUI_CASE = 'SwaraBoardGuiTests'


def inventory(build):
    return json.loads(subprocess.check_output(
        ['ctest', '--test-dir', build, '--show-only=json-v1'], text=True, timeout=60))


def workflow_replay(campaign, case):
    properties = {p['name']: p['value'] for p in case['properties']}
    require(properties['TIMEOUT'] == 300, 'Original WorkflowTests timeout changed')
    log = campaign.root / 'workflow.log'
    begin = time.monotonic()
    sampled = set()
    with log.open('wb') as stream, subprocess.Popen(
        case['command'], cwd=properties['WORKING_DIRECTORY'], env=campaign.env,
        stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
    ) as process:
        try:
            while process.poll() is None:
                elapsed = time.monotonic() - begin
                if elapsed >= 900:
                    raise RuntimeError('Isolated workflow exceeded diagnostic bound of 900 seconds')
                for label, due in (('quiet', elapsed > 70 and time.time() - log.stat().st_mtime > 60),
                                   ('active', elapsed > 120), ('deadline', elapsed > 285)):
                    if due and label not in sampled:
                        sampled.add(label)
                        with (campaign.root / f'workflow-{label}-sample.log').open('w') as traces:
                            subprocess.run(['/bin/ps', '-p', str(process.pid), '-o', 'pid,state,etime,time,%cpu'],
                                           stdout=traces, stderr=subprocess.STDOUT, timeout=5, check=False)
                            traces.flush()
                            subprocess.run(['/usr/bin/sample', str(process.pid), '3', '10'],
                                           stdout=traces, stderr=subprocess.STDOUT, timeout=15, check=False)
                time.sleep(1)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
    observed = log.read_text(errors='replace')
    campaign.report['isolated_workflow'] = {
        'original_ctest_timeout_seconds': properties['TIMEOUT'], 'exit_code': process.returncode,
        'elapsed_seconds': round(time.monotonic() - begin, 3), 'sampled': sorted(sampled),
        'last_trace': observed.splitlines()[-12:],
    }
    campaign.save()
    require(process.returncode == 0 and 'Workflow smoke: PASS (0 failures)' in observed,
            'Isolated workflow failed, see its trace and samples')


def gui_replay(campaign, build, juce):
    code = campaign.run('mixer', ['ctest', '--test-dir', build, '-V', '--no-tests=error',
                        '-R', '^SwaraBoardGuiTests$', '--output-junit', campaign.root / 'gui.xml'],
                        timeout=180, expected=None)
    text = (campaign.root / 'mixer.log').read_text(errors='replace')
    require('MIXER before ' in text and 'MIXER after-sync ' in text, 'Missing Mixer Out payload')
    expected_code = 8 if campaign.args.arch == 'arm64' else 0
    require(code == expected_code, f'Original Mixer Out assertion result changed: {code}')
    if expected_code:
        require('FAIL: Mixer Out writes the original parameter' in text, 'Wrong ARM64 GUI failure')
    probe = campaign.root / 'snap.cpp'
    probe.write_text('#include <juce_core/juce_core.h>\n'
                     'extern "C" float mixer_snap(float x, float lo, float hi, float step) {\n'
                     '    return juce::NormalisableRange<float>{lo, hi, step, 1.0f}.snapToLegalValue(x);\n}\n')
    campaign.run('snap-assembly', ['xcrun', 'clang++', '-std=c++17', '-O3', '-DNDEBUG', '-S',
                 '-DJUCE_GLOBAL_MODULE_SETTINGS_INCLUDED=1', '-I' + str(juce / 'modules'),
                 probe, '-o', campaign.root / 'snap.s'])
    campaign.report['gui_ctest_exit_code'] = code
    campaign.report['mixer_trace'] = [line.split('MIXER ', 1)[1] for line in text.splitlines() if 'MIXER ' in line]
    campaign.save()


def main():
    arch, profile, target = sys.argv[1:]
    sha = os.environ['GITHUB_SHA']
    require(os.environ['GITHUB_REF'] == f'refs/heads/ci/m03-final-diagnostic/{sha}', 'Non-immutable diagnostic ref')
    require(subprocess.check_output(['git', 'rev-parse', 'HEAD^'], text=True).strip() == BASELINE,
            'Unexpected input source for diagnostic replay')
    require(platform.machine() == arch and target in (GUI_CASE, WORKFLOW_CASE), 'Wrong native diagnostic lane')
    campaign = Campaign(Namespace(task='diagnostic', mode='focused', arch=arch, profile=profile, source_sha=sha,
                                 base_source_sha=DONOR_SHA, root=Path(os.environ['RUNNER_TEMP']) / 'm03-final'))
    campaign.report['original_candidate_sha'] = BASELINE
    try:
        juce = campaign.prepare()
        build, _ = campaign.configure(juce)
        campaign.run('build-diagnostic', ['cmake', '--build', build, '--target', target, '--parallel', '2'],
                     timeout=3600)
        listing = inventory(build)
        case, = (case for case in listing['tests'] if case['name'] == target)
        campaign.report['native_case'] = case
        campaign.report['test_binary_sha256'] = digest(case['command'][0])
        if target == GUI_CASE:
            gui_replay(campaign, build, juce)
        else:
            workflow_replay(campaign, case)
        campaign.report['decision'] = 'DIAGNOSTIC_CAPTURED'
    except BaseException as error:
        campaign.report['decision'] = 'DIAGNOSTIC_FAILED'
        campaign.report['failure'] = str(error)
        raise
    finally:
        campaign.save()


if __name__ == '__main__':
    main()
