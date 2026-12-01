# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the unmodified pluginval campaign and the one allowed Intel AU retry."""
import json
from pathlib import PurePosixPath

from policy import require

EDITOR_START = 'Starting tests in: pluginval / Editor Automation...'
EDITOR_FINISH = 'Completed tests in pluginval / Editor Automation'
GRAPHICS_ASSERT = ('Assertion failed: (_commandCurrentStorage.currentOffset), function '
                   '-[AppleParavirtCommandBuffer endCurrentChunk], file AppleParavirtCommandBuffer.mm, line 248.')
ABORT_EXIT = 'pluginval received Abort trap: 6, exiting immediately'


def intel_au_graphics_abort(root, code, architecture, profile, fmt):
    if (architecture, profile, fmt, code) != ('x86_64', 'Release', 'AU', 9):
        return False
    process = root / 'pluginval-AU.log.process.json'
    if not process.is_file():
        return False
    cleanup = json.loads(process.read_text())
    if not (cleanup.get('success') is True and cleanup.get('original_exit_code') == 9
            and all(cleanup.get(key) is False for key in ('timed_out', 'cancelled'))
            and all(cleanup.get(key) == [] for key in
                    ('errors', 'signals', 'remaining', 'descendants_before_cleanup'))):
        return False
    lines = (root / 'pluginval-AU.log').read_text(errors='replace').splitlines()
    starts = [line for line in lines if line.startswith('Starting tests in: pluginval / ')]
    return (starts[-1:] == [EDITOR_START] and lines[-2:] == [GRAPHICS_ASSERT, ABORT_EXIT]
            and not any(line.startswith(('!!! Test', 'FAILURE', 'JUCE Assertion failure'))
                        for line in lines))


def pluginval_passed(root, name):
    lines = (root / (name + '.log')).read_text(errors='replace').splitlines()
    return (lines[-1:] == ['SUCCESS'] and lines.count(EDITOR_START) == 2
            and lines.count(EDITOR_FINISH) == 2)


def pluginval_debugger_reproduced(root):
    log = (root / 'pluginval-AU-backtrace.log').read_text(errors='replace')
    return ('AppleParavirtCommandBuffer' in log
            or any(marker in log for marker in ('stop reason = breakpoint', 'stop reason = EXC_',
                                                 'stop reason = signal SIGABRT',
                                                 'stop reason = signal SIGSEGV',
                                                 'stop reason = signal SIGBUS')))


def verify_pluginval(root, commands, architecture, profile, fmt):
    name = 'pluginval-' + fmt
    retry = name + '-retry'
    initial = commands[name]
    if retry in commands:
        require(intel_au_graphics_abort(root, initial['exit_code'], architecture, profile, fmt),
                'Unexpected pluginval retry')
        repeated = commands[retry]
        argv = initial['argv'].copy()
        output = argv.index('--output-dir') + 1
        original_dir = PurePosixPath(argv[output])
        require(original_dir.name == name, 'Unexpected initial pluginval output directory')
        argv[output] = str(original_dir.with_name(retry))
        require(repeated['argv'] == argv, 'Pluginval retry changed validation arguments')
        require(name + '-backtrace' in commands, 'Missing Intel AU debugger replay')
        return (repeated['exit_code'] == 0 and pluginval_passed(root, retry)
                and not pluginval_debugger_reproduced(root))
    return initial['exit_code'] == 0 and pluginval_passed(root, name)
