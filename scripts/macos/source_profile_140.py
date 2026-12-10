# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Admission against the released 1.4.0 tree and the reviewed Apple delta."""
import json
from pathlib import Path
import subprocess

from policy import BASE_SHA, HOST_ARITHMETIC, PRODUCTION_PARITY, digest, git_tree, require

BASE_TREE = '1362ef2ea49c6f6c13877e0f5435ac5ce937c322'
MANIFEST = Path(__file__).with_name('source_profile_140_manifest.json')
SOURCE_EXCEPTIONS = {
    'Source/Tuning/RealFromChars.h',
    'Source/Tuning/TuningTable.cpp',
    'Source/Plugin/SwaraXtParameterLayout.cpp',
    *HOST_ARITHMETIC,
}


def validate_tree(base, actual, manifest):
    require(manifest['base_commit'] == BASE_SHA and manifest['base_tree'] == BASE_TREE,
            'Incorrect released 1.4.0 identity')
    changed = {p for p in base.keys() | actual.keys() if base.get(p) != actual.get(p)}
    require({p for p in changed if p.startswith('Source/')} == SOURCE_EXCEPTIONS,
            'Incorrect Apple production exception inventory')
    reviewed = manifest['reviewed_changes']
    require(changed == reviewed.keys() | {MANIFEST.relative_to(MANIFEST.parents[2]).as_posix()},
            'Unexpected repository delta')
    for path, entries in reviewed.items():
        require([base.get(path), actual.get(path)] == entries, 'Unreviewed blob at ' + path)


def compare_source(source, checkout_sha, base_sha):
    source = Path(source)
    require(base_sha == BASE_SHA, 'Wrong released baseline')
    actual = subprocess.check_output(['git','rev-parse','HEAD'], cwd=source, text=True).strip()
    base_tree = subprocess.check_output(['git','rev-parse',BASE_SHA+'^{tree}'], cwd=source, text=True).strip()
    require(actual == checkout_sha and base_tree == BASE_TREE, 'Wrong checkout or baseline tree')
    require(not subprocess.check_output(['git','status','--porcelain'], cwd=source, text=True).strip(),
            'Dirty source for identity verification')
    base, reviewed = git_tree(source, BASE_SHA), git_tree(source, actual)
    validate_tree(base, reviewed, json.loads(MANIFEST.read_text()))
    require(base['third_party/shruthi-1'] == reviewed['third_party/shruthi-1'],
            'Released Shruthi revision changed')
    return {'base_source_sha': BASE_SHA, 'base_tree': BASE_TREE, 'checkout_sha': actual,
            'source_profile': 'SWARAXT_1_4_0_MAC_SURGICAL', 'production_parity': PRODUCTION_PARITY,
            'host_arithmetic_source_sha256': {path:digest(source/path) for path in HOST_ARITHMETIC},
            'version':'1.4.0'}
