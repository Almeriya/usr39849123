# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently inspect current-run evidence; partial modes cannot pass full."""
import json
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from native_reference import BASELINE_SHA, TESTS
from pluginval_evidence import verify_pluginval
from policy import require, digest, owned_path, JUCE_SHA, SDK_SHA, SEAL, PRODUCTION_PARITY

FOCUSED_REGRESSIONS = {
    ('arm64', 'tsan'): {'SwaraXTClassicDcBypassDifferential': 'SwaraXTClassicDcBypassDifferential'},
    ('x86_64', 'Debug'): {'SwaraXTDualSvfGuiTests': 'SwaraXTDualSvfGuiTests'},
    ('x86_64', 'tsan'): {
        'SwaraXTSequencerMidi-post-render': 'SwaraXTSequencerMidiTests',
        'SwaraXTDualSvfDormancyTests': 'SwaraXTDualSvfDormancyTests',
    },
}


def inspect_focused_ctest(path, expected):
    selected = list(ET.parse(path).getroot().iter('testcase'))
    require(len(selected) == len(expected) and {item.get('name') for item in selected} == set(expected)
            and all(item.get('status') == 'run' and all(item.find(tag) is None
                    for tag in ('failure', 'error', 'skipped')) for item in selected),
            'Incomplete focused test execution')


def inspect_ctest(path, expected):
    cases = list(ET.parse(path).getroot().iter('testcase'))
    require(expected > 50 and len(cases) == expected, 'Incomplete native CTest inventory')
    failed = sum(bool(list(c.iter('failure')) or list(c.iter('error'))) for c in cases)
    skipped = sum(bool(list(c.iter('skipped'))) for c in cases)
    require(failed == 0 and skipped == 0, 'Failed or skipped native CTest cases')
    return {'executed_test_count': len(cases), 'failed_test_count': failed, 'skipped_test_count': skipped}


