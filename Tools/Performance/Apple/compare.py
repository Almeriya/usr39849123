#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run exact wrapped-plugin comparisons before admitting paired timing."""

import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
import platform
import statistics
import struct
import subprocess

SCENES = ('fresh-idle', 'settled-idle', 'zero-resonance', 'moderate-resonance',
          'maximum-resonance', 'self-oscillation', 'driven-bass', 'fast-cutoff-lfo',
          'continuous-cutoff', 'cutoff-envelope', 'release', 'retrigger', 'fx-delay',
          'fx-crush-delay', 'dual-svf')
CONFIGURATIONS = ((48000, 128, 1), (48000, 32, 1), (48000, 256, 8), (96000, 128, 1))
QUALITIES = ('Eco', 'Normal', 'High')
METRICS = ('median_ns', 'p95_ns', 'p99_ns', 'max_ns', 'median_thread_cpu_ns', 'p99_thread_cpu_ns')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def identity(path):
    if path.is_dir():
        path = path / 'Contents/MacOS/Swara XT'
    return {'path': str(path), 'sha256': digest(path),
            'architecture': subprocess.check_output(['lipo', '-archs', path], text=True).strip()}


def command(*args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=30, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def environment():
    return {'architecture': platform.machine(), 'macos': command('sw_vers', '-productVersion'),
            'cpu': command('sysctl', '-n', 'machdep.cpu.brand_string'), 'xcode': command('xcodebuild', '-version'),
            'clang': command('xcrun', 'clang++', '--version'), 'battery': command('pmset', '-g', 'batt'),
            'thermal': command('pmset', '-g', 'therm')}


def cases(pilot):
    if pilot:
        for scene in SCENES:
            yield (scene, 'Normal', *CONFIGURATIONS[0], 'HD')
        for config in CONFIGURATIONS[1:]:
            yield ('maximum-resonance', 'High', *config, 'HD')
        yield ('maximum-resonance', 'Eco', *CONFIGURATIONS[0], 'Original')
        return
    for scene, quality, config in itertools.product(SCENES, QUALITIES, CONFIGURATIONS):
        yield (scene, quality, *config, 'HD')
    for scene, quality, config in itertools.product(SCENES, QUALITIES, CONFIGURATIONS):
        yield (scene, quality, *config, 'Original')


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n')


def execute(args, bundle, case, label, capture, launch):
    scene, quality, rate, frames, instances, renderer = case
    name = '-'.join(map(str, case))
    directory = args.output / label
    directory.mkdir(exist_ok=True)
    prefix = directory / name
    count = args.exact_callbacks if capture else args.timing_callbacks
    argv = [args.host, args.format, bundle, scene, quality, rate, frames, instances, count, prefix]
    if not capture:
        argv.append('--timing-only')
    if renderer == 'Original':
        argv.append('--original')
    logfile = Path(f'{prefix}.log')
    if launch:
        code = launch(argv, logfile)
    else:
        with logfile.open('x') as log:
            code = subprocess.run(list(map(str, argv)), stdout=log, stderr=subprocess.STDOUT, timeout=180, check=False).returncode
    output = logfile.read_text() if logfile.exists() else ''
    if code:
        raise RuntimeError(f'{label}/{name} failed ({code}): {output[-1800:]}')
    metrics = json.loads(output.splitlines()[-1])
    trace = Path(f'{prefix}.csv')
    with trace.open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != count or [int(row['callback']) for row in rows] != list(range(count)):
        raise RuntimeError(f'{label}/{name} has an incomplete callback trace')
    if sum(int(row['deadline_miss']) for row in rows) != metrics['deadline_misses']:
        raise RuntimeError(f'{label}/{name} has inconsistent deadline counts')
    metrics['trace_sha256'] = digest(trace)
    metrics['state_sha256'] = digest(Path(f'{prefix}.state'))
    if capture:
        audio = Path(f'{prefix}.audio.f32le')
        if audio.stat().st_size != count * instances * frames * 2 * 4:
            raise RuntimeError(f'{label}/{name} has an incomplete audio capture')
        metrics['raw_sha256'] = digest(audio)
    return prefix, metrics


def first_difference(left, right):
    with left.open('rb') as a, right.open('rb') as b:
        offset = 0
        while a_data := a.read(65536):
            b_data = b.read(65536)
            if a_data != b_data:
                for index, (x, y) in enumerate(zip(struct.iter_unpack('<I', a_data), struct.iter_unpack('<I', b_data))):
                    if x != y:
                        return {'float_index': offset + index, 'a': f'{x[0]:08x}', 'b': f'{y[0]:08x}'}
                break
            offset += len(a_data) // 4
    return None


def compare(args, prepare=None, launch=None, workloads=None, baseline_control=False):
    args.output.mkdir(parents=True, exist_ok=False)
    workloads = list(cases(args.pilot) if workloads is None else workloads)
    control_bundle = args.a if baseline_control else args.b
    report = {'environment': environment(), 'format': args.format, 'pilot': args.pilot,
              'control_binary': 'A' if baseline_control else 'B',
              'binaries': {label: identity(path) for label, path in
                           [('host', args.host), ('A', args.a), ('B', args.b)]},
              'exactness': [], 'timing': [], 'timing_conditions': [], 'decision': 'INCOMPLETE'}
    for binary in report['binaries'].values():
        if binary['architecture'] != report['environment']['architecture']:
            raise RuntimeError('Expected only the executing native architecture')
    save(args.output / 'comparison.json', report)
    exact = {}
    for label, path in (('A', args.a), ('B', args.b), ('B-control', control_bundle)):
        bundle = prepare(path) if prepare else path
        exact[label] = [execute(args, bundle, case, 'exact-' + label, True, launch) for case in workloads]
    for case, (a_path, a), (b_path, b), (_, control) in zip(workloads, exact['A'], exact['B'], exact['B-control'], strict=True):
        sound_equal = a['raw_sha256'] == b['raw_sha256']
        entry = {'case': case, 'audio_equal': sound_equal, 'state_equal': a['state_sha256'] == b['state_sha256'],
                 'control_equal': all(b[key] == control[key] for key in ('raw_sha256', 'state_sha256')),
                 'a': a, 'b': b, 'control': control}
        if not sound_equal:
            entry['first_difference'] = first_difference(Path(f'{a_path}.audio.f32le'), Path(f'{b_path}.audio.f32le'))
        report['exactness'].append(entry)
    if not all(row['audio_equal'] and row['state_equal'] and row['control_equal'] for row in report['exactness']):
        report['decision'] = 'EXACT_COMPARISON_REJECTED'
        save(args.output / 'comparison.json', report)
        return report
    report['decision'] = 'EXACT_COMPARISON_PASSED'
    save(args.output / 'comparison.json', report)
    if args.rounds == 0:
        return report

    if args.rounds < 0:
        raise ValueError("Round count cannot be negative")
    for trial in range(args.rounds):
        members = [('A', args.a), ('B', args.b), ('control', control_bundle)]
        rotation = trial % len(members)
        members = members[rotation:] + members[:rotation]
        if trial % 2:
            members.reverse()
        by_trial = {}
        print(f'{args.format} timing trial {trial + 1}/{args.rounds}', flush=True)
        for label, path in members:
            bundle = prepare(path) if prepare else path
            start_thermal = command('pmset', '-g', 'therm')
            by_trial[label] = [execute(args, bundle, case, f'time-{trial:02}-{label}', False, launch)[1] for case in workloads]
            report['timing_conditions'].append({'trial': trial, 'label': label, 'thermal_before': start_thermal,
                                                'thermal_after': command('pmset', '-g', 'therm')})
        for case, a, b, control in zip(workloads, by_trial['A'], by_trial['B'], by_trial['control'], strict=True):
            if any(len({result[key] for result in (a, b, control)}) > 1 for key in ('audio_hash', 'state_sha256')):
                raise RuntimeError(f'Deterministic timing replay failed for {case}')
            report['timing'].append({'trial': trial, 'case': case, 'a': a, 'b': b, 'control': control})
        save(args.output / 'comparison.json', report)
    report['timing_summary'] = []
    for case in workloads:
        rows = [row for row in report['timing'] if row['case'] == case]
        deltas = {}
        for metric in METRICS:
            if any(row[label][metric] <= 0 for row in rows for label in ('a', 'b', 'control')):
                continue
            improvement = [100 * (1 - row['b'][metric] / row['a'][metric]) for row in rows]
            anchor = 'a' if baseline_control else 'b'
            control = [100 * (1 - row['control'][metric] / row[anchor][metric]) for row in rows]
            deltas[metric] = {'paired_median_improvement_pct': statistics.median(improvement),
                              'trial_range_pct': [min(improvement), max(improvement)],
                              'control_pct': control}
        report['timing_summary'].append({'case': case, 'metrics': deltas,
            'deadline_misses': {label: [row[label]['deadline_misses'] for row in rows]
                                for label in ('a', 'b', 'control')}})
    report['environment_after'] = environment()
    report['decision'] = 'PAIRED_TIMING_COMPLETE'
    save(args.output / 'comparison.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('format', choices=('VST3', 'AU'))
    for name in ('host', 'a', 'b', 'output'):
        parser.add_argument(name, type=lambda value: Path(value).resolve())
    parser.add_argument('--pilot', action='store_true')
    parser.add_argument('--rounds', type=int, default=5)
    parser.add_argument('--exact-callbacks', type=int, default=80)
    parser.add_argument('--timing-callbacks', type=int, default=400)
    args = parser.parse_args()
    result = compare(args)
    print(f"{args.format}: {result['decision']} ({len(result['exactness'])} exactness workloads)")
    return result['decision'] == 'EXACT_COMPARISON_REJECTED'


if __name__ == '__main__':
    raise SystemExit(main())
