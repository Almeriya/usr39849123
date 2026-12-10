# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import unittest

from policy import BASE_SHA, git_tree
from source_profile_140 import MANIFEST, validate_tree


class SourceProfileTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[2]
        self.before = git_tree(self.root, BASE_SHA)
        self.manifest = json.loads(MANIFEST.read_text())
        self.after = self.before.copy()
        for path, (_, after) in self.manifest['reviewed_changes'].items():
            if after is None:
                del self.after[path]
            else:
                self.after[path] = after
        self.after[str(MANIFEST.relative_to(self.root))] = '100644 blob synthetic-manifest'

    def test_exact_approved_inventory(self):
        validate_tree(self.before, self.after, self.manifest)

    def test_rejects_production_and_golden_mutations(self):
        for path in ('Source/Engine/SwaraXtEngine.cpp', 'Source/Tuning/RealFromChars.h',
                     'Tests/Parity/CurrentAudioGoldens.h', 'Tests/Filter/DualSvfV03Goldens.h',
                     'third_party/shruthi-1'):
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                validate_tree(self.before, {**self.after, path: '100644 blob substituted'}, self.manifest)

    def test_rejects_wrong_product_authority(self):
        for key in ('base_commit', 'base_tree'):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, 'released 1.4.0 identity'):
                validate_tree(self.before, self.after, {**self.manifest, key: '0' * 40})


if __name__ == '__main__':
    unittest.main()
