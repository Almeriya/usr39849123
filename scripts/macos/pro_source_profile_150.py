# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Admission policy for the reviewed 1.5.0 Pro product tree."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from policy import JUCE_SHA, require, revision

SOURCE = Path(__file__).resolve().parents[2]
VERSION = '1.5.0'
PRODUCT_SHA = '0f7b0708a8d5d21341e6f1a24a58ad879ee57e61'
PRODUCT_TREE = '5b9097c43528b1a49c217a17bdd4b4e3b35e65b9'
REFERENCE_SHA = '5b8339711a1fa7bac019c61d5daba52002c2b18b'
REFERENCE_TREE = 'be38d888dc6ca684be4e69217b38bdfc89ca08ea'
SHRUTHI_SHA = '56bfe78a27cd7430ab4531439d4efc2834353b17'
AVRLIB_SHA = 'af7266e5b48ae20c0f83d4352c75c1068545cffc'
REVIEWED_TEST_BLOBS = {'Tests/GuiSync/DualSvfGuiTestsMain.cpp': 'f5a41468d180e26d1ab751c27b0525ab0a949533'}
QUALIFICATION_PATHS = {
    '.github/workflows/macos-pro-qualification.yml',
    'BUILDING.md',
    'scripts/macos/pro_ci_150.py',
    'scripts/macos/pro_source_profile_150.py',
}


def git(source, *args):
    return subprocess.check_output(['git', '-C', source, *args], text=True, timeout=60).strip()


def admit(source, checkout):
    checkout = revision(checkout)
    require(checkout == git(source, 'rev-parse', 'HEAD'), 'Selected SHA differs from checkout')
    require(not git(source, 'status', '--porcelain'), 'Qualification checkout must be clean')
    for sha, tree in ((PRODUCT_SHA, PRODUCT_TREE), (REFERENCE_SHA, REFERENCE_TREE)):
        require(git(source, 'rev-parse', sha + '^{tree}') == tree, 'Reviewed Pro tree mismatch')
        cmake = git(source, 'show', sha + ':CMakeLists.txt')
        require(re.search(r'^project\(SwaraXT VERSION 1\.5\.0 ', cmake, re.M),
                'Reviewed Pro checkout must declare version 1.5.0')
        require(git(source, 'rev-parse', sha + ':third_party/shruthi-1') == SHRUTHI_SHA,
                'Reviewed Shruthi gitlink mismatch')
    subprocess.run(['git', '-C', source, 'merge-base', '--is-ancestor', REFERENCE_SHA, PRODUCT_SHA],
                   check=True, timeout=60)
    subprocess.run(['git', '-C', source, 'merge-base', '--is-ancestor', PRODUCT_SHA, checkout],
                   check=True, timeout=60)
    paths = git(source, 'diff', '--no-renames', '--name-only', '-z', PRODUCT_SHA, checkout)
    changed = set(filter(None, paths.split('\0')))
    unexpected = changed - QUALIFICATION_PATHS - REVIEWED_TEST_BLOBS.keys()
    require(not unexpected, 'Product tree differs from the reviewed Pro tree: ' + ', '.join(sorted(unexpected)))
    for path in changed & REVIEWED_TEST_BLOBS.keys():
        require(git(source, 'rev-parse', checkout + ':' + path) == REVIEWED_TEST_BLOBS[path],
                'Reviewed Pro regression test differs: ' + path)
    return {'version': VERSION, 'checkout': checkout, 'product': PRODUCT_SHA, 'product_tree': PRODUCT_TREE,
            'reference': REFERENCE_SHA, 'reference_tree': REFERENCE_TREE, 'juce': JUCE_SHA,
            'shruthi': SHRUTHI_SHA, 'avrlib': AVRLIB_SHA}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_sha')
    args = parser.parse_args()
    require(args.source_sha == os.environ.get('GITHUB_SHA', args.source_sha),
            'Selected SHA differs from workflow revision')
    print(json.dumps(admit(SOURCE, args.source_sha), indent=2))
