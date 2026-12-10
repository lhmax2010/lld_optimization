#!/usr/bin/env python3
"""Replay four Clang links under the PM-approved SHA-based shim gate.

Input paths are supplied by the caller. Raw -### and --trace output stays under
the caller's scratch output directory; the CSV contains target-relative names.
"""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def saved_drivers(trace):
    commands = {}
    with trace.open(errors='replace') as stream:
        for line in stream:
            if 'execve("/emul//usr/bin/clang-22"' not in line or '= 0' not in line:
                continue
            match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
            if not match:
                continue
            try:
                argv = json.loads(match[1])
            except json.JSONDecodeError:
                continue
            if '-o' in argv and '-c' not in argv:
                commands[argv[argv.index('-o') + 1]] = argv
    return commands


def driver_lld_argv(root, cwd, driver, output):
    args = driver[:]
    if '-pthread' not in args:
        raise ValueError('saved spec LDFLAGS -pthread marker absent')
    args.insert(args.index('-pthread') + 1, '-L/var/tmp/shim')
    args.append('-###')
    cmd = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
           '--unshare-net', '--ro-bind', str(root.resolve()), '/', '--tmpfs', '/tmp',
           '--tmpfs', '/var/tmp', '--proc', '/proc', '--dev', '/dev', '--chdir', cwd,
           '--setenv', 'PATH', '/emul/usr/bin:/usr/bin',
           '/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang', *args[1:]]
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    output.write_text(run.stderr)
    if run.returncode:
        raise RuntimeError(f'Clang -### failed: {run.returncode}')
    lines = [line.strip() for line in run.stderr.splitlines()
             if line.lstrip().startswith('"/usr/bin/ld.lld"')]
    if len(lines) != 1:
        raise ValueError(f'expected one driver LLD command, got {len(lines)}')
    # Clang -### shell-escapes $ORIGIN although execve passes a literal '$'.
    return shlex.split(lines[0].replace('\\$', '$'))


def imports(record):
    return Counter(tuple(sym[:4]) for sym in record['imported_symbols'])


def main():
    p = argparse.ArgumentParser()
    for name in ('root', 'trace', 'd6-results', 'reader', 'argv-reader', 'relinker', 'shim-relinker', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--cwd', required=True)
    p.add_argument('--real-archive', required=True)
    p.add_argument('--shared-runtime', required=True)
    p.add_argument('--target', action='append', required=True)
    a = p.parse_args()
    if len(a.target) != 4 or len(set(a.target)) != len(a.target):
        raise SystemExit('four distinct follow-up targets required; core is reused')
    a.output.mkdir(parents=True, exist_ok=True)
    real = a.root / a.real_archive.lstrip('/')
    if not real.is_file() or real.name != 'libgcc.a':
        raise SystemExit('target libgcc.a unavailable')
    shared = a.root / a.shared_runtime.lstrip('/')
    if not shared.is_file() or shared.name != 'libgcc_s.so.1':
        raise SystemExit('target libgcc_s.so.1 unavailable')
    shim_dir = a.output / 'shim'
    shim_dir.mkdir(exist_ok=True)
    (shim_dir / 'libgcc.a').write_text(
        f'INPUT(AS_NEEDED({a.shared_runtime}) {a.real_archive})\n')
    parser = load(a.argv_reader, 'argv_parser_g2r')
    relinker = load(a.relinker, 'relinker_g2r')
    shim_relinker = load(a.shim_relinker, 'shim_relinker_g2r')
    reader = load(a.reader, 'reader_g2r')
    lld = parser.commands(a.trace)[1]
    drivers = saved_drivers(a.trace)
    rows = []
    for target in a.target:
        directory = a.output / hashlib.sha256(target.encode()).hexdigest()[:12]
        directory.mkdir(exist_ok=True)
        original = a.root / a.cwd.lstrip('/') / target
        prior = a.d6_results / directory.name / 'R1.elf'
        if target not in lld or target not in drivers or not original.is_file() or not prior.is_file():
            raise SystemExit(f'incomplete saved target inputs: {target}')
        candidate_argv = driver_lld_argv(a.root, a.cwd, drivers[target], directory / 'clang-dry-run.stderr')
        baseline_argv = lld[target]
        if candidate_argv.count('-L/var/tmp/shim') != 1:
            raise SystemExit(f'driver did not emit exactly one shim -L: {target}')
        pos = candidate_argv.index('-L/var/tmp/shim')
        if candidate_argv[:pos] + candidate_argv[pos+1:] != baseline_argv:
            raise SystemExit(f'driver generated additional LLD changes: {target}')
        first_toolchain = next(i for i, arg in enumerate(candidate_argv) if arg.startswith('-L/usr/bin/../lib/gcc/'))
        r0_rc = relinker.invoke(a.root, a.cwd, directory, baseline_argv[1:], 'R0')
        r0 = directory / 'R0.elf'
        row = {'target': target, 'driver_one_variable': True,
               'shim_L_before_toolchain_L': pos < first_toolchain,
               'shim_L_index': pos, 'toolchain_L_index': first_toolchain,
               'r0_returncode': r0_rc,
               'r0_exact': r0_rc == 0 and r0.is_file() and sha(r0) == sha(original)}
        if not row['r0_exact']:
            row['status'] = 'R0_MISMATCH'
        else:
            row['shim_returncode'] = shim_relinker.link_with_shim(a.root, a.cwd, directory, candidate_argv, shim_dir)
            candidate = directory / 'Rshim.elf'
            if row['shim_returncode'] != 0 or not candidate.is_file():
                row['status'] = 'SHIM_LINK_FAILED'
            else:
                x, y, z = reader.elf_record(r0), reader.elf_record(prior), reader.elf_record(candidate)
                trace = (directory / 'Rshim.stdout').read_text(errors='replace')
                row.update(r0_sha256=sha(r0), r1_sha256=sha(prior), shim_sha256=sha(candidate),
                           differs_from_r0=sha(candidate) != sha(r0),
                           r1_sha_exact=sha(candidate) == sha(prior),
                           shim_nested_elf_traced='/lib/libgcc_s.so.1' in trace,
                           text_equal=z['sections']['.text'] == y['sections']['.text'],
                           load_equal=z['load_filesz_sum'] == y['load_filesz_sum'],
                           imports_equal=imports(z) == imports(y),
                           needed_order_equal=z['needed'] == x['needed'])
                row['status'] = ('PASS' if row['shim_L_before_toolchain_L'] and
                                 all(row[key] for key in ('differs_from_r0', 'r1_sha_exact',
                                                          'text_equal', 'load_equal', 'imports_equal',
                                                          'needed_order_equal'))
                                 else 'SHIM_EFFECT_MISMATCH')
        rows.append(row)
        print(target, row['status'], flush=True)
        (a.output / 'progress.json').write_text(json.dumps(rows, indent=2) + '\n')
        if row['status'] != 'PASS':
            break
    fields = sorted({key for row in rows for key in row})
    with (a.output / 'preflight.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({'targets': len(rows), 'pass': sum(r['status'] == 'PASS' for r in rows)}, indent=2))


if __name__ == '__main__':
    main()
