#!/usr/bin/env python3
"""Read-only GStreamer Core link replay using a frozen Baseline build root."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

W = Path(__file__).resolve().parents[2]
A = W / 'experiments/thinlto_gstreamer_product'
R = A / 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
TRACE = A / 'evidence/baseline/core-link-execve.txt'
OUT = Path(__file__).resolve().parent


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    raw = TRACE.read_text()
    match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', raw)
    if not match:
        raise SystemExit('BLOCKED: complete actual linker argv unavailable')
    argv = ast.literal_eval(match.group(1))
    if argv[0] != '/usr/bin/ld.lld' or '--exclude-libs=ALL' in argv:
        raise SystemExit('BLOCKED: unexpected original linker/options')
    if not any(x.endswith('.a') for x in argv):
        raise SystemExit('BLOCKED: no static archive in link inputs')
    link_dir = '/home/abuild/rpmbuild/BUILD/gstreamer-1.24.11/build'
    original_name = argv[argv.index('-o') + 1]
    original = R / link_dir.lstrip('/') / original_name
    if not original.is_file():
        raise SystemExit('BLOCKED: original Core ELF missing')
    linker = R / 'emul/usr/bin/ld.lld'
    for variant in ('baseline', 'exclude_libs_all'):
        args = list(argv)
        args[args.index('-o') + 1] = f'/var/tmp/{variant}.so'
        if variant != 'baseline':
            args.insert(1, '--exclude-libs=ALL')
        cmd = ['timeout', '--signal=TERM', '--kill-after=5s', '180s', 'bwrap',
               '--unshare-user', '--uid', '0', '--gid', '0', '--unshare-net',
               '--ro-bind', str(R), '/', '--bind', str(OUT), '/var/tmp',
               '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev',
               '--chdir', link_dir, '/emul/usr/bin/ld.lld', *args[1:]]
        (OUT / f'{variant}-argv.json').write_text(json.dumps(args, indent=2) + '\n')
        with (OUT / f'{variant}-stdout.log').open('wb') as stdout, (OUT / f'{variant}-stderr.log').open('wb') as stderr:
            proc = subprocess.run(cmd, stdout=stdout, stderr=stderr, check=False)
        if proc.returncode:
            raise SystemExit(f'{variant} link failed: {proc.returncode}')
    rows = {'original_elf_sha256': sha(original),
            'baseline_relink_sha256': sha(OUT / 'baseline.so'),
            'candidate_sha256': sha(OUT / 'exclude_libs_all.so'),
            'linker_sha256': sha(linker),
            'original_bytes': original.stat().st_size,
            'baseline_relink_bytes': (OUT / 'baseline.so').stat().st_size,
            'candidate_bytes': (OUT / 'exclude_libs_all.so').stat().st_size,
            'baseline_relink_matches_original': sha(original) == sha(OUT / 'baseline.so')}
    (OUT / 'results.json').write_text(json.dumps(rows, indent=2) + '\n')
    print(json.dumps(rows, indent=2))


if __name__ == '__main__':
    main()
