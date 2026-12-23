# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Native macOS qualification for the reviewed SWARA XT Pro 1.5.0 tree."""
import argparse
from importlib.metadata import version as package_version
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shlex
import shutil
import signal
import subprocess
import tarfile

from ci import Campaign, native_test_binaries, require_share_test_cache
from dependency_overlay import apply as apply_dependency_overlay
from gate import inspect_ctest
from policy import (JUCE_SHA, VST3_CLASSES, digest, files_manifest, owned_path,
                    require)
from pro_source_profile_150 import AVRLIB_SHA, REFERENCE_SHA, SHRUTHI_SHA, SOURCE, VERSION, admit, git

ARCHES = ('arm64', 'x86_64')
UNIVERSAL_BUILDER = 'x86_64'
PROFILES = ('Release', 'Debug', 'asan-ubsan', 'tsan')
FORMATS = {'AU': '.component', 'VST3': '.vst3', 'Standalone': '.app'}
SANITIZER_FLAGS = {
    'asan-ubsan': ['-fsanitize=address,undefined,vptr', '-fno-sanitize-recover=all', '-fno-omit-frame-pointer'],
    'tsan': ['-fsanitize=thread', '-fno-omit-frame-pointer'],
}
GUI_TESTS = {
    'SwaraBoardGuiTests', 'SwaraBoardIntegrationTests', 'SwaraXTDualSvfGuiTests',
    'SwaraXTGuiIndexLayoutTests', 'SwaraXTGuiSyncTests', 'SwaraXTMidiInputTuningTests',
    'SwaraXTPresetStateRestoreTests', 'SwaraXTDesktopFxTests', 'SwaraXTDesktopDelayTests',
    'SwaraXTDesktopCloudsTests', 'SwaraXTDesktopTransitionsTests',
}
CAPTURE_FILES = {f'{mode}-{n}.f32' for mode in ('legacy', 'fine') for n in range(17)}
CAPTURE_FILES.update(f'{mode}-{n}.f32' for mode in ('dry', 'space') for n in (129, 181, 237, 301))
CAPTURE_FILES.update(name + '.f32' for name in ('clouds', 'combined', 'dry-long', 'rapid',
                                               'sequence-dry', 'sequence-space'))


def output(*args):
    return subprocess.check_output(args, text=True, timeout=60).strip()


def verify_bundles(directory, arches):
    inventory = {}
    for fmt, suffix in FORMATS.items():
        bundle = owned_path(directory / fmt / ('Swara XT' + suffix), directory)
        info = plistlib.loads((bundle / 'Contents/Info.plist').read_bytes())
        require(info['CFBundleIdentifier'] == 'com.MontroneDSP.SwaraXT'
                and info['CFBundleExecutable'] == 'Swara XT'
                and info['CFBundlePackageType'] == ('APPL' if fmt == 'Standalone' else 'BNDL'),
                'Unexpected bundle identity: ' + fmt)
        require(info['CFBundleShortVersionString'] == info['CFBundleVersion'] == VERSION,
                'Unexpected bundle version: ' + fmt)
        binary = owned_path(bundle / 'Contents/MacOS/Swara XT', bundle)
        require(set(output('lipo', '-archs', binary).split()) == set(arches),
                'Unexpected bundle architectures: ' + fmt)
        for arch in arches:
            commands = output('otool', '-arch', arch, '-l', binary)
            minimum = re.findall(r'^\s*minos (\d+(?:\.\d+)+)$', commands, re.M) or re.findall(
                r'cmd LC_VERSION_MIN_MACOSX\s+cmdsize \d+\s+version (\d+(?:\.\d+)+)', commands)
            require(minimum in (['11.0'], ['11.0.0']), 'Unexpected deployment target: ' + fmt + ' ' + arch)
        if fmt == 'AU':
            units = info['AudioComponents']
            require(len(units) == 1 and all(units[0].get(key) == value for key, value in {
                'type': 'aumu', 'subtype': 'SwXT', 'manufacturer': 'MnTr', 'version': 0x10500,
            }.items()), 'Unexpected Pro AU identity')
        if fmt == 'VST3':
            module = (bundle / 'Contents/Resources/moduleinfo.json').read_text()
            classes = json.loads(re.sub(r',(?=\s*[}\]])', '', module))['Classes']
            require(len(classes) == len(VST3_CLASSES)
                    and {entry['Category']: entry['CID'] for entry in classes} == VST3_CLASSES
                    and all(entry['Version'] == VERSION for entry in classes), 'Unexpected Pro VST3 identity')
        subprocess.run(['codesign', '--verify', '--deep', '--strict', bundle], check=True, timeout=60)
        inventory[fmt] = files_manifest(bundle)
    return inventory


