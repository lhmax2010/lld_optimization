#!/usr/bin/env python3
"""Exact saved native link replay, then one earlier shared-libgcc_s option.

Inputs are supplied by caller; only outputs under --results are written.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def links(trace):
    out = {}
    for line in trace.open(errors='replace'):
        if 'execve("/emul//usr/bin/lld"' not in line:
            continue
        match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
        if not match:
            continue
        try:
            argv = json.loads(match[1])
        except json.JSONDecodeError:
            continue
        if '-o' in argv:
            out[argv[argv.index('-o') + 1]] = argv
    return out


def invoke(root, cwd, results, tokens, arm):
    args = tokens[:]
    args[args.index('-o') + 1] = f'/var/tmp/out/{arm}.elf'
    args.append(f'--why-extract=/var/tmp/out/{arm}.why')
    cmd = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
           '--unshare-net', '--ro-bind', str(root.resolve()), '/', '--tmpfs', '/var/tmp',
           '--dir', '/var/tmp/out', '--bind', str(results.resolve()), '/var/tmp/out',
           '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--chdir', cwd]
    dep = next((x.split('=', 1)[1] for x in args if x.startswith('--dependency-file=')), None)
    if dep is not None:
        destination = Path(dep) if dep.startswith('/') else Path(cwd) / dep
        if not (root / destination.relative_to('/')).is_file():
            raise ValueError('dependency-file target absent')
        local_dep = results / f'{arm}.dependency-file'
        local_dep.touch()
        cmd += ['--bind', str(local_dep.resolve()), str(destination)]
    cmd += ['/emul/usr/bin/ld.lld', *args[1:]]
    with (results / f'{arm}.stdout').open('wb') as stdout, (results / f'{arm}.stderr').open('wb') as stderr:
        try:
            return subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=600).returncode
        except subprocess.TimeoutExpired:
            return 'TIMEOUT'


def main():
    p = argparse.ArgumentParser()
    for name in ('root', 'trace', 'results'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--cwd', required=True)
    p.add_argument('--target', required=True)
    a = p.parse_args()
    a.results.mkdir(parents=True, exist_ok=True)
    argv = links(a.trace).get(a.target)
    if argv is None or argv[0] != '/usr/bin/ld.lld' or '-lgcc' not in argv:
        raise SystemExit('complete native linker argv missing')
    original = a.root / a.cwd.lstrip('/') / a.target
    if not original.is_file():
        raise SystemExit('saved original output missing')
    if not (a.root / 'emul/usr/bin/ld.lld').is_file():
        raise SystemExit('saved linker missing')
    r = {'target': a.target, 'original_sha256': sha(original),
         'lld_sha256': sha(a.root / 'emul/usr/bin/ld.lld'), 'records': []}
    baseline = argv[1:]
    for label, tokens in (('R0', baseline),
                          ('R1', baseline[:baseline.index('-lgcc')] +
                           ['--push-state', '--as-needed', '-lgcc_s', '--pop-state'] +
                           baseline[baseline.index('-lgcc'):])):
        rc = invoke(a.root, a.cwd, a.results, tokens, label)
        output = a.results / f'{label}.elf'
        r['records'].append({'arm': label, 'returncode': rc,
                             'sha256': sha(output) if output.is_file() else None,
                             'bytes': output.stat().st_size if output.is_file() else None})
        if rc != 0 or (label == 'R0' and r['records'][-1]['sha256'] != r['original_sha256']):
            break
    r['r0_exact'] = bool(r['records'] and r['records'][0]['sha256'] == r['original_sha256'])
    r['single_variable'] = 'insert --push-state --as-needed -lgcc_s --pop-state before first -lgcc'
    (a.results / 'result.json').write_text(json.dumps(r, indent=2) + '\n')
    print(json.dumps({'target': a.target, 'r0_exact': r['r0_exact'], 'records': r['records']}))


if __name__ == '__main__':
    main()
