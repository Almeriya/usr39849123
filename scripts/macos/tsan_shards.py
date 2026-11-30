# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Select and independently verify the two Intel TSan regression shards."""
import xml.etree.ElementTree as ET

from policy import require

SHARD_B = frozenset({
    'SwaraBoardSafetyTests', 'SwaraBoardIntegrationTests', 'SwaraBoardGuiTests',
    'SwaraXTChannelTypeContractTests', 'SwaraXTCutoffParameterTests',
})


def select_shards(inventory, profile, architecture):
    require(profile == 'tsan' and architecture == 'x86_64', 'Sharding requires Intel TSan')
    tests = inventory['tests']
    names = {test['name'] for test in tests}
    require(len(tests) == len(names), 'Duplicate CTest names')
    require(len(names) > 50 and SHARD_B <= names, 'Incomplete mandatory CTest inventory')
    require(not any(prop['name'] == 'DISABLED' and prop['value']
                    for test in tests for prop in test['properties']), 'Disabled CTest case')
    return {'a': names - SHARD_B, 'b': SHARD_B}


def inspect_shard_junit(path, expected):
    cases = list(ET.parse(path).getroot().iter('testcase'))
    require(len(cases) == len(expected) and {case.attrib['name'] for case in cases} == expected,
            'Wrong or duplicate JUnit test names')
    require(all(case.get('status') == 'run' and
                not any(case.find(tag) is not None for tag in ('failure', 'error', 'skipped'))
                for case in cases), 'Failed, skipped or unexecuted shard test')
    return {'executed_test_count': len(cases), 'failed_test_count': 0, 'skipped_test_count': 0}
