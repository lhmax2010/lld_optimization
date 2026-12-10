#!/usr/bin/env python3
"""Build three ARM division variants using an existing read-only Tizen root."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(root, out, source, label, argv):
    command = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
               '--unshare-net', '--ro-bind', str(root.resolve()), '/',
               '--tmpfs', '/var/tmp', '--dir', '/var/tmp/out',
               '--bind', str(out.resolve()), '/var/tmp/out',
               '--ro-bind', str(source.resolve()), '/var/tmp/bench.c',
               '--proc', '/proc', '--dev', '/dev',
               '/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang', *argv]
    result = subprocess.run(command, capture_output=True, timeout=120)
    (out / (label + '.stdout.local')).write_bytes(result.stdout)
    (out / (label + '.stderr.local')).write_bytes(result.stderr)
    if result.returncode:
        raise RuntimeError(f'{label} failed: {result.returncode}')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    common = ['-Os', '-fno-lto', '-march=armv7-a', '-mthumb', '-mfpu=neon',
              '-mfloat-abi=softfp', '-fstack-protector-strong']
    run(a.root, a.output, a.source, 'compile-SD',
        [*common, '-c', '/var/tmp/bench.c', '-o', '/var/tmp/out/common.o'])
    run(a.root, a.output, a.source, 'compile-H',
        [*common, '-mhwdiv=arm,thumb', '-c', '/var/tmp/bench.c',
         '-o', '/var/tmp/out/hardware.o'])
    for label, obj, extra in (
        ('S', 'common.o', []),
        ('D', 'common.o', ['-Wl,--push-state,--as-needed,-lgcc_s,--pop-state']),
        ('H', 'hardware.o', []),
    ):
        argv = [*common, '/var/tmp/out/' + obj, *extra,
                '-Wl,-z,relro', '-Wl,-z,now', '-o', '/var/tmp/out/' + label]
        run(a.root, a.output, a.source, 'link-' + label, argv)
        run(a.root, a.output, a.source, 'dry-run-' + label, [*argv, '-###'])
    result = {'source_sha256': sha(a.source),
              'compiler_sha256': sha(a.root / 'emul/usr/bin/clang-22'),
              'linker_sha256': sha(a.root / 'emul/usr/bin/ld.lld'),
              'objects': {k: sha(a.output / k) for k in ('common.o', 'hardware.o')},
              'variants': {k: sha(a.output / k) for k in ('S', 'D', 'H')}}
    (a.output / 'build-identity.local.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
