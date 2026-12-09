# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare matched synthetic binary32 Test G renders and their evidence."""
import json
import math
from pathlib import Path
import struct
import sys

from capture import ARM64, EXPECTED, fingerprint, quantized, sha256

HOST_RATE = 44100
REGIONS = (('attack', 0, 4410), ('sustain', 4410, 26460), ('release', 26460, 44100))


def load(root, platform, expected):
    folder = root / platform
    metadata = json.loads((folder/'source.json').read_text())
    raw = folder/'test-g.f32le'
    assert metadata['platform'] == platform
    assert metadata['raw_sha256'] == sha256(raw)
    assert metadata['host_rate'] == HOST_RATE and metadata['samples'] == HOST_RATE
    assert metadata['fingerprint'] == fingerprint(raw) == expected
    data = raw.read_bytes()
    return struct.unpack('<44100f', data), struct.unpack('<44100I', data), metadata


def ordered(bits):
    magnitude = bits & 0x7fffffff
    return -magnitude if bits & 0x80000000 else magnitude


def rms(values):
    return math.sqrt(math.fsum(value * value for value in values) / len(values))


def quantiles(values):
    if not values:
        return None
    ordered_values = sorted(values)
    return {f'p{percent}': ordered_values[math.ceil(len(values)*percent/100)-1]
            for percent in (50, 95, 99, 100)}


def compare(reference, observed, begin, end):
    values, bits, _ = reference
    trial, raw, _ = observed
    indices = range(begin, end)
    abs_errors = [abs(trial[i] - values[i]) for i in indices]
    changed = [i for i in indices if bits[i] != raw[i]]
    quantized_changed = [i for i in indices if quantized(values[i]) != quantized(trial[i])]
    relative = [abs(trial[i] - values[i]) / abs(values[i]) for i in indices if values[i] != 0.0]
    ref_rms = rms(values[begin:end])
    error_rms = rms(abs_errors)

    def row(i):
        return {'index': i, 'seconds': i/HOST_RATE, 'reference': values[i], 'actual': trial[i],
                'reference_bits': f'{bits[i]:08x}', 'actual_bits': f'{raw[i]:08x}',
                'quantized_reference': quantized(values[i]), 'quantized_actual': quantized(trial[i]),
                'ulp': abs(ordered(bits[i]) - ordered(raw[i]))}

    return {'interval': [begin, end], 'raw_differences': len(changed),
            'quantized_differences': len(quantized_changed),
            'first_raw_difference': row(changed[0]) if changed else None,
            'first_quantized_difference': row(quantized_changed[0]) if quantized_changed else None,
            'max_absolute_error': max(abs_errors), 'rms_error': error_rms,
            'relative_rms': error_rms/ref_rms if ref_rms else None,
            'max_relative_at_nonzero_reference': max(relative, default=None),
            'reference_zero_nonzero_actual': sum(values[i] == 0.0 and trial[i] != 0.0 for i in indices),
            'ulp_on_differing_samples': quantiles([abs(ordered(bits[i])-ordered(raw[i])) for i in changed]),
            'absolute_error_on_differing_samples': quantiles([abs(trial[i]-values[i]) for i in changed])}


def main():
    root = Path(sys.argv[1])
    linux = load(root, 'linux-x86_64', EXPECTED)
    intel = load(root, 'mac-x86_64', EXPECTED)
    arm = load(root, 'mac-arm64', ARM64)
    assert len({item[2]['fixture_sha256'] for item in (linux, intel, arm)}) == 1
    assert len({item[2]['diagnostic_sha'] for item in (linux, intel, arm)}) == 1
    result = {}
    for label, reference, actual in (('linux_vs_intel', linux, intel), ('linux_vs_arm64', linux, arm),
                                     ('intel_vs_arm64', intel, arm)):
        result[label] = {'full': compare(reference, actual, 0, HOST_RATE),
                         **{region: compare(reference, actual, start, end) for region, start, end in REGIONS}}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
