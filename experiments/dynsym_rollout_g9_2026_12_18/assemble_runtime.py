#!/usr/bin/env python3
"""Assemble private guest library trees from the local build root and A/B RPMs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def copy_or_link(source,destination):
    try:
        os.link(source,destination)
    except OSError:
        shutil.copy2(source,destination)


def overlay(source,dest):
    if not source.exists():
        return
    for src in sorted(source.rglob('*')):
        out = dest / src.relative_to(source)
        if src.is_symlink():
            if out.is_symlink() and src.readlink()==out.readlink():
                continue
            out.unlink(missing_ok=True)
            out.symlink_to(src.readlink())
        elif src.is_dir():
            out.mkdir(parents=True,exist_ok=True)
        elif src.is_file():
            if not out.is_symlink() and out.is_file() and sha(src)==sha(out):
                continue
            out.unlink(missing_ok=True)
            copy_or_link(src,out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('target','payloads','work'):
        p.add_argument('--'+key,type=Path,required=True)
    a = p.parse_args()
    a.work.mkdir(parents=True,exist_ok=True)
    common = a.work/'common/usr/lib'
    def ignore(_name, filenames):
        return [n for n in filenames if n.endswith(('.a','.o','.la'))]
    shutil.copytree(a.target/'usr/lib',common,symlinks=True,ignore=ignore,
                    copy_function=copy_or_link)
    for side in ('baseline','candidate'):
        root = a.work/side
        lib = root/'usr/lib'
        shutil.copytree(common,lib,symlinks=True,copy_function=copy_or_link)
        for directory in [lib,*(d for d in lib.rglob('*') if d.is_dir() and not d.is_symlink())]:
            directory.chmod(directory.stat().st_mode | 0o700)
        (root/'lib').symlink_to('usr/lib')
        for extracted in sorted((a.payloads/side).glob('*.rpm')):
            if re.search(r'-devel[^/]*-2\.7\.0-',extracted.name):
                continue
            overlay(extracted/'usr/lib',lib)
    tests = 'usr/lib/nnstreamer/bin/unittest-nnstreamer'
    cfg = (a.work/'baseline'/tests/'nnstreamer-test.ini').read_bytes()
    assert cfg==(a.work/'candidate'/tests/'nnstreamer-test.ini').read_bytes()
    assert b'filters=/usr/lib/nnstreamer/filters/' in cfg
    (a.work/'nnstreamer-test.ini').write_bytes(cfg)
    facts = {
        'config_sha256':sha(a.work/'nnstreamer-test.ini'),'loader_sha256':sha(common/'ld-linux.so.3'),
        'filter_sha256':{side:sha(a.work/side/'usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so')
                         for side in ('baseline','candidate')},
    }
    (a.work/'assembly-summary.json').write_text(json.dumps(facts,indent=2,sort_keys=True)+'\n')
    print(json.dumps(facts,sort_keys=True))


if __name__ == '__main__':
    main()
