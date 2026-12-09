#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fail-closed controls for native validation and qualification."""
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ci import Campaign, require_share_test_cache
from gate import FOCUSED_REGRESSIONS, inspect_focused_ctest
from pluginval_evidence import (ABORT_EXIT, EDITOR_FINISH, EDITOR_START, GRAPHICS_ASSERT,
                                intel_au_graphics_abort, verify_pluginval)


class FocusedRegressionTests(unittest.TestCase):
    def test_requires_exact_unskipped_ctest_inventory(self):
        names = list(FOCUSED_REGRESSIONS['x86_64', 'tsan'])
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / 'ctest.xml'
            cases = [f'<testcase name="{name}" status="run"/>' for name in names]
            report.write_text('<testsuite>' + ''.join(cases) + '</testsuite>')
            inspect_focused_ctest(report, names)
            for entries in (cases[:1], cases[:1] * 2, [
                cases[0], f'<testcase name="{names[1]}" status="run"><skipped/></testcase>'
            ]):
                report.write_text('<testsuite>' + ''.join(entries) + '</testsuite>')
                with self.assertRaisesRegex(RuntimeError, 'Incomplete focused test execution'):
                    inspect_focused_ctest(report, names)


class ShareTestCacheTests(unittest.TestCase):
    def test_typed_bool_off_accepts_universal(self):
        cache = ('SWARAXT_SHARE_TEST_JUCE:BOOL=OFF\n'
                 'SWARAXT_SHARE_TEST_PRODUCTION:BOOL=OFF\n')
        self.assertEqual(require_share_test_cache(cache, True), (False, False))

    def test_typed_bool_on_accepts_native(self):
        cache = ('SWARAXT_SHARE_TEST_JUCE:BOOL=ON\n'
                 'SWARAXT_SHARE_TEST_PRODUCTION:BOOL=ON\n')
        self.assertEqual(require_share_test_cache(cache, False), (True, True))

    def test_uninitialized_unused_vars_fail_universal(self):
        # Observed when SWARA_BUILD_TESTS=OFF and -DVAR=OFF is untyped.
        cache = ('SWARAXT_SHARE_TEST_JUCE:UNINITIALIZED=OFF\n'
                 'SWARAXT_SHARE_TEST_PRODUCTION:UNINITIALIZED=OFF\n')
        with self.assertRaisesRegex(RuntimeError, 'must not share test objects'):
            require_share_test_cache(cache, True)

    def test_universal_rejects_sharing_enabled(self):
        cache = ('SWARAXT_SHARE_TEST_JUCE:BOOL=ON\n'
                 'SWARAXT_SHARE_TEST_PRODUCTION:BOOL=ON\n')
        with self.assertRaisesRegex(RuntimeError, 'must not share test objects'):
            require_share_test_cache(cache, True)

    def test_native_rejects_sharing_disabled(self):
        cache = ('SWARAXT_SHARE_TEST_JUCE:BOOL=OFF\n'
                 'SWARAXT_SHARE_TEST_PRODUCTION:BOOL=OFF\n')
        with self.assertRaisesRegex(RuntimeError, 'must share identically configured objects'):
            require_share_test_cache(cache, False)

    def test_configure_passes_typed_bool(self):
        text = Path(__file__).resolve().with_name('ci.py').read_text()
        self.assertIn("'-DSWARAXT_SHARE_TEST_JUCE:BOOL=' + ('OFF' if universal else 'ON')", text)
        self.assertIn(
            "'-DSWARAXT_SHARE_TEST_PRODUCTION:BOOL=' + ('OFF' if universal else 'ON')", text)


class AuDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.campaign = Campaign.__new__(Campaign)
        self.campaign.root = Path(self.directory.name)
        self.campaign.report = {}
        self.campaign.save = lambda: None
        self.host = self.campaign.root / 'instrumented-host'
        self.bundle = self.campaign.root / 'Swara XT.component'
        self.calls = []
        patcher = patch('ci.time.sleep')
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def responses(self, results):
        results = iter(results)

        def run(name, argv, **kwargs):
            self.assertEqual(argv, [self.host, 'AU', self.bundle, '--discover-only'])
            self.assertEqual(kwargs, {'login': True, 'expected': None, 'timeout': 120})
            self.calls.append(name)
            code, text = next(results)
            (self.campaign.root / (name + '.log')).write_text(text)
            return code

        self.campaign.run = run

    def discover(self):
        self.campaign.wait_for_ci_au(self.host, self.bundle)

    def test_pending_then_exact_discovery_uses_matching_host(self):
        self.responses([(2, 'AU_DISCOVERY_PENDING\n'), (0, 'AU_DISCOVERY_EXACT_PASS\n')])
        self.discover()
        self.assertTrue(self.campaign.report['au_discovery_exact'])
        self.assertEqual(len(self.calls), 2)
        self.sleep.assert_called_once_with(2)

    def test_scanner_abort_is_never_treated_as_success(self):
        self.responses([(-6, 'Interceptors are not working.\nAU_DISCOVERY_EXACT_PASS\n')])
        with self.assertRaises(RuntimeError):
            self.discover()
        self.assertNotIn('au_discovery_exact', self.campaign.report)
        self.assertEqual(len(self.calls), 1)

    def test_success_exit_without_exact_identity_evidence_fails(self):
        self.responses([(0, 'aumu SwXT MnTr - MontroneDSP: Swara XT\n')])
        with self.assertRaises(RuntimeError):
            self.discover()

    def test_fatal_host_failure_is_not_retried(self):
        self.responses([(1, 'FAIL: discovered AU has the expected product identity\n')])
        with self.assertRaises(RuntimeError):
            self.discover()
        self.assertEqual(len(self.calls), 1)

    def test_pending_exit_without_pending_evidence_fails(self):
        self.responses([(2, 'FAIL: unknown error\n')])
        with self.assertRaises(RuntimeError):
            self.discover()

    def test_pending_discovery_has_a_finite_deadline(self):
        self.responses([(2, 'AU_DISCOVERY_PENDING\n')] * 16)
        with self.assertRaises(RuntimeError):
            self.discover()
        self.assertEqual(len(self.calls), 16)

    def test_sanitizer_diagnostic_fails_even_with_success_marker(self):
        self.responses([(0, 'WARNING: ThreadSanitizer: data race\nAU_DISCOVERY_EXACT_PASS\n')])
        with self.assertRaises(RuntimeError):
            self.discover()
        self.assertNotIn('au_discovery_exact', self.campaign.report)


