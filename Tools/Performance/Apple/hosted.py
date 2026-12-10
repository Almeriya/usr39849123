#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the research comparison on one reviewed native macOS runner."""

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

from compare import compare, digest, environment, save

TOOLS = Path(__file__).resolve().parent
CHECKOUT = TOOLS.parents[2]
sys.path.insert(0, str(CHECKOUT / 'scripts/macos'))
from dependency_overlay import apply as apply_overlay
from infrastructure import AU_PATH, PublicInfrastructure, cleanup_au
from login_context import run_login
from native_reference import TESTS, stage_authority, verify_junit
from policy import hosted_root, require

BASELINE = '104a7b5f10935980be4990bf2b1178ce552fc0c7'
BASELINE_TREE = 'debe4a1483a7b244ef5b5d63a2cdd4cc2e514507'
HISTORICAL = '54ff824c1c0953901c3466b7159bae5fd3b6a22e'
HISTORICAL_TREE = 'a4bc1bb803599a9b75e8e29ab685cc7a17b27a5d'
JUCE_SHA = 'e18f7f506c0b96f2c738a0bcd7fe6467a5005ad8'
BOARD = 'Source/Engine/Filter/Circuit/Ir3109BoardCore.h'
POLE = 'Source/Engine/Filter/Circuit/Ir3109Pole.h'
TEST_PATTERN = '^(' + '|'.join((*TESTS, 'SwaraXTIR3109SolverTests')) + ')$'


def run(argv, *, cwd=CHECKOUT, output=None, timeout=300, check=True):
    argv = list(map(str, argv))
    if output is None:
        return subprocess.run(argv, cwd=cwd, check=check, timeout=timeout, text=True, capture_output=True)
    with output.open('wb') as stream:
        return subprocess.run(argv, cwd=cwd, check=check, timeout=timeout, stdout=stream, stderr=subprocess.STDOUT)


def git(*args, cwd=CHECKOUT):
    return run(['git', *args], cwd=cwd).stdout.strip()


def verify_baseline(source):
    require(git('rev-parse', 'HEAD', cwd=source) == BASELINE, 'Unexpected parity baseline revision')
    require(git('rev-parse', 'HEAD^{tree}', cwd=source) == BASELINE_TREE, 'Unexpected parity baseline tree')
    require(not git('status', '--porcelain', cwd=source), 'Reviewed baseline must be clean')


def source_pair(root):
    result = {}
    for config in ('A', 'B'):
        source = root / f'source-{config}'
        git('worktree', 'add', '--detach', source, BASELINE)
        git('-c', 'url.https://github.com/.insteadOf=git://github.com/', 'submodule', 'update', '--init', '--recursive', cwd=source)
        verify_baseline(source)
        result[config] = source
    source = result['A']
    git('restore', f'--source={HISTORICAL}', '--', BOARD, POLE, cwd=source)
    pole = source / POLE
    anchor = '    Evaluation evaluateFromState(double inputVolts, double state) const noexcept\n    {\n'
    guard = ('#if defined(__APPLE__) && defined(__clang__) && defined(__arm64__)\n'
             '        // Keep the two TPT integrator updates rounded at each operation.\n'
             '#pragma clang fp contract(off)\n#endif\n')
    original = pole.read_text()
    require(original.count(anchor) == 1, 'Historical OTA guard anchor changed')
    pole.write_text(original.replace(anchor, anchor + guard))
    require(set(git('diff', '--name-only', cwd=source).splitlines()) == {BOARD, POLE}, 'Unexpected A source delta')
    git('add', '--', BOARD, POLE, cwd=source)
    require(git('write-tree', cwd=source) == HISTORICAL_TREE, 'Reconstructed A tree mismatch')
    (root / 'raw/comparison-a.patch').write_text(git('diff', '--cached', cwd=source) + '\n')
    return result