def compare_captures(reference, candidate):
    for directory in (reference, candidate):
        require({p.name for p in directory.glob('*.f32')} == CAPTURE_FILES, 'Incomplete Pro PCM inventory')
        require(all((directory / name).stat().st_size > 0 for name in CAPTURE_FILES | {'session.bin'}),
                'Empty Pro PCM or session capture')
        for name in ('parameters.tsv', 'states.tsv'):
            rows = (directory / name).read_text().splitlines()
            require([row.split('\t', 1)[0] for row in rows] == list(map(str, range(341))),
                    'Incomplete Pro factory program inventory: ' + name)
        matrix = (directory / 'matrix.csv').read_text().splitlines()
        expected = {f'matrix-{hd}-{filt}-{fx}' for hd in range(2) for filt in range(6) for fx in range(17)}
        require(expected <= {row.split(',')[0] for row in matrix}, 'Incomplete Pro render matrix')
    comparisons = {}
    for name in sorted(CAPTURE_FILES | {'parameters.tsv', 'states.tsv', 'session.bin', 'matrix.csv'}):
        comparisons[name] = {'reference': digest(reference / name), 'candidate': digest(candidate / name)}
    return comparisons


class ProCampaign(Campaign):
    def __init__(self, args):
        args.base_source_sha = REFERENCE_SHA
        args.mode = 'full'
        super().__init__(args)
        self.report.update(standalone=True, version=VERSION)

    def verify_source(self):
        require(platform.system() == 'Darwin' and platform.machine() == self.args.arch,
                'Native macOS architecture required')
        require(self.args.source_sha == os.environ['GITHUB_SHA'], 'Selected SHA differs from workflow revision')
        self.report['source_profile'] = admit(SOURCE, self.args.source_sha)
        self.report['macos_version'] = output('sw_vers', '-productVersion')
        self.report['xcode_version'] = output('xcodebuild', '-version')
        self.report['compiler_version'] = output('xcrun', 'clang++', '--version')
        self.report['sdk_version'] = output('xcrun', '--sdk', 'macosx', '--show-sdk-version')
        self.report['runner_image'] = {key: os.environ.get(key) for key in ('ImageOS', 'ImageVersion', 'RUNNER_ARCH')}
        require(self.report['macos_version'].startswith('15.') and
                self.report['xcode_version'].splitlines()[0] == 'Xcode 16.4',
                'macOS 15 and Xcode 16.4 are required')
        frontends = (('cmake', '3.31.6', 'cmake version 3.31.6'),
                     ('ninja', '1.11.1.4', '1.11.1.git.kitware.jobserver-1'))
        for tool, wheel, executable_version in frontends:
            actual = output(tool, '--version')
            self.report[tool + '_version'] = actual
            require(package_version(tool) == wheel and actual.splitlines()[0] == executable_version,
                    f'Unexpected build frontend: {tool} {actual}')
        self.save()

    def dependencies(self, source, label):
        shruthi = source / 'third_party/shruthi-1'
        self.run(label + '-shruthi', ['git', '-C', source, 'submodule', 'update', '--init', 'third_party/shruthi-1'])
        self.run(label + '-avrlib', ['git', '-C', shruthi, '-c',
                 'submodule.avrlib.url=https://github.com/pichenettes/avril.git',
                 'submodule', 'update', '--init', 'avrlib'])
        require(git(shruthi, 'rev-parse', 'HEAD') == SHRUTHI_SHA
                and git(shruthi / 'avrlib', 'rev-parse', 'HEAD') == AVRLIB_SHA,
                'Pro build dependency commit mismatch')
        require(not git(source, 'status', '--porcelain'), 'Source tree changed during dependency setup')

    def prepare(self):
        self.verify_source()
        self.dependencies(SOURCE, 'candidate')
        juce = self.root / 'JUCE'
        self.run('clone-juce', ['git', 'clone', '--branch', '9.0.1', '--depth', '1',
                               'https://github.com/juce-framework/JUCE.git', juce])
        require(git(juce, 'rev-parse', 'HEAD') == JUCE_SHA, 'Unexpected JUCE revision')
        self.report['dependency_overlay'] = apply_dependency_overlay(juce, self.root)
        self.save()
        return juce

    def configure_build(self, source, build, juce, arches, config, tests, flags=()):
        toggle = 'ON' if tests else 'OFF'
        self.run('configure-' + build.name, ['cmake', '-S', source, '-B', build, '-G', 'Ninja',
                 '-DCMAKE_BUILD_TYPE=' + config, '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
                 '-DCMAKE_OSX_ARCHITECTURES=' + ';'.join(arches), '-DCMAKE_OSX_DEPLOYMENT_TARGET=11.0',
                 '-DSWARAXT_JUCE_DIR=' + str(juce), '-DSWARA_BUILD_STANDALONE=ON',
                 '-DSWARA_BUILD_SKIN_EDITOR=OFF', '-DSWARA_RATE_RESEARCH_VARIANT=D',
                 '-DSWARA_HD_RESEARCH_PLUGIN=OFF', '-DSWARA_HOST_GROOVE_RESEARCH_PLUGIN=OFF',
                 '-DSWARA_LIFECYCLE_RESEARCH_PLUGIN=OFF', '-DSWARA_BUILD_TESTS=' + toggle,
                 '-DSWARAXT_SHARE_TEST_JUCE:BOOL=' + toggle, '-DSWARAXT_SHARE_TEST_PRODUCTION:BOOL=' + toggle,
                 *('-DCMAKE_' + language + '_FLAGS=' + ' '.join(flags)
                   for language in ('C', 'CXX', 'OBJC', 'OBJCXX'))])
        cache = (build / 'CMakeCache.txt').read_text()
        require_share_test_cache(cache, not tests)
        if flags:
            commands = json.loads((build / 'compile_commands.json').read_text())
            require(commands, 'Empty compile-command inventory')
            for entry in commands:
                require(set(flags).issubset(shlex.split(entry['command'])),
                        'Missing instrumentation: ' + entry['file'])

    def build(self, label, directory, *targets):
        self.run(label, ['cmake', '--build', directory, '--parallel', '2', '--target', *targets], timeout=12600)

    def seal(self, directory):
        bundles = [directory / fmt / ('Swara XT' + suffix) for fmt, suffix in FORMATS.items()]
        for bundle in bundles:
            self.run('seal-' + bundle.suffix[1:], ['codesign', '--force', '--sign', '-', '--timestamp=none', bundle])
        return bundles[:2]

    def universal_product(self, juce):
        build = self.root / 'build'
        self.configure_build(SOURCE, build, juce, ARCHES, 'Release', False)
        self.build('build-universal', build, 'SwaraXT_AU', 'SwaraXT_VST3', 'SwaraXT_Standalone')
        directory = build / 'SwaraXT_artefacts/Release'
        self.seal(directory)
        self.report['bundles'] = verify_bundles(directory, ARCHES)
        archive = self.root / 'universal-bundles.tar.gz'
        with tarfile.open(archive, 'w:gz') as stream:
            for fmt, suffix in FORMATS.items():
                relative = Path(fmt) / ('Swara XT' + suffix)
                stream.add(directory / relative, arcname=relative.as_posix())
        self.report['archive_sha256'] = digest(archive)

    def universal_input(self):
        candidate = owned_path(self.args.candidate, os.environ['RUNNER_TEMP'])
        report = json.loads((candidate / 'report.json').read_text())
        archive = candidate / 'universal-bundles.tar.gz'
        origin = {
            'source_profile': {**self.report['source_profile'],
                               'checkout': '9e7c7d361122e279854e4576fc485378307dc4b6'},
            'run_id': '51188985672',
            'run_attempt': '1',
        }
        require(report['decision'] == 'PASS' and report['stage'] == 'universal'
                and all(report[key] == value for key, value in origin.items())
                and digest(archive) == report['archive_sha256'], 'Universal evidence provenance mismatch')
        self.report['universal_origin'] = origin
        directory = self.root / 'universal'
        expected = {f'{fmt}/Swara XT{suffix}/{name}'
                    for fmt, suffix in FORMATS.items() for name in report['bundles'][fmt]}
        with tarfile.open(archive, 'r:gz') as stream:
            members = stream.getmembers()
            files = [member.name for member in members if member.isfile()]
            require(len(files) == len(expected) and set(files) == expected
                    and sum(member.size for member in members) < 2 * 1024**3,
                    'Unexpected Universal archive file inventory')
            directory.mkdir(mode=0o700)
            stream.extractall(directory, members=[member for member in members if member.isfile()], filter='data')
        require(verify_bundles(directory, ARCHES) == report['bundles'], 'Universal bundle file inventory mismatch')
        self.report['archive_sha256'] = report['archive_sha256']
        return [directory / 'AU/Swara XT.component', directory / 'VST3/Swara XT.vst3']

    def ctest(self, build):
        listing = json.loads(output('ctest', '--test-dir', build, '--show-only=json-v1'))
        cases = listing['tests']
        require(GUI_TESTS <= {case['name'] for case in cases}, 'Required Pro regression cases are missing')
        require(not any(prop['name'] == 'DISABLED' and prop['value']
                        for case in cases for prop in case['properties']), 'Disabled CTest case')
        self.report['test_binaries'] = native_test_binaries(build, listing, self.args.arch)
        junit = self.root / 'ctest.xml'
        self.run('ctest', ['ctest', '--test-dir', build, '--output-on-failure', '--no-tests=error',
                           '--test-output-size-passed', '16777216', '--test-output-size-failed', '16777216',
                           '--parallel', '1', '--output-junit', junit], timeout=16200)
        self.report.update(inspect_ctest(junit, len(cases)))

    def sonic_reference(self, juce, candidate_build):
        source = self.root / 'reference-source'
        self.run('checkout-audio-reference', ['git', '-C', SOURCE, 'worktree', 'add', '--detach', source, REFERENCE_SHA])
        try:
            self.dependencies(source, 'reference')
            build = self.root / 'reference-build'
            self.configure_build(source, build, juce, [self.args.arch], 'Release', True)
            self.build('build-reference-capture', build, 'SwaraXTDesktopFxCapture')
            self.build('build-candidate-capture', candidate_build, 'SwaraXTDesktopFxCapture')
            for label, directory in (('reference', build), ('candidate', candidate_build)):
                capture = self.root / (label + '-capture')
                capture.mkdir()
                binary = directory / 'Tests/SwaraXTDesktopFxCapture'
                self.run(label + '-matrix', ['cmake', '-E', 'chdir', capture, binary, 'full'], timeout=1800)
                shutil.copyfile(self.root / (label + '-matrix.log'), capture / 'matrix.csv')
            proof = compare_captures(self.root / 'reference-capture', self.root / 'candidate-capture')
            self.report['sonic_proof'] = proof
            self.save()
            failures = [name for name, hashes in proof.items() if hashes['reference'] != hashes['candidate']]
            require(not failures, 'Pro audio/state parity failed: ' + ', '.join(failures))
        finally:
            self.run('remove-audio-reference-worktree', ['git', '-C', SOURCE, 'worktree', 'remove', '--force', source])

    def native_profile(self, juce):
        flags = SANITIZER_FLAGS.get(self.args.profile, [])
        if self.args.profile == 'asan-ubsan':
            self.env.update(ASAN_OPTIONS='detect_leaks=0:halt_on_error=1:abort_on_error=1',
                            UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
        if self.args.profile == 'tsan':
            self.env['TSAN_OPTIONS'] = 'halt_on_error=1:abort_on_error=1'
        if flags:
            self.controls(flags)
        build = self.root / 'build'
        config = 'Debug' if self.args.profile == 'Debug' else 'Release'
        self.configure_build(SOURCE, build, juce, [self.args.arch], config, True, flags)
        targets = ['SwaraXTApplePluginHost', 'SwaraXTQualificationTests']
        if self.args.profile != 'Release':
            targets.extend(('SwaraXT_AU', 'SwaraXT_VST3', 'SwaraXT_Standalone'))
        self.build('build-native', build, *targets)
        host = build / 'Tests/Apple/SwaraXTApplePluginHost_artefacts' / config / 'SwaraXTApplePluginHost'
        if self.args.profile == 'Release':
            bundles = self.universal_input()
        else:
            directory = build / 'SwaraXT_artefacts' / config
            bundles = self.seal(directory)
            self.report['bundles'] = verify_bundles(directory, [self.args.arch])
        require(self.actual_hosts(host, bundles, external=self.args.profile == 'Release'),
                'Native host/validator failure')
        self.ctest(build)
        if self.args.profile == 'Release':
            self.sonic_reference(juce, build)

    def execute_pro(self):
        try:
            juce = self.prepare()
            if self.args.task == 'universal':
                self.universal_product(juce)
            else:
                self.native_profile(juce)
            self.finish_evidence()
            self.report['decision'] = 'PASS'
        except BaseException as error:
            self.report['decision'] = 'FAIL'
            self.report['error'] = str(error)
            raise
        finally:
            self.save()


def verify_campaign(directory, source_sha):
    profile = admit(SOURCE, source_sha)
    expected = {('universal', UNIVERSAL_BUILDER, 'Release')} | {
        ('tests', arch, config) for arch in ARCHES for config in PROFILES}
    reports = {}
    for path in directory.glob('pro-mac-evidence-*/report.json'):
        report = json.loads(path.read_text())
        key = report['stage'], report['architecture'], report['profile']
        require(key in expected and key not in reports, 'Unexpected or duplicate Pro qualification profile')
        require(report['source_profile'] == profile and report['decision'] == 'PASS'
                and report['run_id'] == os.environ['GITHUB_RUN_ID']
                and report['run_attempt'] == os.environ['GITHUB_RUN_ATTEMPT'], 'Unqualified or stale Pro report')
        if key[0] == 'tests':
            require(report['executed_test_count'] > 50 and
                    report['failed_test_count'] == report['skipped_test_count'] == 0, 'Incomplete Pro CTest execution')
            require(report['actual_hosts'] == {'AU': 'PASS', 'VST3': 'PASS'}
                    and report['au_discovery_exact'] is True, 'Missing native AU/VST3 validation')
            if key[2] == 'Release':
                proof = report['sonic_proof']
                require(set(proof) == CAPTURE_FILES | {'parameters.tsv', 'states.tsv', 'session.bin', 'matrix.csv'}
                        and all(hashes['reference'] == hashes['candidate'] for hashes in proof.values()),
                        'Missing Pro sonic preservation')
            if key[2] in SANITIZER_FLAGS:
                require(report['sanitizer_negative_controls'] == 'PASS', 'Missing sanitizer sensitivity controls')
        reports[key] = report
    require(set(reports) == expected, 'Missing Pro qualification reports')
    universal = reports[('universal', UNIVERSAL_BUILDER, 'Release')]
    require(set(universal['bundles']) == set(FORMATS), 'Incomplete Universal product')
    require(all(reports[('tests', arch, 'Release')]['archive_sha256'] == universal['archive_sha256']
                for arch in ARCHES), 'Native Release hosts tested different Universal products')
    print(f'SWARA XT Pro {VERSION} macOS full qualification passed for {source_sha}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=('universal', 'tests', 'gate'))
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--source-sha', required=True)
    parser.add_argument('--arch', choices=ARCHES)
    parser.add_argument('--profile', choices=PROFILES, default='Release')
    parser.add_argument('--candidate', type=Path)
    args = parser.parse_args()
    require(args.source_sha == os.environ['GITHUB_SHA'], 'Selected SHA differs from workflow revision')
    if args.task == 'gate':
        verify_campaign(args.root, args.source_sha)
        return
    require(args.arch in ARCHES and ((args.candidate is not None) == (args.task == 'tests' and args.profile == 'Release')),
            'Invalid Pro matrix arguments')
    require(args.task != 'universal' or (args.arch, args.profile) == (UNIVERSAL_BUILDER, 'Release'), 'Invalid Universal builder')

    def cancelled(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, cancelled)
    signal.signal(signal.SIGINT, cancelled)
    ProCampaign(args).execute_pro()


if __name__ == '__main__':
    main()