class PluginvalPolicyTests(unittest.TestCase):
    def test_pinned_download_retries_transient_errors_and_rejects_bad_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            campaign = Campaign.__new__(Campaign)
            campaign.root = Path(directory)
            campaign.args = SimpleNamespace(arch='x86_64', profile='Release')
            archive = campaign.root / 'pluginval.zip'

            def download(name, argv, **kwargs):
                self.assertEqual(name, 'download-pluginval')
                self.assertEqual(argv[:2], ['/usr/bin/curl', '--disable'])
                self.assertIn('--fail', argv)
                self.assertEqual(argv[argv.index('--retry') + 1], '3')
                self.assertEqual(argv[argv.index('--output') + 1], archive)
                self.assertEqual(argv[-1],
                    'https://github.com/Tracktion/pluginval/releases/download/v1.0.4/pluginval_macOS.zip')
                self.assertEqual(kwargs, {'timeout': 220})
                archive.write_bytes(b'wrong archive contents')

            campaign.run = Mock(side_effect=download)
            with patch('ci.safe_extract_zip') as extract:
                with self.assertRaisesRegex(RuntimeError, 'Pinned pluginval archive checksum mismatch'):
                    campaign.prepare_pluginval()
            extract.assert_not_called()
            campaign.run.assert_called_once()

    def test_full_stress_and_failure_propagation_remain_required(self):
        with tempfile.TemporaryDirectory() as directory:
            campaign = Campaign.__new__(Campaign)
            campaign.root = Path(directory)
            campaign.report = {}
            campaign.args = SimpleNamespace(arch='x86_64', profile='Release')
            pluginval = campaign.root / 'pluginval-tool/pluginval.app/Contents/MacOS/pluginval'
            pluginval.parent.mkdir(parents=True)
            pluginval.touch()
            bundle = campaign.root / 'Swara XT.component'

            def run(name, argv, **kwargs):
                self.assertEqual(name, 'pluginval-AU')
                self.assertEqual(argv[0], pluginval)
                for option, value in (('--strictness-level', '10'), ('--repeat', '2'),
                                      ('--timeout-ms', '120000'), ('--random-seed', '0x53776172')):
                    self.assertEqual(argv[argv.index(option) + 1], value)
                self.assertIn('--randomise', argv)
                self.assertNotIn('--skip-gui-tests', argv)
                self.assertNotIn('--disabled-tests', argv)
                self.assertEqual(argv[-2:], ['--validate', bundle])
                self.assertEqual(kwargs, {'timeout': 1800, 'expected': None, 'login': True})
                return 1  # A validator failure must still fail qualification.

            campaign.run = run
            self.assertEqual(campaign.external_validation(bundle, 'AU'), 1)

    def set_graphics_abort(self, root):
        logfile = root / 'pluginval-AU.log'
        logfile.write_text(f'{EDITOR_START}\n{GRAPHICS_ASSERT}\n{ABORT_EXIT}\n')
        (root / 'pluginval-AU.log.process.json').write_text(json.dumps({
            'success': True, 'original_exit_code': 9, 'timed_out': False, 'cancelled': False,
            'errors': [], 'signals': [], 'remaining': [], 'descendants_before_cleanup': [],
        }))

    def test_only_the_observed_clean_intel_au_abort_can_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.set_graphics_abort(root)
            self.assertTrue(intel_au_graphics_abort(root, 9, 'x86_64', 'Release', 'AU'))
            for arguments in ((1, 'x86_64', 'Release', 'AU'), (9, 'arm64', 'Release', 'AU'),
                              (9, 'x86_64', 'Debug', 'AU'), (9, 'x86_64', 'Release', 'VST3')):
                self.assertFalse(intel_au_graphics_abort(root, *arguments))
            logfile = root / 'pluginval-AU.log'
            original = logfile.read_text()
            for invalid in (original.replace(EDITOR_START, 'Starting tests in: pluginval / Open editor...'),
                            original.replace(GRAPHICS_ASSERT, 'Assertion failed: other'),
                            '!!! Test 4 failed\n' + original):
                logfile.write_text(invalid)
                self.assertFalse(intel_au_graphics_abort(root, 9, 'x86_64', 'Release', 'AU'))
            logfile.write_text(original)
            process = root / 'pluginval-AU.log.process.json'
            cleanup = json.loads(process.read_text())
            for key, value in (('timed_out', True), ('cancelled', True), ('signals', ['SIGTERM']),
                               ('descendants_before_cleanup', [1])):
                process.write_text(json.dumps({**cleanup, key: value}))
                self.assertFalse(intel_au_graphics_abort(root, 9, 'x86_64', 'Release', 'AU'))

    def test_retry_preserves_arguments_and_only_complete_normal_run_can_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            campaign = Campaign.__new__(Campaign)
            campaign.root = Path(directory)
            campaign.report = {'commands': []}
            campaign.args = SimpleNamespace(arch='x86_64', profile='Release')
            root = campaign.root
            pluginval = root / 'pluginval-tool/pluginval.app/Contents/MacOS/pluginval'
            pluginval.parent.mkdir(parents=True)
            pluginval.touch()
            gui_round = f'{EDITOR_START}\n{EDITOR_FINISH}\n'

            def run(name, argv, **kwargs):
                if name == 'pluginval-AU':
                    self.set_graphics_abort(root)
                    code = 9
                elif name == 'pluginval-AU-retry':
                    (root / (name + '.log')).write_text(gui_round * 2 + 'SUCCESS\n')
                    code = 0
                else:
                    self.assertEqual(name, 'pluginval-AU-backtrace')
                    self.assertIn('thread backtrace all', argv)
                    self.assertTrue(kwargs['login'])
                    (root / (name + '.log')).write_text('Debugger replay completed\n')
                    code = 0
                campaign.report['commands'].append({'name': name, 'argv': list(map(str, argv)),
                                                     'exit_code': code})
                return code

            campaign.run = run
            self.assertEqual(campaign.external_validation(root / 'Swara XT.component', 'AU'), 0)
            commands = {c['name']: c for c in campaign.report['commands']}
            self.assertEqual(list(commands), ['pluginval-AU', 'pluginval-AU-retry', 'pluginval-AU-backtrace'])
            self.assertTrue(verify_pluginval(root, commands, 'x86_64', 'Release', 'AU'))
            retry = root / 'pluginval-AU-retry.log'
            retry.write_text(gui_round + 'SUCCESS\n')
            self.assertFalse(verify_pluginval(root, commands, 'x86_64', 'Release', 'AU'))
            retry.write_text(gui_round * 2 + 'SUCCESS\n')
            commands['pluginval-AU-retry']['exit_code'] = 9
            self.assertFalse(verify_pluginval(root, commands, 'x86_64', 'Release', 'AU'))
            commands['pluginval-AU-retry']['exit_code'] = 0
            trace = root / 'pluginval-AU-backtrace.log'
            trace.write_text('thread #1, stop reason = breakpoint 1.1\n')
            self.assertFalse(verify_pluginval(root, commands, 'x86_64', 'Release', 'AU'))
            commands['pluginval-AU-retry']['argv'].append('--skip-gui-tests')
            with self.assertRaisesRegex(RuntimeError, 'changed validation arguments'):
                verify_pluginval(root, commands, 'x86_64', 'Release', 'AU')


