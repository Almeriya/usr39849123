#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the exact guarded candidate and baseline in hosted Intel AU and VST3."""

import argparse
from pathlib import Path
import sys

from hosted import (BASELINE, BASELINE_TREE, CHECKOUT, JUCE_SHA, ManagedAU, TOOLS, apply_overlay,
                    cleanup_au, compare, configure_build, git, hosted_root, require, run, save, verify_profile)

CANDIDATE = 'ac2660b8ec197345ed7d89924e98328b1f6635e4'
CANDIDATE_TREE = 'c97db7e33eb9212400fa1d40d520b0d104bf6735'
WORKLOADS = [
    ('zero-resonance', 'Eco', 48000, 32, 1, 'HD'), ('zero-resonance', 'Normal', 48000, 128, 1, 'HD'),
    ('zero-resonance', 'High', 96000, 128, 1, 'HD'), ('zero-resonance', 'Normal', 48000, 256, 8, 'HD'),
    ('zero-resonance', 'Normal', 48000, 128, 1, 'Original'),
    ('moderate-resonance', 'Normal', 48000, 128, 1, 'HD'),
    ('maximum-resonance', 'High', 96000, 128, 1, 'HD'), ('dual-svf', 'Normal', 48000, 128, 1, 'HD'),
    ('feedback-transition', 'Normal', 48000, 128, 1, 'HD'), ('quality-transition', 'Normal', 48000, 128, 1, 'HD'),
]


def main():
    arch = 'x86_64'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    root = hosted_root(parser.parse_args().root, CHECKOUT)
    raw = root / 'raw'
    raw.mkdir(parents=True, exist_ok=False)
    receipt = verify_profile(arch, 'classic-apple-perf-guard')
    receipt['bundle_roles'] = {'A': BASELINE, 'B': CANDIDATE, 'control': BASELINE}
    save(raw / 'provenance.json', receipt)
    juce = root / 'JUCE'
    run(['git', 'clone', '--filter=blob:none', '--no-checkout', 'https://github.com/juce-framework/JUCE.git', juce],
        output=raw / 'juce-clone.log')
    git('checkout', '--detach', JUCE_SHA, cwd=juce)
    require(git('rev-parse', 'HEAD', cwd=juce) == JUCE_SHA, 'Unexpected JUCE revision')
    receipt['dependency_overlay'] = apply_overlay(juce, root)
    products = {}
    for label, sha, tree in (('A', BASELINE, BASELINE_TREE), ('B', CANDIDATE, CANDIDATE_TREE)):
        print(f'Building native product {label} at {sha}', flush=True)
        source = root / f'source-{label}'
        git('worktree', 'add', '--detach', source, sha)
        git('-c', 'url.https://github.com/.insteadOf=git://github.com/', 'submodule', 'update', '--init', '--recursive', cwd=source)
        require(git('rev-parse', 'HEAD^{tree}', cwd=source) == tree and not git('status', '--porcelain', cwd=source),
                'Unexpected source tree for ' + label)
        run([sys.executable, source / 'scripts/macos/source_profile_142.py', sha], cwd=source,
            output=raw / f'{label}-reviewed-source.json')
        build = root / f'build-{label}'
        configure_build(source, build, juce, arch, raw, product_only=True)
        product = build / 'SwaraXT_artefacts/Release'
        products[label] = {'AU': product / 'AU/Swara XT.component', 'VST3': product / 'VST3/Swara XT.vst3'}
        for bundle in products[label].values():
            run(['codesign', '--force', '--sign', '-', '--timestamp=none', bundle])
            run(['codesign', '--verify', '--deep', '--strict', bundle])
    host_build = root / 'build-host'
    configure_build(TOOLS, host_build, juce, arch, raw)
    host = host_build / 'SwaraXTAppleCallbackBench_artefacts/Release/SwaraXTAppleCallbackBench'
    au_root = root / 'au-runner'
    au_root.mkdir()
    managed = ManagedAU(au_root)
    try:
        for fmt in ('VST3', 'AU'):
            args = argparse.Namespace(format=fmt, a=products['A'][fmt], b=products['B'][fmt], host=host,
                                      output=raw / fmt, pilot=True, exact_callbacks=192, timing_callbacks=900, rounds=7)
            result = compare(args, prepare=(lambda path: managed.select(path, host)) if fmt == 'AU' else None,
                             launch=managed.launch if fmt == 'AU' else None, workloads=WORKLOADS, baseline_control=True)
            receipt[fmt] = {'decision': result['decision'], 'exact_cases': len(result['exactness'])}
            save(raw / 'provenance.json', receipt)
        return 0 if all(receipt[fmt]['decision'] == 'PAIRED_TIMING_COMPLETE' for fmt in ('VST3', 'AU')) else 1
    finally:
        cleanup_au(au_root, managed.run)


if __name__ == '__main__':
    raise SystemExit(main())
