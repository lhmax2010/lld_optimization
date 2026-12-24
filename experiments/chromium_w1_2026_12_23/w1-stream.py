#!/usr/bin/env python3
"""Select build configuration and compiler receipts from a streaming Chromium SRPM payload."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tarfile

SKIP = re.compile('orderfile', re.I)
PREFIX = ('tizen_src/build/', 'build/config/', 'build/toolchain/',
          'tools/clang/scripts/', 'tizen_src/packaging/')
EXACT = {'BUILD.gn', '.gn', 'build_overrides/build.gni', 'DEPS'}
CTL = re.compile(r'(?:^|/)third_party/(?:llvm-build|clang|llvm-project)/')


def choose(name):
    for key in (*PREFIX, *EXACT):
        if name == key or name.startswith(key) or ('/' + key) in name:
            return name.endswith(('.gn', '.gni', '.py', '.sh', '.spec', 'DEPS', '/.gn'))
    if CTL.search(name):
        return (PurePosixPath(name).name in {'clang', 'clang++', 'ld.lld', 'lld', 'clang-22',
                                            'cr_build_revision', 'README.chromium', 'lld.1'}
                or name.endswith(('lld/ELF/Options.td', 'lld/ELF/Driver.cpp')))
    return False


def write(root, name, source):
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts:
        raise ValueError('invalid archive path')
    dest = root.joinpath(*p.parts)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('wb') as target:
        shutil.copyfileobj(source, target, 1 << 20)


def tar_members(payload, root, records):
    with tarfile.open(fileobj=payload, mode='r|*') as archive:
        for item in archive:
            n = item.name.removeprefix('./')
            if SKIP.search(n) or not choose(n):
                continue
            if item.isfile() and item.size <= 400 << 20:
                write(root, n, archive.extractfile(item))
            elif not (item.issym() or item.islnk()):
                continue
            records.append(dict(path=n, size=item.size, link=item.linkname))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('scratch', type=Path)
    args = p.parse_args()
    root = args.scratch
    root.mkdir(parents=True, exist_ok=True)
    stream = sys.stdin.buffer
    records = []
    with tarfile.open(fileobj=stream, mode='r|') as srpm:
        for item in srpm:
            name = item.name.removeprefix('./')
            print(name, item.size, flush=True)
            if not item.isfile() or SKIP.search(name):
                continue
            if name.endswith(('.tar.gz', '.tar.xz', '.tar.bz2', '.tar', '.tgz')):
                tar_members(srpm.extractfile(item), root / 'tar', records)
            elif name.endswith(('.spec', '.patch', '.diff', '.changes', '.gn', '.gni', '.sh', '.py')):
                write(root / 'packaging', name, srpm.extractfile(item))
    while stream.read(1 << 20):
        pass
    (root / 'selected.json').write_text(json.dumps(records, indent=2) + '\n')


if __name__ == '__main__':
    main()
