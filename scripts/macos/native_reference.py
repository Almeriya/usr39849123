# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Corroborate both Mac architectures against independently admitted donor records."""
import io
import subprocess
import sys
import tarfile
from pathlib import Path
import xml.etree.ElementTree as ET

from policy import require
from source_profile_142 import DONOR_SHA

SOURCE = Path(__file__).resolve().parents[2]
sys.path.append(str(SOURCE/'scripts/ci'))
import current_reference as linux
import windows_current_reference as windows

BASELINE_SHA = DONOR_SHA
TESTS = dict(zip(linux.ALL_TESTS, (8, 22, 30, 6), strict=True))


def stage_authority(source, destination):
    destination.mkdir()
    snapshot = subprocess.check_output(
        ['git','archive','--format=tar',BASELINE_SHA,'Tests','Source'], cwd=source, timeout=60)
    with tarfile.open(fileobj=io.BytesIO(snapshot),mode='r:') as archive:
        archive.extractall(destination,filter='data')
    independent_packages(destination)
    return destination


def independent_packages(source):
    first, second = linux.load_package(source), windows.load_package(source)
    for name,count in TESTS.items():
        left, right = first['tests'][name]['cases'], second['tests'][name]['cases']
        require(len(left)==len(right)==count and set(left)==set(right), 'Wrong released case inventory: '+name)
        require(all(left[case][0]==right[case][0] for case in left), 'Reference sample count mismatch: '+name)
    return first, second


def verify_junit(source, report):
    first, second = independent_packages(source)
    cases = {}
    for item in ET.parse(report).getroot().iter('testcase'):
        name = item.get('name')
        if name in TESTS:
            require(name not in cases and item.get('status')=='run' and
                    all(item.find(tag) is None for tag in ('failure','error','skipped')),
                    'Reference case did not complete: '+name)
            text = ''.join(node.text or '' for node in item.findall('system-out'))
            records = linux.validate_output(name,text,0,source)['records']
            cases[name] = {'cases':len(records), 'matches_released_linux':True,
                           'matches_released_windows': records==second['tests'][name]['cases']}
    require(set(cases)==set(TESTS), 'Missing current native family output')
    return {'scope':'full-native-66','authority_revision':BASELINE_SHA,
            'linux_package_sha256':linux.PACKAGE_SHA256,'windows_package_sha256':windows.PACKAGE_SHA256,
            'family_results':cases}