def evaluate(root, args):
    root = Path(root).resolve()
    require(args.mode in ('preflight', 'build', 'focused', 'smoke', 'full'), 'Unknown qualification mode')
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        required_jobs = {'PREFLIGHT': 'success', 'UNIVERSAL': 'skipped', 'SMOKE': 'skipped', 'NATIVE': 'skipped', 'FOCUSED': 'skipped'}
        if args.mode in ('build', 'smoke', 'full'):
            required_jobs['UNIVERSAL'] = 'success'
        if args.mode in ('smoke', 'full'):
            required_jobs['SMOKE'] = 'success'
        if args.mode == 'focused':
            required_jobs['FOCUSED'] = 'success'
        if args.mode == 'full':
            required_jobs['NATIVE'] = 'success'
        for job, expected_status in required_jobs.items():
            require(os.environ.get(job + '_RESULT') == expected_status,
                    'Required job failed, missing, cancelled or skipped: ' + job)
    expected = {('preflight', a, 'Release') for a in ('arm64', 'x86_64')}
    if args.mode in ('build', 'smoke', 'full'):
        expected.add(('universal', 'x86_64', 'Release'))
    if args.mode in ('smoke', 'full'):
        expected |= {('smoke', a, 'Release') for a in ('arm64', 'x86_64')}
    if args.mode == 'full':
        expected |= {('tests', a, p) for a in ('arm64', 'x86_64') for p in ('Release', 'Debug', 'asan-ubsan', 'tsan')}
    if args.mode == 'focused':
        expected |= {('focused', a, 'Release') for a in ('arm64', 'x86_64')}
        expected |= {('focused', a, p) for a, p in FOCUSED_REGRESSIONS}
    authority = None
    if args.mode in ('focused','full'):
        from native_reference import SOURCE, stage_authority
        authority = stage_authority(SOURCE, root.parent / 'released-authority-gate')
    found = {}
    for report_path in sorted(root.rglob('report.json')):
        require(not report_path.is_symlink(), 'Evidence report cannot be linked')
        data = json.loads(report_path.read_text())
        key = (data['stage'], data['architecture'], data['profile'])
        require(key in expected and key not in found, 'Extra or duplicated native report')
        require(data['source_sha'] == args.source_sha and data['base_source_sha'] == args.base_source_sha, 'Report source mismatch')
        require(data['run_id'] == os.environ['GITHUB_RUN_ID'] and data['run_attempt'] == os.environ['GITHUB_RUN_ATTEMPT'], 'Report run/attempt mismatch')
        require(data['repository'] == 'Almeriya/usr39849123' and data['execution_mode'] == args.mode, 'Report repository/mode mismatch')
        require(data['juce_sha'] == JUCE_SHA and data['standalone'] is False, 'Dependency/format mismatch')
        require(data['source_parity']['production_parity'] == PRODUCTION_PARITY and
                data['source_parity']['base_source_sha'] == args.base_source_sha and
                data['source_parity']['checkout_sha'] == args.source_sha, 'Missing product source parity')
        require(data['xcode_version'].startswith('Xcode 16.4\n') and data['compiler_version'] and data['macos_version'].startswith('15.'), 'Unreviewed native toolchain')
        expected_decision = {'preflight': 'PREFLIGHT_PASS', 'universal': 'BUILD_PASS_UNQUALIFIED',
            'focused': 'FOCUSED_NATIVE_REFERENCE_PASS',
            'smoke': 'SMOKE_PASS_NOT_FULLY_QUALIFIED', 'tests': 'NATIVE_PROFILE_PASS_NOT_FULLY_QUALIFIED'}[data['stage']]
        regression = FOCUSED_REGRESSIONS.get(key[1:]) if data['stage'] == 'focused' else None
        if regression:
            expected_decision = 'FOCUSED_REGRESSION_PASS'
        require(data['decision'] == expected_decision, 'Native stage did not pass')
        command_evidence = {c['name']: c for c in data['commands']}
        commands = {name: c['exit_code'] for name, c in command_evidence.items()}
        require(commands.get('ci-harness-regression') == 0, 'Missing harness controls')
        for name, value in data['file_hashes'].items():
            require(digest(owned_path(report_path.parent / name, report_path.parent)) == value, 'Evidence log checksum mismatch')
        if data['stage'] in ('smoke', 'tests'):
            require(data['native_host']['architecture'] == data['architecture'] and
                    data['native_host']['profile'] == data['profile'], 'Incorrect native instrumented host')
            require(data['actual_hosts'] == {'AU': 'PASS', 'VST3': 'PASS'}, 'Actual product hosts incomplete')
            require(data['au_discovery_exact'] is True and data['au_discovery_host'] == 'MATCHING_NATIVE_PROFILE_HOST', 'Missing native AU discovery')
            require((report_path.parent / 'au-cleanup.json').is_file(), 'Missing owned AU cleanup evidence')
            for fmt in ('AU', 'VST3'):
                require(commands.get('actual-' + fmt) == 0, 'Actual host failed')
                text = (report_path.parent / ('actual-' + fmt + '.log')).read_text(errors='replace')
                require('PASS: actual plugin two-instance audio/editor/state/reopen lifecycle' in text and
                        not any(m in text for m in ('FAIL:', 'Sanitizer:', 'runtime error:', 'JUCE Assertion failure', 'Leaked objects detected:')), 'Actual host diagnostic/incomplete evidence')
            cleanups = list(report_path.parent.glob('owned-login-*/cleanup.json'))
            require(bool(cleanups) and all(json.loads(p.read_text())['exit_code'] == 0 for p in cleanups), 'Login worker cleanup incomplete')
        if data['stage'] == 'tests':
            require(data['compile_commands_audit'] == 'PASS' and data['production_compile_commands_count'] > 10,
                    'Missing production/instrumentation audit')
            counts = inspect_ctest(report_path.parent / 'ctest.xml', data['test_count'])
            require(all(data[k] == v for k, v in counts.items()), 'CTest report counts disagree')
            ctest_commands = ('ctest-shard-a', 'ctest-shard-b') if (data['architecture']=='x86_64'
                              and data['profile']=='tsan') else ('ctest',)
            require(all(commands.get(name)==0 for name in (*ctest_commands,'build-native-tests')),
                    'Missing native regression execution')
            if len(ctest_commands)==2:
                from tsan_shards import inspect_shard_junit, select_shards
                inventory = json.loads((report_path.parent/'ctest-inventory.json').read_text())
                for shard, cases in select_shards(inventory,'tsan','x86_64').items():
                    inspect_shard_junit(report_path.parent/('ctest-'+shard+'.xml'),cases)
            if data['profile'] in ('asan-ubsan', 'tsan'):
                require(data['sanitizer_negative_controls'] == 'PASS', 'Sanitizer sensitivity controls missing')
            if data['profile'] == 'Release':
                require(data['actual_universal_candidate_checked'] is True, 'Release must exercise the immutable universal candidate')
                require(commands.get('auval') == 0 and 'AU VALIDATION SUCCEEDED' in (report_path.parent / 'auval.log').read_text(), 'Strict auval did not pass')
                for fmt in ('AU', 'VST3'):
                    tool = data['external_validators'][fmt]
                    require(tool['strictness'] == 10 and tool['repeat'] == 2 and tool['gui_tests'] is True and tool['pluginval_exit_code'] == 0, 'pluginval validation scope changed')
                    require(tool['pluginval_retried'] == ('pluginval-' + fmt + '-retry' in commands)
                            and tool['pluginval_debugger_reproduced'] is False,
                            'Inconsistent pluginval retry or debugger result')
                    require(verify_pluginval(report_path.parent, command_evidence,
                                             data['architecture'], data['profile'], fmt),
                            'pluginval did not complete both GUI-enabled rounds')
                sdk = data['external_validators']['VST3']
                require(sdk['sdk_sha'] == SDK_SHA and sdk['sdk_exit_code'] == 0 and commands.get('validator-selftest') == 0 and commands.get('validator-extensive') == 0, 'Steinberg validator incomplete')
                match = re.search(r'Result: (\d+) tests passed, (\d+) tests failed', (report_path.parent / 'validator-extensive.log').read_text())
                require(match and int(match[1]) >= 100 and int(match[2]) == 0, 'Extensive VST3 results incomplete')
        if regression:
            require(commands.get('build-focused') == 0 and commands.get('ctest-focused') == 0,
                    'Missing focused regression commands')
            inspect_focused_ctest(report_path.parent/'ctest.xml', regression)
            if data['profile'] == 'tsan':
                require(data['sanitizer_negative_controls'] == 'PASS', 'TSan sensitivity control missing')
        elif data['stage'] in ('focused','tests'):
            from native_reference import linux, windows, verify_junit
            evidence = data['audio_reference_provenance']
            require(verify_junit(authority, report_path.parent/'ctest.xml')==evidence,
                    'Native reference evidence differs from the admitted output')
            require(evidence['scope']=='full-native-66' and evidence['authority_revision']==BASELINE_SHA
                    and evidence['linux_package_sha256']==linux.PACKAGE_SHA256
                    and evidence['windows_package_sha256']==windows.PACKAGE_SHA256,
                    'Wrong released reference authority')
            results = evidence['family_results']
            require(set(results)==set(TESTS) and all(results[name]['cases']==count and
                    results[name]['matches_released_linux'] is True for name,count in TESTS.items()),
                    'Incomplete released 66-case audio comparison')
            if data['stage']=='focused':
                inspect_focused_ctest(report_path.parent/'ctest.xml', set(TESTS)|{'SwaraXTFirmwareParameterTests'})
        found[key] = data
    require(set(found) == expected, 'Failed, missing, skipped or cancelled required stage')
    universal = found.get(('universal', 'x86_64', 'Release'))
    if universal:
        require(universal['universal_build']['ci_bundle_signature'] == SEAL, 'Candidate seal status mismatch')
        require(universal['universal_build']['qualification_status'] == 'BUILD_PASS_UNQUALIFIED', 'Candidate cannot claim full qualification')
        require(universal['universal_build']['base_source_sha'] == args.base_source_sha and
                universal['universal_build']['source_sha'] == args.source_sha, 'Universal source provenance mismatch')
        require(set(universal['universal_build']['binaries']) == {'Swara XT.component', 'Swara XT.vst3'}, 'AU/VST3 candidate inventory required')
        for bundle in universal['universal_build']['binaries'].values():
            require(set(bundle['architectures']) == {'arm64', 'x86_64'}, 'Universal slices missing')
        for data in found.values():
            require(data['dependency_overlay'] == universal['dependency_overlay'], 'Dependency overlay differs across jobs')
        for key, data in found.items():
            if data['stage'] in ('smoke', 'tests'):
                require(data['candidate_archive_sha256'] == universal['candidate_archive_sha256'] and
                        data['candidate_manifest_sha256'] == universal['candidate_manifest_sha256'], 'Different candidates across native jobs')
    decision = {'preflight': 'PREFLIGHT_PASS', 'build': 'BUILD_PASS_UNQUALIFIED',
                'focused': 'FOCUSED_NATIVE_REFERENCE_PASS',
                'smoke': 'SMOKE_PASS_NOT_FULLY_QUALIFIED', 'full': 'FULL_NATIVE_QUALIFICATION_PASS'}[args.mode]
    output = {'decision': decision, 'source_sha': args.source_sha, 'base_source_sha': args.base_source_sha,
              'run_id': os.environ['GITHUB_RUN_ID'], 'run_attempt': os.environ['GITHUB_RUN_ATTEMPT'],
              'mode': args.mode, 'required_stages': len(expected), 'formats': ['AU', 'VST3'], 'standalone': False,
              'candidate_archive_sha256': universal['candidate_archive_sha256'] if universal else None,
              'distribution_signing': 'NOT_RUN', 'notarization': 'NOT_RUN', 'distribution_approval': False}
    if args.mode == 'full':
        output['intel_au_pluginval_retried'] = found['tests', 'x86_64', 'Release']['external_validators']['AU']['pluginval_retried']
    (root / 'qualification-gate.json').write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps(output, indent=2))
