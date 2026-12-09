#!/usr/bin/env python3
"""Replay exact GStreamer Core link with only gstutils hardware-divide object replaced."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

W = Path(os.environ['WORKSPACE_ROOT']).resolve()
A = W / 'experiments/thinlto_gstreamer_product'
R = A / 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
TRACE = A / 'evidence/baseline/core-link-execve.txt'
OUT = Path(os.environ.get('EXPERIMENT_OUTPUT', Path(__file__).resolve().parent)).resolve()
BUILD = '/home/abuild/rpmbuild/BUILD/gstreamer-1.24.11/build'
ORIGINAL_OBJECT = ('subprojects/gstreamer/gst/libgstreamer-1.0.so.0.2411.0.p/'
                   'gstutils.c.o')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run_link(argv, variant):
    args = list(argv)
    args[args.index('-o') + 1] = f'/var/tmp/{variant}.so'
    if variant == 'hwdiv':
        args[args.index(ORIGINAL_OBJECT)] = '/var/tmp/hwdiv.o'
    (OUT / f'{variant}-argv.json').write_text(json.dumps(args, indent=2) + '\n')
    command = ['timeout', '--signal=TERM', '--kill-after=5s', '180s',
               'bwrap', '--unshare-user', '--uid', '0', '--gid', '0', '--unshare-net',
               '--ro-bind', str(R), '/', '--bind', str(OUT), '/var/tmp',
               '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev',
               '--chdir', BUILD, '/emul/usr/bin/ld.lld', *args[1:]]
    with (OUT / f'{variant}-stdout.log').open('wb') as stdout, (OUT / f'{variant}-stderr.log').open('wb') as stderr:
        result = subprocess.run(command, stdout=stdout, stderr=stderr, check=False)
    if result.returncode:
        raise SystemExit(f'{variant} link exit={result.returncode}; see stderr')
    return OUT / f'{variant}.so'


def main():
    raw = TRACE.read_text()
    match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', raw)
    if not match:
        raise SystemExit('BLOCKED: actual complete linker argv unavailable')
    argv = ast.literal_eval(match.group(1))
    if argv[0] != '/usr/bin/ld.lld' or argv.count(ORIGINAL_OBJECT) != 1:
        raise SystemExit('BLOCKED: unexpected linker or gstutils input count')
    original_name = argv[argv.index('-o') + 1]
    original = R / BUILD.lstrip('/') / original_name
    if not original.is_file():
        raise SystemExit('BLOCKED: original Core DSO missing')
    hwdiv = W / 'experiments/gstreamer_hwdiv_object/hwdiv.o'
    evidence = json.loads((W / 'experiments/gstreamer_hwdiv_object/results.json').read_text())
    if sha(hwdiv) != evidence['hwdiv_sha256']:
        raise SystemExit('BLOCKED: saved hwdiv object identity changed')
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'hwdiv.o').write_bytes(hwdiv.read_bytes())
    baseline = run_link(argv, 'baseline')
    if sha(baseline) != sha(original):
        raise SystemExit('BLOCKED: baseline replay differs from saved original DSO')
    candidate = run_link(argv, 'hwdiv')
    result = {'baseline_elf_sha256': sha(baseline),
              'candidate_elf_sha256': sha(candidate),
              'original_elf_sha256': sha(original),
              'hwdiv_object_sha256': sha(hwdiv),
              'linker_sha256': sha(R / 'emul/usr/bin/ld.lld'),
              'baseline_bytes': baseline.stat().st_size,
              'candidate_bytes': candidate.stat().st_size,
              'only_link_input_change': ORIGINAL_OBJECT + ' -> /var/tmp/hwdiv.o',
              'scope': 'Core DSO controlled relink; no RPM or runtime claim'}
    (OUT / 'relink-results.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
