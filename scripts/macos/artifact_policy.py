# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject credential-bearing files and paths outside the owned upload directory."""
import argparse
import glob
import os
from pathlib import Path
import re
import subprocess
import tarfile
import zipfile

DENIED = re.compile(r'(^|/)(\.env(?:\.|$)|AuthKey[^/]*\.p8$|[^/]+\.(?:p8|p12|pfx|keychain(?:-db)?|pem)$|.*(?:\.bash_history|\.zsh_history)$)', re.I)
SECRET = re.compile(rb'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}')


def check_name(name):
    if DENIED.search(name):
        raise RuntimeError('Credential material filename detected')


def check_content(stream):
    tail = b''
    while chunk := stream.read(1024*1024):
        if SECRET.search(tail+chunk):
            raise RuntimeError('Credential material detected')
        tail = chunk[-512:]


def scan(path, root):
    if path.is_symlink() or not path.is_file() or path.resolve() != path.absolute() or not path.is_relative_to(root):
        raise RuntimeError('Unexpected upload file type or location')
    check_name(path.relative_to(root).as_posix())
    if path.name.endswith('.tar.gz'):
        with tarfile.open(path,'r:gz') as archive:
            for item in archive:
                check_name(item.name)
                if item.isfile():
                    with archive.extractfile(item) as stream:
                        check_content(stream)
    elif path.suffix=='.zip':
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                check_name(item.filename)
                if not item.is_dir():
                    with archive.open(item) as stream:
                        check_content(stream)
    else:
        with path.open('rb') as stream:
            check_content(stream)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit-delta',action='store_true')
    args=parser.parse_args()
    if args.commit_delta:
        from source_profile_142 import DONOR_SHA
        root = Path.cwd().resolve()
        names = subprocess.check_output(['git','diff','--name-only','--diff-filter=ACMRT','-z',DONOR_SHA,'HEAD','--'])
        paths = [root/path.decode() for path in names.split(b'\0') if path]
    else:
        root = Path(os.environ['RUNNER_TEMP']).resolve()
        paths = []
        for pattern in os.environ['SWARA_UPLOAD_PATHS'].splitlines():
            paths.extend(Path(name) for name in glob.glob(pattern.strip()) if pattern.strip())
    for path in paths:
        scan(root/path.relative_to(root) if path.is_relative_to(root) else path, root)
    print(f'Credential scan passed for {len(paths)} paths')


if __name__ == '__main__':
    main()
