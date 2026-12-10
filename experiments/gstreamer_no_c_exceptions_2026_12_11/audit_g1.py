#!/usr/bin/env python3
"""Compare GStreamer C-only exception flag build with the frozen RPM baseline.

Pass local input paths on the command line. Output contains target-relative paths only.
"""
import argparse
from collections import Counter
import csv
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_csv(path, rows):
    with path.open('w', newline='') as stream:
        fields = sorted({key for row in rows for key in row})
        writer = csv.DictWriter(stream, fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def unwind_counts(path):
    run = subprocess.run(['readelf', '--unwind', str(path)], capture_output=True, text=True)
    if run.returncode:
        return {'parse_ok': False}
    words = [match.group(1) for line in run.stdout.splitlines()
             if (match := re.match(r'^0x[0-9a-fA-F]+: (0x[0-9a-fA-F]+|@0x[0-9a-fA-F]+)(?:\s|$)', line))]
    return {'parse_ok': True, 'entries': len(words),
            'cantunwind': sum(word == '0x1' for word in words),
            'inline': sum(word.startswith('0x') and int(word, 16) & 0x80000000 != 0 for word in words),
            'extab': sum(word.startswith('@') for word in words)}


def remove_one_added(base, candidate):
    if len(candidate) != len(base) + 1:
        return False
    for at, arg in enumerate(candidate):
        if arg == '-fno-exceptions' and candidate[:at] + candidate[at + 1:] == base:
            return True
    return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline-raw', type=Path, required=True)
    p.add_argument('--baseline-extracted', type=Path, required=True)
    p.add_argument('--baseline-main-rpm', type=Path, required=True)
    p.add_argument('--baseline-trace', type=Path, required=True)
    p.add_argument('--candidate-trace', type=Path, required=True)
    p.add_argument('--candidate-rpms', type=Path, required=True)
    p.add_argument('--reader', type=Path, required=True)
    p.add_argument('--argv-reader', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    reader = load_module(a.reader, 'frozen_elf_reader')
    argv_reader = load_module(a.argv_reader, 'frozen_argv_reader')
    ca, la = argv_reader.commands(a.baseline_trace)
    cb, lb = argv_reader.commands(a.candidate_trace)
    common_c, common_l = set(ca) & set(cb), set(la) & set(lb)
    c_targets = {target for target, argv in ca.items()
                 if Path(argv[argv.index('-c') + 1]).suffix == '.c'}
    cpp_targets = set(ca) - c_targets
    argv_summary = {
        'baseline_compiles': len(ca), 'candidate_compiles': len(cb),
        'paired_c_compiles': len(c_targets & common_c),
        'paired_cpp_compiles': len(cpp_targets & common_c),
        'missing_compiles': len(set(ca) - set(cb)),
        'new_compiles': len(set(cb) - set(ca)),
        'c_only_one_added_flag': sum(remove_one_added(ca[t], cb[t]) for t in c_targets & common_c),
        'cpp_exact': sum(ca[t] == cb[t] for t in cpp_targets & common_c),
        'baseline_links': len(la), 'candidate_links': len(lb),
        'paired_links': len(common_l),
        'link_exact': sum(la[t] == lb[t] for t in common_l),
        'missing_links': len(set(la) - set(lb)),
        'new_links': len(set(lb) - set(la)),
    }
    rpms = {rpm.name: rpm for rpm in a.candidate_rpms.glob('*.rpm')}
    frozen = json.loads(a.baseline_raw.read_text())['baseline']
    if set(rpms) != set(frozen['rpms']) or len(rpms) != 32:
        raise SystemExit('RPM name/count mismatch')
    candidate = {}
    for rpm in sorted(rpms.values()):
        if any(token in rpm.name for token in ('-debuginfo-', '-debugsource-', '-devel-')):
            continue
        extracted = a.output / 'extracted' / rpm.stem
        if not extracted.exists():
            reader.unpack_rpm(rpm, extracted)
        for file in sorted(extracted.rglob('*')):
            if file.is_symlink() or not file.is_file():
                continue
            with file.open('rb') as stream:
                if stream.read(4) != b'\x7fELF':
                    continue
            path = str(file.relative_to(extracted))
            if path in candidate:
                raise SystemExit('duplicate target-relative ELF path')
            record = reader.elf_record(file)
            record['rpm'] = rpm.name
            record['local_path'] = file
            candidate[path] = record
    if set(candidate) != set(frozen['elf']) or len(candidate) != 157:
        raise SystemExit('ELF path/count mismatch')
    rows = []
    for path in sorted(candidate):
        x, y = frozen['elf'][path], candidate[path]
        baseline_file = a.baseline_extracted / Path(x['rpm']).stem / path
        ux, uy = unwind_counts(baseline_file), unwind_counts(y['local_path'])
        row = {'path': path, 'rpm': y['rpm'], 'baseline_sha256': x['sha256'],
               'candidate_sha256': y['sha256'],
               'soname_equal': x['soname'] == y['soname'],
               'needed_order_equal': x['needed'] == y['needed'],
               'needed_set_equal': set(x['needed']) == set(y['needed']),
               'libgcc_s_removed': 'libgcc_s.so.1' in x['needed'] and 'libgcc_s.so.1' not in y['needed'],
               'exports_equal': Counter(tuple(s[:4]) for s in x['exported_symbols']) == Counter(tuple(s[:4]) for s in y['exported_symbols']),
               'imports_equal': Counter(tuple(s[:4]) for s in x['imported_symbols']) == Counter(tuple(s[:4]) for s in y['imported_symbols']),
               'personality_imports_baseline': ';'.join(sorted({sym[0] for sym in x['imported_symbols'] if 'personality' in sym[0]})),
               'personality_imports_candidate': ';'.join(sorted({sym[0] for sym in y['imported_symbols'] if 'personality' in sym[0]})),
               'security_equal': all(x[key] == y[key] for key in ('has_gnu_relro', 'has_exec_stack', 'has_wx_load', 'has_textrel', 'dynamic_flags')),
               'unwind_parse_ok': ux['parse_ok'] and uy['parse_ok']}
        for name, bx, cy in (
            ('elf_bytes', x['bytes'], y['bytes']),
            ('text', x['sections']['.text'], y['sections']['.text']),
            ('exidx', x['sections']['.ARM.exidx'], y['sections']['.ARM.exidx']),
            ('extab', x['sections']['.ARM.extab'], y['sections']['.ARM.extab']),
            ('load_file_bytes', x['load_filesz_sum'], y['load_filesz_sum'])):
            row[name + '_baseline'] = bx
            row[name + '_candidate'] = cy
            row[name + '_delta'] = cy - bx
        for name in ('entries', 'cantunwind', 'inline', 'extab'):
            row['unwind_' + name + '_baseline'] = ux.get(name, -1)
            row['unwind_' + name + '_candidate'] = uy.get(name, -1)
            row['unwind_' + name + '_delta'] = uy.get(name, -1) - ux.get(name, -1)
        rows.append(row)
    write_csv(a.output / 'elf-comparison.csv', rows)
    rpm_rows = []
    for name, rpm in sorted(rpms.items()):
        x = frozen['rpms'][name]['bytes']
        rpm_rows.append({'rpm': name, 'baseline_bytes': x, 'candidate_bytes': rpm.stat().st_size,
                         'delta_bytes': rpm.stat().st_size - x,
                         'baseline_sha256': frozen['rpms'][name]['sha256'],
                         'candidate_sha256': reader.sha(rpm)})
    write_csv(a.output / 'rpm-comparison.csv', rpm_rows)
    main_name = 'gstreamer-1.24.11-42.armv7l.rpm'
    runtime = [r for r in rpm_rows if not any(t in r['rpm'] for t in ('-debuginfo-', '-debugsource-', '-devel-'))]
    def aggregate(table, base, candidate):
        before, after = sum(r[base] for r in table), sum(r[candidate] for r in table)
        return {'baseline': before, 'candidate': after, 'delta': after - before,
                'percent': round(100 * (after - before) / before, 5) if before else None}
    summary = {'argv': argv_summary, 'elf_count': len(rows), 'rpm_count': len(rpm_rows),
               'runtime_rpm_count': len(runtime),
               'elf_bytes': aggregate(rows, 'elf_bytes_baseline', 'elf_bytes_candidate'),
               'text': aggregate(rows, 'text_baseline', 'text_candidate'),
               'exidx': aggregate(rows, 'exidx_baseline', 'exidx_candidate'),
               'extab': aggregate(rows, 'extab_baseline', 'extab_candidate'),
               'load_file_bytes': aggregate(rows, 'load_file_bytes_baseline', 'load_file_bytes_candidate'),
               'main_rpm': aggregate([r for r in rpm_rows if r['rpm'] == main_name], 'baseline_bytes', 'candidate_bytes'),
               'runtime_rpms': aggregate(runtime, 'baseline_bytes', 'candidate_bytes'),
               'all_rpms': aggregate(rpm_rows, 'baseline_bytes', 'candidate_bytes'),
               'abi': {key: sum(r[key] for r in rows) for key in ('soname_equal', 'needed_order_equal', 'needed_set_equal', 'libgcc_s_removed', 'exports_equal', 'imports_equal', 'security_equal', 'unwind_parse_ok')},
               'personality_import_changed': sum(r['personality_imports_baseline'] != r['personality_imports_candidate'] for r in rows)}
    def cpio_bytes(path):
        proc = subprocess.Popen(['rpm2cpio', str(path)], stdout=subprocess.PIPE)
        total = 0
        for chunk in iter(lambda: proc.stdout.read(1 << 20), b''):
            total += len(chunk)
        proc.stdout.close()
        if proc.wait():
            raise ValueError('rpm2cpio failed')
        return total
    summary['main_cpio_baseline'] = cpio_bytes(a.baseline_main_rpm)
    summary['main_cpio_candidate'] = cpio_bytes(rpms[main_name])
    (a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
