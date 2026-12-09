# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate the first changed event and compare encountered libm operands."""
from collections import Counter, defaultdict
from itertools import zip_longest
import json
from pathlib import Path
import struct
import sys

from capture import sha256

SCHEMA = {
    1: ('firmware', 'cutoff:u resonance:u vca:u samples:u'),
    2: ('nativeInput', 'oscillator:f mixer:f vca:f'),
    3: ('nativeOutput', 'converter:f vca:f queued:f'),
    4: ('hostSrc', 'sample:f'),
    5: ('hostDc', 'sample:f'),
    6: ('control', 'cutoff_before cutoff_alpha cutoff_target cutoff_after '
                   'resonance_before resonance_alpha resonance_target resonance_after '
                   'vca_before vca_alpha vca_target vca_after'),
    7: ('exp2', 'cv chip_cv argument result hz'),
    8: ('tan', 'cutoff clamp rate argument result'),
    9: ('oversample', 'input:f drive:f cutoff resonance:f vca:f board_cv'),
    10: ('boardInput', 'input:f mixer compensation bias'),
    11: ('feedbackArgument', 'output compensation high differential argument'),
    12: ('feedbackTanh', 'output argument result feedback'),
    13: ('solverInput', 'iteration:u estimate input'),
    14: ('solverUpdate', 'iteration:u prior predicted residual estimate'),
    15: ('traversalInput', 'estimate input'),
    16: ('otaTanh', 'diff attenuation argument result equivalent_volts'),
    17: ('otaEvaluation', 'solver:u input state gain shaped_diff v y next output'),
    18: ('otaPreview', 'solver:u integrator buffer'),
    19: ('otaCommit', 'input integrator buffer'),
    20: ('couplingLow', 'input state gain result'),
    21: ('couplingState', 'prior output next'),
    22: ('vcaTanh', 'filtered coupled cv argument result vca'),
    23: ('boardOutput', 'vca iv raw clamped'),
    24: ('allpass', 'section:u input coefficient prior output next'),
}
LIBM_NAMES = {'exp2', 'tan', 'feedbackTanh', 'otaTanh', 'vcaTanh'}


def events(path):
    with path.open('rb') as stream:
        while header := stream.read(12):
            operation, native, count = struct.unpack('<III', header)
            name, fields = SCHEMA[operation]
            assert count == len(fields.split())
            yield operation, native, struct.unpack(f'<{count}Q', stream.read(8*count))


def describe(record):
    if record is None:
        return None
    tag, native, values = record
    stage, fields = SCHEMA[tag]
    decoded = {}
    for spec, raw in zip(fields.split(), values, strict=True):
        name, _, kind = spec.partition(':')
        value = raw
        if kind == 'f':
            value = struct.unpack('<f', struct.pack('<I', raw))[0]
        elif not kind:
            value = struct.unpack('<d', struct.pack('<Q', raw))[0]
        decoded[name] = {'bits': f'{raw:0{8 if kind else 16}x}', 'value': value}
    return {'event': stage, 'native_ordinal': native, 'fields': decoded}


def first_events(expected, actual):
    identical = 0
    stages = {}
    for index, (left, right) in enumerate(zip_longest(events(expected), events(actual))):
        if left == right:
            identical += 1
            continue
        if left is None or right is None or left[:2] != right[:2]:
            return {'matching_events': identical, 'first_layout_change': {
                'event_index': index, 'reference': describe(left), 'actual': describe(right)},
                'first_difference_by_stage': stages}
        name = SCHEMA[left[0]][0]
        if name not in stages:
            fields = SCHEMA[left[0]][1].split()
            stages[name] = {
                'event_index': index, 'reference': describe(left), 'actual': describe(right),
                'differing_fields': [field.partition(':')[0] for field, a, b in zip(fields, left[2], right[2]) if a != b],
            }
    return {'matching_events': identical, 'first_layout_change': None, 'first_difference_by_stage': stages}


def math_calls(path):
    calls = defaultdict(dict)
    duplicates = Counter()
    for row in events(path):
        tag, native, bits = row
        name, fields = SCHEMA[tag]
        if name not in LIBM_NAMES:
            continue
        data = dict(zip(fields.split(), bits, strict=True))
        argument = data['argument']
        previous = calls[name].setdefault(argument, (data['result'], row))
        if previous[0] != data['result']:
            duplicates[name] += 1
    return calls, duplicates


def compare_calls(expected, actual):
    left, ld = math_calls(expected)
    right, rd = math_calls(actual)
    result = {}
    for name in sorted(LIBM_NAMES):
        common = set(left[name]) & set(right[name])
        different = [arg for arg in left[name] if arg in common and left[name][arg][0] != right[name][arg][0]]
        first = None if not different else {
            'reference': describe(left[name][different[0]][1]),
            'actual': describe(right[name][different[0]][1]),
        }
        result[name] = {'common_arguments': len(common), 'different_results': len(different),
                        'ambiguous_results': [ld[name], rd[name]], 'first': first}
    return result


def load(root, name):
    folder = root / name
    plain = folder/'test-g.f32le'
    traced = folder/'test-g-traced.f32le'
    plain_meta = json.loads((folder/'source.json').read_text())
    trace_meta = json.loads((folder/'source-traced.json').read_text())
    assert sha256(plain) == sha256(traced) == plain_meta['raw_sha256'] == trace_meta['raw_sha256']
    assert plain_meta['platform'] == trace_meta['platform'] == name
    assert plain_meta['diagnostic_sha'] == trace_meta['diagnostic_sha']
    return folder/'test-g.stages.le', folder/'test-g.ops.le'


def main():
    root = Path(sys.argv[1])
    linux = load(root, 'linux-x86_64')
    intel = load(root, 'mac-x86_64')
    arm = load(root, 'mac-arm64')
    result = {}
    for name, reference, actual in (('linux_vs_intel', linux, intel), ('linux_vs_arm64', linux, arm),
                                   ('intel_vs_arm64', intel, arm)):
        result[name] = {'chain': first_events(reference[0], actual[0]),
                        'operations': first_events(reference[1], actual[1]),
                        'same_operand_libm': compare_calls(reference[1], actual[1])}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
