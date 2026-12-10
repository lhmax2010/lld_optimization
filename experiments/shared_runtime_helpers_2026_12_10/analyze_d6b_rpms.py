#!/usr/bin/env python3
"""Analyze one GStreamer RPM Candidate against a frozen Baseline payload inventory."""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_csv(path, rows):
    fields = sorted({key for row in rows for key in row})
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def cpio_bytes(rpm):
    process = subprocess.Popen(['rpm2cpio', str(rpm)], stdout=subprocess.PIPE)
    count = 0
    for chunk in iter(lambda: process.stdout.read(1 << 20), b''):
        count += len(chunk)
    process.stdout.close()
    if process.wait():
        raise ValueError('rpm2cpio failed')
    return count


def totals(rows, field):
    x = sum(int(r[field + '_baseline']) for r in rows)
    y = sum(int(r[field + '_candidate']) for r in rows)
    return {'baseline': x, 'candidate': y, 'delta': y - x,
            'percent': round(100 * (y - x) / x, 5) if x else None}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline-raw', type=Path, required=True)
    p.add_argument('--baseline-main-rpm', type=Path, required=True)
    p.add_argument('--candidate-rpms', type=Path, required=True)
    p.add_argument('--elf-reader', type=Path, required=True)
    p.add_argument('--archive-symbols', type=Path, required=True)
    p.add_argument('--d6-relink-csv', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('frozen_elf_reader', a.elf_reader)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    baseline = json.loads(a.baseline_raw.read_text())['baseline']
    archive = set(json.loads(a.archive_symbols.read_text()))
    d6 = {Path(r['target']).name: r for r in csv.DictReader(a.d6_relink_csv.open())}
    candidate_rpms = {p.name: p for p in a.candidate_rpms.glob('*.rpm')}
    if set(baseline['rpms']) != set(candidate_rpms) or len(candidate_rpms) != 32:
        raise SystemExit('RPM name/count mismatch')
    candidate = {}
    for rpm in sorted(candidate_rpms.values()):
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
                raise SystemExit('duplicate ELF payload path')
            record = reader.elf_record(file)
            record['rpm'] = rpm.name
            record['local_extracted_path'] = str(file)
            candidate[path] = record
    old = baseline['elf']
    if set(old) != set(candidate) or len(candidate) != 157:
        raise SystemExit(f'ELF path/count mismatch: baseline={len(old)} candidate={len(candidate)}')
    rows = []
    for path in sorted(old):
        x, y = old[path], candidate[path]
        expected = d6.get(Path(path).name)
        if expected is None:
            raise SystemExit('D6 R1 target missing for payload ELF')
        before = Counter(tuple(s) for s in x['imported_symbols'])
        after = Counter(tuple(s) for s in y['imported_symbols'])
        added, removed = after - before, before - after
        is_helper = lambda sym: '@GCC_' in sym[0] or sym[0].split('@', 1)[0] in archive
        other_added = sorted(s[0] for s in added.elements() if not is_helper(s))
        other_removed = sorted(s[0] for s in removed.elements() if not is_helper(s))
        exports_equal = Counter(tuple(s) for s in x['exported_symbols']) == Counter(tuple(s) for s in y['exported_symbols'])
        needed_equal = Counter(x['needed']) == Counter(y['needed'])
        needed_order_equal = x['needed'] == y['needed']
        soname_equal = x['soname'] == y['soname']
        security_keys = ('has_gnu_relro', 'has_exec_stack', 'has_wx_load', 'has_textrel')
        segment_signature = lambda rec: [(s['type'], s['flags'], s['align']) for s in rec['segments']]
        security_equal = (all(x[k] == y[k] for k in security_keys)
                          and x['dynamic_flags'] == y['dynamic_flags']
                          and segment_signature(x) == segment_signature(y))
        unwind = subprocess.run(['readelf', '--unwind', y['local_extracted_path']], capture_output=True, text=True)
        row = {'path': path, 'rpm': y['rpm'], 'sha256_baseline': x['sha256'], 'sha256_candidate': y['sha256'],
               'exports_equal': exports_equal, 'needed_equal': needed_equal,
               'needed_order_equal': needed_order_equal, 'soname_equal': soname_equal,
               'security_equal': security_equal, 'candidate_unwind_parse_ok': unwind.returncode == 0,
               'other_imports_added': ';'.join(other_added), 'other_imports_removed': ';'.join(other_removed),
               'helper_added': sum(n for s, n in added.items() if is_helper(s)),
               'helper_removed': sum(n for s, n in removed.items() if is_helper(s)),
               'helper_imports_baseline': sum(n for s, n in before.items() if is_helper(s)),
               'helper_imports_candidate': sum(n for s, n in after.items() if is_helper(s)),
               'gcc_version_imports_baseline': ';'.join(sorted({s[0].split('@', 1)[1]
                                                                 for s in before if '@GCC_' in s[0]})),
               'gcc_version_imports_candidate': ';'.join(sorted({s[0].split('@', 1)[1]
                                                                  for s in after if '@GCC_' in s[0]})),
               'new_libgcc_s': 'libgcc_s.so.1' not in x['needed'] and 'libgcc_s.so.1' in y['needed']}
        for key, before_n, after_n in (
            ('elf_bytes', x['bytes'], y['bytes']),
            ('text', x['sections']['.text'], y['sections']['.text']),
            ('load_file_bytes', x['load_filesz_sum'], y['load_filesz_sum']),
            ('exidx', x['sections']['.ARM.exidx'], y['sections']['.ARM.exidx']),
            ('rel_plt', x['sections']['.rel.plt'], y['sections']['.rel.plt']),
        ):
            row[key + '_baseline'] = before_n
            row[key + '_candidate'] = after_n
            row[key + '_delta'] = after_n - before_n
        row['matches_d6_r1_text'] = row['text_candidate'] == int(expected['text_r1'])
        row['matches_d6_r1_load_file_bytes'] = row['load_file_bytes_candidate'] == int(expected['load_file_bytes_r1'])
        row['matches_d6_r1_helper_import_count'] = row['helper_imports_candidate'] == int(expected['helper_imports_r1'])
        rows.append(row)
    rpm_rows = []
    for name in sorted(candidate_rpms):
        x = baseline['rpms'][name]
        y = candidate_rpms[name]
        rpm_rows.append({'rpm': name, 'bytes_baseline': x['bytes'], 'bytes_candidate': y.stat().st_size,
                         'bytes_delta': y.stat().st_size - x['bytes'],
                         'sha256_baseline': x['sha256'], 'sha256_candidate': sha(y)})
    write_csv(a.output / 'elf-comparison.csv', rows)
    write_csv(a.output / 'rpm-comparison.csv', rpm_rows)
    main_name = 'gstreamer-1.24.11-42.armv7l.rpm'
    main_rpm = candidate_rpms[main_name]
    runtime = [r for r in rpm_rows if not any(t in r['rpm'] for t in ('-debuginfo-', '-debugsource-', '-devel-'))]
    debug = [r for r in rpm_rows if '-debuginfo-' in r['rpm']]
    metrics = {'elf_count': len(rows), 'rpm_count': len(rpm_rows),
               'elf_bytes': totals(rows, 'elf_bytes'), 'text': totals(rows, 'text'),
               'load_file_bytes': totals(rows, 'load_file_bytes'), 'exidx': totals(rows, 'exidx'),
               'rel_plt': totals(rows, 'rel_plt'),
               'rpm_main': totals([r for r in rpm_rows if r['rpm'] == main_name], 'bytes'),
               'rpm_runtime': totals(runtime, 'bytes'), 'rpm_debuginfo': totals(debug, 'bytes'),
               'rpm_all': totals(rpm_rows, 'bytes'),
               'runtime_rpm_count': len(runtime), 'debuginfo_rpm_count': len(debug),
               'main_cpio_baseline_bytes': cpio_bytes(a.baseline_main_rpm),
               'main_cpio_candidate_bytes': cpio_bytes(main_rpm),
               'exports_equal_count': sum(r['exports_equal'] for r in rows),
               'needed_equal_count': sum(r['needed_equal'] for r in rows),
               'needed_order_equal_count': sum(r['needed_order_equal'] for r in rows),
               'soname_equal_count': sum(r['soname_equal'] for r in rows),
               'security_equal_count': sum(r['security_equal'] for r in rows),
               'candidate_unwind_parse_ok_count': sum(r['candidate_unwind_parse_ok'] for r in rows),
               'only_raise_removed_count': sum(r['other_imports_removed'] == 'raise@GLIBC_2.4' and not r['other_imports_added'] for r in rows),
               'unexpected_nonhelper_import_count': sum(bool(r['other_imports_added']) or r['other_imports_removed'] not in ('', 'raise@GLIBC_2.4') for r in rows),
               'new_libgcc_s_count': sum(r['new_libgcc_s'] for r in rows),
               'helper_imports_added': sum(r['helper_added'] for r in rows)}
    metrics['d6_r1_text_match_count'] = sum(r['matches_d6_r1_text'] for r in rows)
    metrics['d6_r1_load_file_bytes_match_count'] = sum(r['matches_d6_r1_load_file_bytes'] for r in rows)
    metrics['d6_r1_helper_import_count_match_count'] = sum(r['matches_d6_r1_helper_import_count'] for r in rows)
    metrics['helper_imports_baseline'] = sum(r['helper_imports_baseline'] for r in rows)
    metrics['helper_imports_candidate'] = sum(r['helper_imports_candidate'] for r in rows)
    metrics['gcc_versions_baseline'] = sorted({name for r in rows for name in r['gcc_version_imports_baseline'].split(';') if name})
    metrics['gcc_versions_candidate'] = sorted({name for r in rows for name in r['gcc_version_imports_candidate'].split(';') if name})
    (a.output / 'summary.json').write_text(json.dumps(metrics, indent=2) + '\n')
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