def configure_build(source, build, juce, arch, raw, product_only=False):
    configure = ['-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
                 f'-DCMAKE_OSX_ARCHITECTURES={arch}', '-DCMAKE_OSX_DEPLOYMENT_TARGET=11.0',
                 f'-DSWARAXT_JUCE_DIR={juce}']
    if source != TOOLS:
        configure += ['-DSWARA_BUILD_STANDALONE=OFF', '-DSWARA_BUILD_SKIN_EDITOR=OFF',
                      '-DSWARA_RATE_RESEARCH_VARIANT=D', '-DSWARA_HD_RESEARCH_PLUGIN=OFF',
                      '-DSWARA_HOST_GROOVE_RESEARCH_PLUGIN=OFF', '-DSWARA_LIFECYCLE_RESEARCH_PLUGIN=OFF',
                      f'-DSWARA_BUILD_TESTS={"OFF" if product_only else "ON"}',
                      f'-DSWARAXT_SHARE_TEST_JUCE:BOOL={"OFF" if product_only else "ON"}',
                      f'-DSWARAXT_SHARE_TEST_PRODUCTION:BOOL={"OFF" if product_only else "ON"}']
    run(['cmake', '-S', source, '-B', build, '-G', 'Ninja', *configure], output=raw / f'{build.name}-configure.log')
    targets = ('SwaraXT_AU', 'SwaraXT_VST3', 'SwaraXTApplePluginHost', *TESTS, 'SwaraXTIR3109SolverTests')
    argv = ['cmake', '--build', build, '--parallel', '3']
    if source != TOOLS:
        argv += ['--target', *(targets[:2] if product_only else targets)]
    run(argv, output=raw / f'{build.name}-build.log', timeout=2200)
    shutil.copyfile(build / 'compile_commands.json', raw / f'{build.name}-compile-commands.json')
    if source != TOOLS:
        run(['ninja', '-C', build, '-t', 'commands', 'SwaraXT_AU', 'SwaraXT_VST3'],
            output=raw / f'{build.name}-compile-and-link.txt')


def verify_profile(arch, ref_scope='classic-apple-perf-r01'):
    head = os.environ['GITHUB_SHA']
    require(os.environ['GITHUB_REF'] == f'refs/heads/ci/{ref_scope}/{head}', 'Expected reviewed exact research ref')
    require(git('rev-parse', 'HEAD') == head and not git('status', '--porcelain'), 'Research checkout mismatch')
    require(git('merge-base', BASELINE, head) == BASELINE, 'Research tooling must start from the qualified baseline')
    changed = git('diff', '--name-only', BASELINE, head).splitlines()
    require(changed and all(path.startswith('Tools/Performance/Apple/') or
                            path == '.github/workflows/macos-classic-apple-perf-r01.yml' for path in changed),
            'Unexpected research delta outside the isolated benchmark and workflow')
    host = environment()
    require(sys.platform == 'darwin' and host['architecture'] == arch and host['macos'].startswith('15.')
            and host['xcode'].startswith('Xcode 16.4\n'), 'Reviewed native macOS and Xcode 16.4 required')
    require(run(['cmake', '--version']).stdout.splitlines()[0] == 'cmake version 3.31.6', 'Unexpected CMake')
    require(run(['ninja', '--version']).stdout.strip() == '1.11.1.git.kitware.jobserver-1', 'Unexpected Ninja')
    return {'environment': host, 'research_revision': head, 'baseline_revision': BASELINE,
            'baseline_tree': BASELINE_TREE, 'historical_tree': HISTORICAL_TREE, 'juce': JUCE_SHA,
            'run_id': os.environ['GITHUB_RUN_ID'], 'run_attempt': os.environ['GITHUB_RUN_ATTEMPT']}


