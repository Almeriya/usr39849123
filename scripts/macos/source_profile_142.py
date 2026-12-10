# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the published upstream identity and the reviewed macOS source delta."""
import json
from pathlib import Path
import subprocess
from urllib.request import urlopen

from policy import HOST_ARITHMETIC, JUCE_SHA, PRODUCT_VERSION, digest, git_tree, require
from source_profile_140 import SOURCE_EXCEPTIONS as MAC140_SOURCE_EXCEPTIONS

DONOR_SHA = '3c9300fed91e7fbb50b305d61193d1eb8bb6f0e5'
DONOR_TREE = '3bfffc2acb240c9fe28eb437b171da9ddd4b15ed'
MAC_PORT_SHA = '797c3f77ec90b2790784c2fde19102f37416bf23'
MAC_PORT_TREE = '69dc250d98e07090e2af1ea80dffcbfd54e64617'
UPSTREAM = 'https://github.com/montronedsp/SWARAXT.git'
MANIFEST = Path(__file__).with_name('source_profile_142_manifest.json')
MANIFEST_PATH = 'scripts/macos/source_profile_142_manifest.json'
OTA_SOURCE = 'Source/Engine/Filter/Circuit/Ir3109Pole.h'
SOURCE_EXCEPTIONS = MAC140_SOURCE_EXCEPTIONS | {OTA_SOURCE}
PRODUCTION_PARITY = 'EXACT_PARSER_AND_APPLE_ARM64_ARITHMETIC_EXCEPTIONS'
PARITY_BASELINE_SHA = '104a7b5f10935980be4990bf2b1178ce552fc0c7'
PARITY_BASELINE_TREE = 'debe4a1483a7b244ef5b5d63a2cdd4cc2e514507'
INTEL_FEEDBACK_SOURCE = 'Source/Engine/Filter/Circuit/Ir3109BoardCore.h'
INTEL_FEEDBACK_BLOB = '100644 blob 112f5d85f8401e6c1c3a06ede2c5bd565c11ee23'
INTEL_FEEDBACK_PATHS = {
    INTEL_FEEDBACK_SOURCE,
    'Tests/Filter/Ir3109SolverReference.h',
    'Tests/Filter/ProductionSolverTestsMain.cpp',
    'scripts/macos/source_profile_142.py',
    'scripts/macos/test_source_profile_142.py',
}

SUBMODULE_PINS = {
    'third_party/shruthi-1': '56bfe78a27cd7430ab4531439d4efc2834353b17',
    'third_party/shruthi-1/avrlib': 'af7266e5b48ae20c0f83d4352c75c1068545cffc',
    'third_party/shruthi-1/tools': '1c8c71c42a2290975153972de9b66a51f21fd7b0',
}


def verify_published_donor():
    tag = 'v' + PRODUCT_VERSION
    with urlopen('https://api.github.com/repos/montronedsp/SWARAXT/releases/tags/' + tag,
                 timeout=30) as response:
        release = json.load(response)
    require(release['tag_name'] == tag and release['published_at']
            and release['draft'] is False and release['prerelease'] is False,
            'Canonical upstream release is not published')
    ref = 'refs/tags/' + tag
    output = subprocess.check_output(['git', 'ls-remote', '--exit-code', UPSTREAM, ref, ref + '^{}'],
                                     text=True, timeout=60)
    refs = {name: sha for sha, name in (line.split() for line in output.splitlines())}
    require(ref in refs and refs.get(ref + '^{}', refs[ref]) == DONOR_SHA,
            'Published upstream tag differs from the reviewed donor commit')


def reviewed_intel_feedback(base, actual, manifest):
    profile = manifest.get('intel_feedback_optimization')
    if profile is None:
        return {}
    require(profile['parity_baseline_commit'] == PARITY_BASELINE_SHA
            and profile['parity_baseline_tree'] == PARITY_BASELINE_TREE,
            'Incorrect Intel optimization baseline identity')
    changes = profile['reviewed_changes']
    require(set(changes) == INTEL_FEEDBACK_PATHS, 'Incorrect Intel optimization exception inventory')
    require(changes[INTEL_FEEDBACK_SOURCE]['entries'][1] == INTEL_FEEDBACK_BLOB,
            'Incorrect reviewed Intel arithmetic blob')
    reviewed_parity = manifest['reviewed_changes']
    for path, record in changes.items():
        previous, current = record['entries']
        expected = reviewed_parity[path]['entries'][1] if path in reviewed_parity else base.get(path)
        require(record['reason'].strip() and expected == previous and previous != current
                and current.startswith('100644 blob '), 'Invalid Intel optimization entry: ' + path)
    if all(actual.get(path) == record['entries'][0] for path, record in changes.items()):
        return {}
    require(all(actual.get(path) == record['entries'][1] for path, record in changes.items()),
            'Unreviewed Intel optimization delta')
    return changes


