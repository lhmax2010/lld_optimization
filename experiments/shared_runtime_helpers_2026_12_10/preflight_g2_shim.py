#!/usr/bin/env python3
"""Exact native relink and spec-position libgcc shim preflight for five saved links.

All root paths are caller supplied. No package build or system state is changed.
"""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


EXTRA = ['--push-state', '--as-needed', '-lgcc_s', '--pop-state']


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def link_with_shim(root, cwd, output, argv, shim_dir):
    args = argv[:]
    args[args.index('-o') + 1] = '/var/tmp/out/Rshim.elf'
    args += ['--why-extract=/var/tmp/out/Rshim.why', '--trace']
    cmd = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
           '--unshare-net', '--ro-bind', str(root.resolve()), '/', '--tmpfs', '/var/tmp',
           '--dir', '/var/tmp/out', '--bind', str(output.resolve()), '/var/tmp/out',
           '--ro-bind', str(shim_dir.resolve()), '/var/tmp/shim', '--tmpfs', '/tmp',
           '--proc', '/proc', '--dev', '/dev', '--chdir', cwd]
    dep = next((arg.split('=', 1)[1] for arg in args if arg.startswith('--dependency-file=')), None)
    if dep:
        dest = Path(dep) if dep.startswith('/') else Path(cwd) / dep
        if not (root / dest.relative_to('/')).is_file():
            raise ValueError('dependency-file target absent')
        local = output / 'Rshim.dependency-file'
        local.touch()
        cmd += ['--bind', str(local.resolve()), str(dest)]
    cmd += ['/emul/usr/bin/ld.lld', *args[1:]]
    with (output / 'Rshim.stdout').open('wb') as stdout, (output / 'Rshim.stderr').open('wb') as stderr:
        try:
            return subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=600).returncode
        except subprocess.TimeoutExpired:
            return 'TIMEOUT'


def same_imports(a, b):
    return Counter(tuple(s[:4]) for s in a['imported_symbols']) == Counter(tuple(s[:4]) for s in b['imported_symbols'])


def main():
    p = argparse.ArgumentParser()
    for name in ('root', 'baseline-trace', 'd6b-trace', 'd6-results', 'reader', 'argv-reader', 'relinker', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--cwd', required=True)
    p.add_argument('--real-archive', required=True, help='absolute target path to real libgcc.a')
    p.add_argument('--target', action='append', required=True)
    a = p.parse_args()
    if len(a.target) < 5 or len(set(a.target)) != len(a.target):
        raise SystemExit('at least five distinct targets required')
    archive = a.root / a.real_archive.lstrip('/')
    if not archive.is_file() or archive.name != 'libgcc.a':
        raise SystemExit('real target archive missing')
    a.output.mkdir(parents=True, exist_ok=True)
    shim = a.output / 'shim'
    shim.mkdir(exist_ok=True)
    (shim / 'libgcc.a').write_text(f'INPUT(AS_NEEDED(-lgcc_s) {a.real_archive})\n')
    reader = module(a.reader, 'frozen_elf_reader')
    parser = module(a.argv_reader, 'frozen_argv_parser')
    relinker = module(a.relinker, 'frozen_relinker')
    baseline = parser.commands(a.baseline_trace)[1]
    d6b = parser.commands(a.d6b_trace)[1]
    rows = []
    for target in a.target:
        directory = a.output / hashlib.sha256(target.encode()).hexdigest()[:12]
        directory.mkdir(exist_ok=True)
        old, new = baseline.get(target), d6b.get(target)
        if old is None or new is None or EXTRA not in [new[i:i+4] for i in range(len(new)-3)]:
            raise SystemExit(f'saved complete link argv unavailable: {target}')
        at = new.index('--push-state')
        if new[:at] + new[at+4:] != old or '-lgcc' not in old:
            raise SystemExit(f'D6b command not one insertion: {target}')
        original = a.root / a.cwd.lstrip('/') / target
        prior = a.d6_results / directory.name / 'R1.elf'
        if not original.is_file() or not prior.is_file():
            raise SystemExit(f'original or O1 R1 output missing: {target}')
        r0_args = old[1:]
        r0_rc = relinker.invoke(a.root, a.cwd, directory, r0_args, 'R0')
        r0 = directory / 'R0.elf'
        row = {'target': target, 'r0_returncode': r0_rc,
               'r0_exact': r0_rc == 0 and r0.is_file() and sha(r0) == sha(original),
               'shim_argv_insertion_index': at, 'real_archive_sha256': sha(archive),
               'shim_script_sha256': sha(shim / 'libgcc.a')}
        if not row['r0_exact']:
            row['status'] = 'R0_MISMATCH'
        else:
            shim_args = old[:at] + ['-L/var/tmp/shim'] + old[at:]
            row['shim_returncode'] = link_with_shim(a.root, a.cwd, directory, shim_args, shim)
            candidate = directory / 'Rshim.elf'
            if row['shim_returncode'] != 0 or not candidate.is_file():
                row['status'] = 'SHIM_LINK_FAILED'
            else:
                x, y = reader.elf_record(prior), reader.elf_record(candidate)
                row.update(r1_sha256=sha(prior), shim_sha256=sha(candidate),
                           text_equal=x['sections']['.text'] == y['sections']['.text'],
                           load_equal=x['load_filesz_sum'] == y['load_filesz_sum'],
                           imports_equal=same_imports(x, y), needed_order_equal=x['needed'] == y['needed'],
                           shim_read=('/var/tmp/shim/libgcc.a' in (directory / 'Rshim.stdout').read_text(errors='replace')))
                row['status'] = 'PASS' if all(row[k] for k in ('text_equal', 'load_equal', 'imports_equal', 'needed_order_equal', 'shim_read')) else 'SHIM_EFFECT_MISMATCH'
        rows.append(row)
        print(target, row['status'], flush=True)
        (a.output / 'progress.json').write_text(json.dumps(rows, indent=2) + '\n')
    fields = sorted({key for row in rows for key in row})
    with (a.output / 'preflight.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({'targets': len(rows), 'pass': sum(row['status'] == 'PASS' for row in rows),
                      'blocked': sum(row['status'] != 'PASS' for row in rows)}, indent=2))


if __name__ == '__main__':
    main()