class ManagedAU(PublicInfrastructure):
    def __init__(self, root):
        self.root = root
        self.report = {'run_id': os.environ['GITHUB_RUN_ID'], 'run_attempt': os.environ['GITHUB_RUN_ATTEMPT']}
        self.current = None
        self.counter = 0

    def run(self, name, argv, expected=0):
        result = run(argv, output=self.root / f'operation-{self.counter:04}-{name}.log', check=False)
        self.counter += 1
        require(expected is None or result.returncode == expected, 'Runner-owned AU operation failed: ' + name)
        return result.returncode

    def wait_for_ci_au(self, host, installed):
        for attempt in range(16):
            logfile = self.root / f'discover-{self.counter:04}-{attempt:02}.log'
            code = run_login([host, 'AU', installed, '--discover-only'], logfile, self.root, 120, os.environ)
            if code == 0 and 'AU_DISCOVERY_EXACT_PASS' in logfile.read_text().splitlines():
                return
            require(code == 2, 'Runner-owned AU discovery failed')
            time.sleep(2)
        raise RuntimeError('Runner-owned AU unavailable after discovery retries')

    def select(self, bundle, host):
        if self.current != bundle:
            cleanup_au(self.root, self.run)
            self.register_owned_au(bundle, host)
            self.current = bundle
        return AU_PATH

    def launch(self, argv, logfile):
        intermediate = self.root / f'callback-{self.counter:04}.log'
        self.counter += 1
        code = run_login(argv, intermediate, self.root, 180, os.environ)
        if intermediate.exists():
            shutil.copyfile(intermediate, logfile)
        return code


def profile(host, bundle, raw):
    binary = bundle / 'Contents/MacOS/Swara XT'
    run(['otool', '-tvV', binary], output=raw / 'baseline-vst3-assembly.txt')
    run(['nm', '-nm', binary], output=raw / 'baseline-vst3-symbols.txt')
    for name, scene, rate, frames, count in (('classic', 'maximum-resonance', 48000, 256, 8),
            ('fractional', 'continuous-cutoff', 96000, 128, 8), ('control', 'dual-svf', 48000, 256, 8)):
        prefix = raw / f'profile-{name}'
        argv = [host, 'VST3', bundle, scene, 'High', rate, frames, count, 3500, prefix, '--timing-only']
        with Path(f'{prefix}.log').open('wb') as log:
            child = subprocess.Popen(list(map(str, argv)), stdout=log, stderr=subprocess.STDOUT)
            try:
                time.sleep(2)
                sampled = run(['/usr/bin/sample', child.pid, 2, 1, '-file', f'{prefix}.sample.txt'],
                              output=Path(f'{prefix}.sampler.log'), timeout=20, check=False)
                code = child.wait(timeout=180)
                require(code == 0, 'Uninstrumented runtime profile workload failed: ' + name)
                (Path(f'{prefix}.sampler-status.json')).write_text(json.dumps({'exit_code': sampled.returncode}) + '\n')
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=10)


