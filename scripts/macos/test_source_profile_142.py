# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from policy import git_tree, verify_actual_host_output
from source_profile_142 import (DONOR_SHA, INTEL_FEEDBACK_SOURCE, MANIFEST, MANIFEST_PATH,
                                SUBMODULE_PINS, validate_tree, verify_published_donor, verify_submodules)


class Mac142SourceProfileTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(MANIFEST.read_text())
        self.before = git_tree(Path(__file__).resolve().parents[2], DONOR_SHA)
        self.after = self.before.copy()
        for path, record in self.manifest['reviewed_changes'].items():
            after = record['entries'][1]
            if after is None:
                del self.after[path]
            else:
                self.after[path] = after
        self.after[MANIFEST_PATH] = '100644 blob synthetic-manifest'

    def test_exact_reviewed_inventory(self):
        validate_tree(self.before, self.after, self.manifest)

    def test_production_reference_and_qualification_mutations_are_rejected(self):
        for path in ('Source/Engine/SwaraXtEngine.cpp', 'Source/Engine/SampleRate/PolyphaseFirResampler.h',
                     'Source/Engine/Filter/Circuit/Ir3109Pole.h',
                     'Tests/Parity/SelectedAudioGoldens.h', 'Tests/DspBoard/GuiTests.cpp',
                     'Tests/CMakeLists.txt', 'scripts/macos/gate.py',
                     'third_party/shruthi-1'):
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                validate_tree(self.before, {**self.after, path: '100644 blob substituted'}, self.manifest)

    def test_parity_and_intel_optimization_each_require_their_exact_inventory(self):
        profile = self.manifest['intel_feedback_optimization']
        changes = profile['reviewed_changes']
        optimized = {**self.after, **{path: record['entries'][1] for path, record in changes.items()}}
        self.assertEqual(validate_tree(self.before, self.after, self.manifest), {})
        self.assertEqual(validate_tree(self.before, optimized, self.manifest), changes)
        for path in (*changes, 'Source/Engine/Filter/Circuit/Ir3109Pole.h',
                     'Source/Engine/SampleRate/HostResampler.cpp', 'Tests/Parity/SelectedAudioGoldens.h',
                     'scripts/macos/gate.py'):
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                validate_tree(self.before, {**optimized, path: '100644 blob substituted'}, self.manifest)
        with self.assertRaises(RuntimeError):
            validate_tree(self.before, {**optimized, INTEL_FEEDBACK_SOURCE: self.after[INTEL_FEEDBACK_SOURCE]}, self.manifest)

    def test_intel_optimization_profile_cannot_authorize_another_arithmetic_blob(self):
        manifest = copy.deepcopy(self.manifest)
        changes = manifest['intel_feedback_optimization']['reviewed_changes']
        changes[INTEL_FEEDBACK_SOURCE]['entries'][1] = '100644 blob substituted'
        optimized = {**self.after, **{path: record['entries'][1] for path, record in changes.items()}}
        with self.assertRaisesRegex(RuntimeError, 'Incorrect reviewed Intel arithmetic blob'):
            validate_tree(self.before, optimized, manifest)

    def test_canonical_tag_must_be_published_and_match_the_donor(self):
        tag = 'refs/tags/v1.4.2'
        release = {'tag_name': 'v1.4.2', 'published_at': '2026-01-01T00:00:00Z',
                   'draft': False, 'prerelease': False}
        with patch('source_profile_142.urlopen', return_value=io.StringIO(json.dumps(release))), \
                patch('source_profile_142.subprocess.check_output',
                      return_value=f'{"a" * 40}\t{tag}\n{DONOR_SHA}\t{tag}^{{}}\n'):
            verify_published_donor()
        with patch('source_profile_142.urlopen', return_value=io.StringIO(json.dumps(release))), \
                patch('source_profile_142.subprocess.check_output', return_value=f'{"a" * 40}\t{tag}\n'):
            with self.assertRaisesRegex(RuntimeError, 'differs from the reviewed donor'):
                verify_published_donor()
        release['draft'] = True
        with patch('source_profile_142.urlopen', return_value=io.StringIO(json.dumps(release))):
            with self.assertRaisesRegex(RuntimeError, 'release is not published'):
                verify_published_donor()

    def test_required_nested_dependency_inventory(self):
        status = '\n'.join(f' {sha} {path}' for path, sha in SUBMODULE_PINS.items())
        verify_submodules(status)
        for bad in (status.lstrip(), status.rsplit('\n', 1)[0], status + '\n' + status):
            with self.assertRaises(RuntimeError):
                verify_submodules(bad)

    def test_native_host_evidence_requires_the_exact_latency_contract(self):
        output = ('Variant D latency: 44100 Hz, 16 samples\n'
                  'Variant D latency: 48000 Hz, 18 samples\n'
                  'Variant D latency: 96000 Hz, 35 samples\n'
                  'PASS: actual plugin two-instance audio/editor/state/reopen lifecycle\n')
        verify_actual_host_output(output)
        for bad in (output.replace('35 samples', '36 samples'),
                    output + 'Variant D latency: 48000 Hz, 18 samples\n',
                    output.removeprefix('Variant D latency: 44100 Hz, 16 samples\n')):
            with self.assertRaisesRegex(RuntimeError, 'latency reports'):
                verify_actual_host_output(bad)