def validate_tree(base, actual, manifest):
    require(manifest['donor_commit'] == DONOR_SHA and manifest['donor_tree'] == DONOR_TREE
            and manifest['qualified_mac_commit'] == MAC_PORT_SHA
            and manifest['qualified_mac_tree'] == MAC_PORT_TREE,
            'Incorrect donor or qualified Mac provenance')
    require(manifest['dependency_pins'] == {'juce': JUCE_SHA, 'submodules': SUBMODULE_PINS},
            'Incorrect reviewed dependency identities')
    optimization = reviewed_intel_feedback(base, actual, manifest)
    if optimization:
        actual = {**actual, **{path: record['entries'][0] for path, record in optimization.items()}}
    changed = {path for path in base.keys() | actual.keys() if base.get(path) != actual.get(path)}
    require({path for path in changed if path.startswith('Source/')} == SOURCE_EXCEPTIONS,
            'Incorrect Apple production exception inventory')
    reviewed = manifest['reviewed_changes']
    require(changed == reviewed.keys() | {MANIFEST_PATH} and MANIFEST_PATH not in reviewed
            and actual[MANIFEST_PATH].startswith('100644 blob '),
            'Unexpected repository delta')
    for path, record in reviewed.items():
        require(record['reason'].strip() and record['entries'] == [base.get(path), actual.get(path)],
                'Unreviewed blob at ' + path)
    for tree in (base, actual):
        require(tree.get('third_party/shruthi-1') == '160000 commit ' + SUBMODULE_PINS['third_party/shruthi-1'],
                'Released Shruthi revision changed')
    return optimization


def verify_submodules(status):
    require(all(line.startswith(' ') for line in status.splitlines()),
            'Source submodule is uninitialized or changed')
    entries = [line.split()[:2] for line in status.splitlines()]
    require(len(entries) == len(SUBMODULE_PINS)
            and {path: sha for sha, path in entries} == SUBMODULE_PINS,
            'Source submodule inventory differs from the reviewed pins')


def compare_source(source, checkout_sha, base_sha):
    source = Path(source)

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=source, text=True, timeout=60).strip()

    require(base_sha == DONOR_SHA, 'Wrong upstream donor')
    actual = git('rev-parse', 'HEAD')
    require(actual == checkout_sha and not git('status', '--porcelain'), 'Wrong or dirty checkout')
    for commit, tree in ((DONOR_SHA, DONOR_TREE), (MAC_PORT_SHA, MAC_PORT_TREE)):
        require(git('rev-parse', commit + '^{tree}') == tree, 'Reviewed provenance tree mismatch')
        subprocess.run(['git', 'merge-base', '--is-ancestor', commit, actual],
                       cwd=source, check=True, timeout=60)
    optimization = validate_tree(git_tree(source, DONOR_SHA), git_tree(source, actual), json.loads(MANIFEST.read_text()))
    if optimization:
        require(git('rev-parse', PARITY_BASELINE_SHA + '^{tree}') == PARITY_BASELINE_TREE,
                'Intel optimization baseline tree mismatch')
        subprocess.run(['git', 'merge-base', '--is-ancestor', PARITY_BASELINE_SHA, actual],
                       cwd=source, check=True, timeout=60)
        baseline = git_tree(source, PARITY_BASELINE_SHA)
        require(all(baseline[path] == record['entries'][0] for path, record in optimization.items()),
                'Intel optimization entries do not match the frozen parity baseline')
    arithmetic_sources = (*HOST_ARITHMETIC, OTA_SOURCE)
    profile_id = 'SWARAXT_1_4_2_MAC_PARITY'
    parity_id = PRODUCTION_PARITY
    if optimization:
        arithmetic_sources += (INTEL_FEEDBACK_SOURCE,)
        profile_id += '_INTEL_ZERO_FEEDBACK'
        parity_id += '_AND_EXACT_INTEL_ZERO_FEEDBACK'

    return {'base_source_sha': DONOR_SHA, 'base_tree': DONOR_TREE, 'checkout_sha': actual,
            'checkout_tree': git('rev-parse', actual + '^{tree}'),
            'qualified_mac_sha': MAC_PORT_SHA, 'qualified_mac_tree': MAC_PORT_TREE,
            'manifest_sha256': digest(MANIFEST), 'source_profile': profile_id,
            'production_parity': parity_id,
            'arithmetic_source_sha256': {path: digest(source / path) for path in arithmetic_sources},
            'version': PRODUCT_VERSION}


if __name__ == '__main__':
    import sys

    verify_published_donor()
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(compare_source(root, sys.argv[1], DONOR_SHA), indent=2))