def campaign(root, arch):
    raw = root / 'raw'
    raw.mkdir()
    receipt = verify_profile(arch)
    save(raw / 'provenance.json', receipt)
    source = source_pair(root)
    juce = root / 'JUCE'
    run(['git', 'clone', '--filter=blob:none', '--no-checkout', 'https://github.com/juce-framework/JUCE.git', juce],
        output=raw / 'juce-clone.log')
    git('checkout', '--detach', JUCE_SHA, cwd=juce)
    require(git('rev-parse', 'HEAD', cwd=juce) == JUCE_SHA, 'Unexpected JUCE revision')
    receipt['dependency_overlay'] = apply_overlay(juce, root)
    authority = stage_authority(source['B'], root / 'authority')
    runtime = root / 'apple-libm-contract'
    run(['xcrun', 'clang++', '-std=c++17', '-O3', '-arch', arch, '-mmacosx-version-min=11.0',
         TOOLS / 'LibmContract.cpp', '-o', runtime])
    run([runtime], output=raw / 'libm-contract.csv')
    binaries = {}
    for config, tree in source.items():
        print(f'{arch} compiling comparison {config}', flush=True)
        build = root / f'build-{config}'
        configure_build(tree, build, juce, arch, raw)
        ct_report = raw / f'{config}-exactness.xml'
        run(['ctest', '--test-dir', build, '-R', TEST_PATTERN, '--output-on-failure', '--no-tests=error',
             '--test-output-size-passed', '16777216', '--test-output-size-failed', '16777216',
             '--output-junit', ct_report], output=raw / f'{config}-exactness.log', timeout=900)
        reference = verify_junit(authority, ct_report)
        save(raw / f'{config}-reference.json', reference)
        require(all(row['matches_released_windows'] and row['matches_released_linux'] for row in reference['family_results'].values()),
                'Reference authority divergence')
        replay = root / f'board-{config}'
        run(['xcrun', 'clang++', '-std=c++17', '-O3', '-arch', arch, '-mmacosx-version-min=11.0',
             '-DSWARAXT_ENABLE_IR3109_SOLVER_TESTS=1', '-DSWARAXT_IR3109_SOLVER_TRACE=1', '-I', build / 'generated',
             '-I', tree / 'Source', '-I', tree / 'Tests/Filter', TOOLS / 'BoardReplay.cpp', '-o', replay])
        with (raw / f'board-{config}.bin').open('wb') as stream:
            subprocess.run([replay], stdout=stream, check=True, timeout=180)
        product = build / 'SwaraXT_artefacts/Release'
        binaries[config] = {'AU': product / 'AU/Swara XT.component', 'VST3': product / 'VST3/Swara XT.vst3'}
        for bundle in binaries[config].values():
            run(['codesign', '--force', '--sign', '-', '--timestamp=none', bundle])
            run(['codesign', '--verify', '--deep', '--strict', bundle])
    receipt['board_replay'] = {config: digest(raw / f'board-{config}.bin') for config in source}
    receipt['board_exact'] = len(set(receipt['board_replay'].values())) == 1
    save(raw / 'provenance.json', receipt)
    require(receipt['board_exact'], 'Independent circuit replay first divergence requires diagnosis')
    build_host = root / 'build-host'
    configure_build(TOOLS, build_host, juce, arch, raw)
    host = build_host / 'SwaraXTAppleCallbackBench_artefacts/Release/SwaraXTAppleCallbackBench'
    discovery = root / 'build-B/Tests/Apple/SwaraXTApplePluginHost_artefacts/Release/SwaraXTApplePluginHost'
    au_root = root / 'au-runner'
    au_root.mkdir()
    managed = ManagedAU(au_root)
    try:
        for format in ('VST3', 'AU'):
            args = argparse.Namespace(format=format, a=binaries['A'][format], b=binaries['B'][format], host=host,
                                      output=raw / format, pilot=True, exact_callbacks=80, timing_callbacks=600, rounds=5)
            try:
                result = compare(args, prepare=(lambda path: managed.select(path, discovery)) if format == 'AU' else None,
                                 launch=managed.launch if format == 'AU' else None)
                receipt[format] = {'decision': result['decision'], 'exact_cases': len(result['exactness'])}
            except (RuntimeError, subprocess.SubprocessError) as failure:
                receipt[format] = {'decision': 'HARNESS_OR_EXECUTION_FAILED', 'error': str(failure)}
                print(f'{format} research failure retained in encrypted evidence', flush=True)
            save(raw / 'provenance.json', receipt)
        profile(host, binaries['B']['VST3'], raw)
        return 0 if all(receipt[format]['decision'] == 'PAIRED_TIMING_COMPLETE' for format in ('VST3', 'AU')) else 1
    finally:
        cleanup_au(au_root, managed.run)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arch', choices=('arm64', 'x86_64'))
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    root = hosted_root(args.root, CHECKOUT)
    root.mkdir(exist_ok=False)
    raise SystemExit(campaign(root, args.arch))
