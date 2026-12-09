#!/usr/bin/env python3
"""Create four isolated, single-purpose Dali3 spec candidates from imported SRPM."""
from difflib import unified_diff
import hashlib
from pathlib import Path
import subprocess

A = Path(__file__).resolve().parent
BASE = A / 'import_test/dali3-adaptor'
SPEC = 'packaging/dali-adaptor.spec'
EXPECTED = '0e90dc833e28318f9fb65e142c4df23208d894c7bd7c0e87816f57a6821a30c3'


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f'BLOCKED: expected exactly one spec anchor: {old[:70]}')
    return text.replace(old, new, 1)


def candidate(name, base):
    text = base
    if name == 'thinlto':
        anchor = 'LDFLAGS="$LDFLAGS -Wl,--rpath=%{_libdir} -Wl,--as-needed -Wl,--gc-sections -lttrace -Wl,-Bsymbolic-functions "\n'
        text = replace_once(text, anchor, anchor +
            'CFLAGS="$CFLAGS -flto=thin"\nCXXFLAGS="$CXXFLAGS -flto=thin"\n'
            'LDFLAGS="$LDFLAGS -flto=thin -Wl,--thinlto-jobs=1"\nexport NM=llvm-nm\n')
        anchor = 'cmake_flags=" -DENABLE_WAYLAND=ON -DENABLE_ATSPI=ON"\n'
        text = replace_once(text, anchor, anchor + 'cmake_flags="$cmake_flags -DCMAKE_NM=llvm-nm"\n')
    elif name == 'visibility':
        anchor = 'CXXFLAGS="$CXXFLAGS -Wall -g -Os -fPIC -fvisibility-inlines-hidden -fdata-sections -ffunction-sections -DGL_GLEXT_PROTOTYPES -Wno-psabi"\n'
        text = replace_once(text, anchor, anchor +
            'CFLAGS="$CFLAGS -fvisibility=hidden"\nCXXFLAGS="$CXXFLAGS -fvisibility=hidden"\n')
    elif name == 'outliner':
        anchor = 'CXXFLAGS="$CXXFLAGS -Wall -g -Os -fPIC -fvisibility-inlines-hidden -fdata-sections -ffunction-sections -DGL_GLEXT_PROTOTYPES -Wno-psabi"\n'
        text = replace_once(text, anchor, anchor +
            'CFLAGS="$CFLAGS -moutline"\nCXXFLAGS="$CXXFLAGS -moutline"\n')
    elif name == 'oz_cpp':
        anchor = 'CXXFLAGS="$CXXFLAGS -Wall -g -Os -fPIC -fvisibility-inlines-hidden -fdata-sections -ffunction-sections -DGL_GLEXT_PROTOTYPES -Wno-psabi"\n'
        text = replace_once(text, anchor, anchor.replace(' -Os ', ' -Oz '))
    else:
        raise SystemExit(f'unknown candidate: {name}')
    return text


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def main():
    original = (BASE / SPEC).read_bytes()
    if hashlib.sha256(original).hexdigest() != EXPECTED:
        raise SystemExit('BLOCKED: imported original spec hash differs from official SRPM')
    base = original.decode()
    for name in ('thinlto', 'visibility', 'outliner', 'oz_cpp'):
        target = A / f'candidate-{name}'
        if target.exists():
            raise SystemExit(f'BLOCKED: candidate already exists: {target}')
        run('git', 'clone', '--quiet', '--shared', str(BASE), str(target))
        updated = candidate(name, base)
        (target / SPEC).write_text(updated)
        diff = ''.join(unified_diff(base.splitlines(keepends=True),
                                    updated.splitlines(keepends=True),
                                    fromfile='a/packaging/dali-adaptor.spec',
                                    tofile='b/packaging/dali-adaptor.spec'))
        (A / f'{name}.spec.diff').write_text(diff)
        run('git', '-C', str(target), 'add', SPEC)
        run('git', '-C', str(target), '-c', 'user.name=Dali Experiment',
            '-c', 'user.email=dali@example.invalid', 'commit', '-qm',
            f'Candidate: {name} only')
        print(name, hashlib.sha256(updated.encode()).hexdigest(), len(diff.splitlines()))


if __name__ == '__main__':
    main()
