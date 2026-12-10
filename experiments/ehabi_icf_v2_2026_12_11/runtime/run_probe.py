#!/usr/bin/env python3
"""Replay one Clang ARM linker argv through three LLDs, then bounded QEMU tests."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shlex
import subprocess


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(cmd, out, timeout=30):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=timeout, check=False)
        out.with_suffix('.stdout').write_bytes(result.stdout)
        out.with_suffix('.stderr').write_bytes(result.stderr)
        return result.returncode
    except subprocess.TimeoutExpired as exc:
        out.with_suffix('.stdout').write_bytes(exc.stdout or b'')
        out.with_suffix('.stderr').write_bytes(exc.stderr or b'')
        return 'TIMEOUT'


def sandbox(root, scratch, linker, args):
    cmd = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
           '--unshare-net', '--ro-bind', str(root), '/', '--tmpfs', '/var/tmp',
           '--dir', '/var/tmp/out', '--bind', str(scratch), '/var/tmp/out',
           '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
           '--chdir', '/var/tmp/out']
    if linker is None:
        return cmd + ['/usr/bin/ld.lld', *args]
    cmd += ['--dir', '/var/tmp/host', '--ro-bind', '/lib/x86_64-linux-gnu',
            '/var/tmp/host/lib', '--ro-bind',
            '/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2', '/var/tmp/host/ld.so',
            '--ro-bind', str(linker), '/var/tmp/host/ld.lld']
    return cmd + ['/var/tmp/host/ld.so', '--library-path', '/var/tmp/host/lib',
                  '/var/tmp/host/ld.lld', *args]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--scratch', type=Path, required=True)
    p.add_argument('--link-plan', type=Path, required=True)
    p.add_argument('--repaired', type=Path, required=True)
    p.add_argument('--v2', type=Path, required=True)
    p.add_argument('--qemu', type=Path, required=True)
    a = p.parse_args()
    a.root, a.scratch = a.root.resolve(), a.scratch.resolve()
    raw = [s for s in a.link_plan.read_text().splitlines() if s.startswith(' "/usr/bin/ld.lld"')]
    if len(raw) != 1:
        raise SystemExit('expected one Clang -### linker argv')
    argv = shlex.split(raw[0])[1:]
    if '--icf=safe' not in argv or '--print-icf-sections' not in argv:
        raise SystemExit('missing required ICF flags')
    idx = argv.index('-o') + 1
    results = []
    variants = [('original', None), ('repaired', a.repaired.resolve()), ('v2', a.v2.resolve())]
    for name, linker in variants:
        args = argv.copy()
        args[idx] = '/var/tmp/out/probe-' + name
        path = a.scratch / ('probe-' + name)
        code = run(sandbox(a.root, a.scratch, linker, args), a.scratch / ('link-' + name), 120)
        if code != 0 or not path.is_file():
            results.append({'variant': name, 'case': 'link', 'status': 'FAIL', 'exit': code})
            break
        digest = sha(path)
        if name == 'original':
            replay = run(sandbox(a.root, a.scratch, linker, args),
                         a.scratch / 'link-original-replay', 120)
            if replay != 0 or sha(path) != digest:
                raise SystemExit('original R0 replay did not reproduce exact SHA')
        results.append({'variant': name, 'case': 'link', 'status': 'PASS', 'exit': code,
                        'elf_sha256': digest, 'elf_bytes': path.stat().st_size,
                        'linker_sha256': sha(linker or a.root / 'usr/bin/ld.lld')})
        for case in ('catch', 'terminate', 'cancel'):
            cmd = [str(a.qemu), '-cpu', 'cortex-a9', '-L', str(a.root), str(path)]
            if case != 'catch':
                cmd.append(case)
            code = run(cmd, a.scratch / (name + '-' + case), 15)
            output = (a.scratch / (name + '-' + case + '.stdout')).read_text(errors='replace')
            expected = {'catch': (0, 'CATCH=11,22 SAME=33,33 CALLBACK=44'),
                        'terminate': (86, 'TERMINATE=86'),
                        'cancel': (0, 'CANCEL=1,1')}[case]
            results.append({'variant': name, 'case': case,
                            'status': 'PASS' if code == expected[0] and expected[1] in output else 'FAIL',
                            'exit': code, 'stdout_sha256': sha(a.scratch / (name + '-' + case + '.stdout')),
                            'stdout_one_line': output.strip().replace('\n', ' | ')[:160]})
    with (a.scratch / 'runtime-results.csv').open('w', newline='') as f:
        fields = sorted({key for row in results for key in row})
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader(); writer.writerows(results)
    (a.scratch / 'runtime-identities.json').write_text(json.dumps({
        'qemu_sha256': sha(a.qemu),
        'loader_sha256': sha(a.root / 'usr/lib/ld-linux.so.3'),
        'libc_sha256': sha(a.root / 'usr/lib/libc.so.6'),
        'libstdcxx_sha256': sha(a.root / 'usr/lib/libstdc++.so.6'),
        'libgcc_s_sha256': sha(a.root / 'usr/lib/libgcc_s.so.1'),
        'probe_object_sha256': sha(a.scratch / 'probe.o'),
        'callback_object_sha256': sha(a.scratch / 'callback.o')}, indent=2) + '\n')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