class QualificationOrchestrationTests(unittest.TestCase):
    def test_release_keeps_regression_evidence_but_fails_on_validator_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            host = build / 'Tests/Apple/SwaraXTApplePluginHost_artefacts/Release/SwaraXTApplePluginHost'
            host.parent.mkdir(parents=True)
            host.touch()
            bundles = [build / 'Swara XT.component', build / 'Swara XT.vst3']
            campaign = Campaign.__new__(Campaign)
            campaign.args = SimpleNamespace(task='tests', profile='Release')
            campaign.root = build
            campaign.report = {}
            campaign.prepare = Mock(return_value=build / 'JUCE')
            campaign.prepare_pluginval = Mock()
            campaign.configure = Mock(return_value=(build, 'Release'))
            campaign.bundles = Mock(return_value=bundles)
            campaign.verified_candidate = Mock(return_value=bundles)
            campaign.seal_ci_bundles = Mock()
            campaign.verify_native_host = Mock()
            campaign.register_ci_au = Mock()
            # The full host path must reach VST3 validation and both lifecycles
            # even when strict AU pluginval returns its observed abort exit.
            campaign.external_validation = Mock(side_effect=[9, 0])
            campaign.regressions = Mock()

            def run(name, argv, **kwargs):
                if name in ('actual-AU', 'actual-VST3'):
                    (build / (name + '.log')).write_text(
                        'Variant D latency: 44100 Hz, 16 samples\n'
                        'Variant D latency: 48000 Hz, 18 samples\n'
                        'Variant D latency: 96000 Hz, 35 samples\n'
                        'PASS: actual plugin two-instance audio/editor/state/reopen lifecycle\n')
                return 0

            campaign.run = Mock(side_effect=run)
            campaign.finish_evidence = Mock()
            calls = Mock()
            calls.attach_mock(campaign.prepare_pluginval, 'prepare_pluginval')
            calls.attach_mock(campaign.configure, 'configure')
            calls.attach_mock(campaign.regressions, 'regressions')
            calls.attach_mock(campaign.finish_evidence, 'finish_evidence')
            with patch('infrastructure.cleanup_au') as cleanup, patch('ci.subprocess.check_output', return_value=''):
                with self.assertRaisesRegex(RuntimeError, 'Mandatory native validation failed'):
                    campaign.execute()
            cleanup.assert_called_once_with(build, campaign.run)
            self.assertEqual([call.args[-1] for call in campaign.external_validation.call_args_list], ['AU', 'VST3'])
            self.assertEqual(campaign.report['actual_hosts'], {'AU': 'PASS', 'VST3': 'PASS'})
            self.assertEqual([call[0] for call in calls.mock_calls],
                             ['prepare_pluginval', 'configure', 'regressions', 'finish_evidence'])
            self.assertEqual(campaign.report['native_validation'], 'FAIL')
            self.assertEqual(campaign.report['decision'], 'QUALIFICATION_FAILED')


def load_tests(loader, tests, pattern):
    import test_processes
    tests.addTests(loader.loadTestsFromModule(test_processes))
    import test_source_profile_140
    tests.addTests(loader.loadTestsFromModule(test_source_profile_140))
    import test_source_profile_142
    tests.addTests(loader.loadTestsFromModule(test_source_profile_142))
    import test_package_release_candidate
    tests.addTests(loader.loadTestsFromModule(test_package_release_candidate))
    return tests


if __name__ == '__main__':
    unittest.main(verbosity=2)
