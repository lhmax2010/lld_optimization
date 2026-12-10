#!/usr/bin/env python3
"""Five exact saved Clang-driver relinks through an isolated local Clang binary."""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess


HELPER = ['--push-state', '--as-needed', '-lgcc_s', '--pop-state']


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def dry_run(root, cwd, clang, saved, flag, log):
    args = saved[:]
    if flag:
        args.insert(args.index('-pthread') + 1, '-fshared-libgcc-helpers')
    args.append('-###')
    # Assemble a read-only target view. The target /lib symlink resolves to
    # target /usr/lib; host x86 runtime libraries live at a separate path.
    cmd = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
           '--unshare-net', '--tmpfs', '/', '--dir', '/emul',
           '--ro-bind', str((root / 'emul').resolve()), '/emul',
           '--dir', '/usr', '--ro-bind', str((root / 'usr').resolve()), '/usr',
           '--dir', '/home', '--ro-bind', str((root / 'home').resolve()), '/home',
           '--dir', '/etc', '--ro-bind', str((root / 'etc').resolve()), '/etc',
           '--symlink', 'usr/lib', '/lib',
           '--ro-bind', '/usr/lib/x86_64-linux-gnu', '/hostlib',
           '--dir', '/lib64',
           '--ro-bind', '/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2',
           '/lib64/ld-linux-x86-64.so.2',
           '--ro-bind', str(clang.resolve()), '/emul/usr/bin/clang-22',
           '--tmpfs', '/tmp', '--tmpfs', '/var/tmp', '--proc', '/proc', '--dev', '/dev',
           '--chdir', cwd, '--setenv', 'PATH', '/emul/usr/bin:/usr/bin',
           '--setenv', 'LD_LIBRARY_PATH', '/hostlib',
           '/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang', *args[1:]]
    result = subprocess.run(cmd, text=True, capture_output=True, timeout=90)
    log.write_text(result.stderr)
    if result.returncode:
        raise RuntimeError(f'isolated Clang -### failed: {result.returncode}')
    lines = [line.strip() for line in result.stderr.splitlines()
             if line.lstrip().startswith('"/usr/bin/ld.lld"')]
    if len(lines) != 1:
        raise ValueError(f'expected one final LLD argv; got {len(lines)}')
    return shlex.split(lines[0].replace('\\$', '$'))


def main():
    parser = argparse.ArgumentParser()
    for field in ('root', 'trace', 'clang', 'targets', 'argv-reader', 'driver-reader',
                  'relinker', 'output'):
        parser.add_argument('--' + field, type=Path, required=True)
    parser.add_argument('--cwd', required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    argv_reader = load(args.argv_reader, 'saved_lld_argv')
    driver_reader = load(args.driver_reader, 'saved_driver_argv')
    relinker = load(args.relinker, 'saved_relinker')
    links = argv_reader.commands(args.trace)[1]
    drivers = driver_reader.saved_drivers(args.trace)
    target_rows = list(csv.DictReader(args.targets.open()))
    if len(target_rows) != 5:
        raise SystemExit('exactly five frozen targets required')
    results = []
    for item in target_rows:
        target = item['target']
        folder = args.output / hashlib.sha256(target.encode()).hexdigest()[:12]
        folder.mkdir(exist_ok=True)
        original = args.root / args.cwd.lstrip('/') / target
        if target not in links or target not in drivers or not original.is_file():
            raise SystemExit(f'missing frozen input: {target}')
        original_link = links[target]
        base = dry_run(args.root, args.cwd, args.clang, drivers[target], False,
                       folder / 'clang-r0-dry-run.local.log')
        candidate = dry_run(args.root, args.cwd, args.clang, drivers[target], True,
                            folder / 'clang-r1-dry-run.local.log')
        baseline_driver_exact = base == original_link
        at = base.index('-lgcc')
        candidate_driver_exact = candidate == base[:at] + HELPER + base[at:]
        row = {'target': target, 'baseline_driver_exact': baseline_driver_exact,
               'candidate_driver_one_variable': candidate_driver_exact}
        if not baseline_driver_exact or not candidate_driver_exact:
            row['status'] = 'DRIVER_ARGV_MISMATCH'
        else:
            rc = relinker.invoke(args.root, args.cwd, folder, base[1:], 'R0')
            r0 = folder / 'R0.elf'
            row['r0_exact'] = rc == 0 and r0.is_file() and sha(r0) == sha(original)
            if not row['r0_exact']:
                row['status'] = 'R0_MISMATCH'
            else:
                rc = relinker.invoke(args.root, args.cwd, folder, candidate[1:], 'R1')
                r1 = folder / 'R1.elf'
                row['candidate_link_success'] = rc == 0 and r1.is_file()
                if row['candidate_link_success']:
                    row['original_sha256'] = sha(original)
                    row['r0_sha256'] = sha(r0)
                    row['r1_sha256'] = sha(r1)
                    row['o1_r1_sha256'] = item['o1_r1_sha256']
                    row['o1_r1_byte_exact'] = row['r1_sha256'] == item['o1_r1_sha256']
                row['status'] = ('PASS' if row.get('o1_r1_byte_exact') else 'R1_MISMATCH')
        results.append(row)
        (args.output / 'progress.local.json').write_text(json.dumps(results, indent=2) + '\n')
        print(f'{len(results)}/5 {row["status"]} {target}', flush=True)
        if row['status'] != 'PASS':
            break
    fields = sorted({field for row in results for field in row})
    with (args.output / 'result.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)


if __name__ == '__main__':
    main()
