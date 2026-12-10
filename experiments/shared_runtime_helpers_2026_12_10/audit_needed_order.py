#!/usr/bin/env python3
"""Audit saved D6 exact relinks against D6b RPM payload; no relink is run."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess


def needed(path):
    text = subprocess.check_output(['readelf', '-dW', str(path)], text=True)
    return [line.split('[', 1)[1].split(']', 1)[0] for line in text.splitlines()
            if '(NEEDED)' in line]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--d6-csv', type=Path, required=True)
    p.add_argument('--d6-results', type=Path, required=True)
    p.add_argument('--d6b-elf-csv', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    d6b = {Path(r['path']).name: r for r in csv.DictReader(a.d6b_elf_csv.open())}
    rows = []
    for source in csv.DictReader(a.d6_csv.open()):
        target = source['target']
        directory = a.d6_results / hashlib.sha256(target.encode()).hexdigest()[:12]
        result = json.loads((directory / 'result.json').read_text())
        r0, r1 = directory / 'R0.elf', directory / 'R1.elf'
        r0_exact = (result['r0_exact'] and sha(r0) == result['original_sha256']
                    and source['r0_exact'] == 'True')
        if not r0_exact:
            rows.append({'target': target, 'r0_exact': False, 'status': 'EXCLUDED_R0_MISMATCH'})
            continue
        old, new = needed(r0), needed(r1)
        packaged = d6b[Path(target).name]
        rows.append({'target': target, 'r0_exact': True,
                     'r0_sha256': sha(r0), 'r1_sha256': sha(r1),
                     'needed_order_equal': old == new,
                     'needed_set_equal': sorted(old) == sorted(new),
                     'needed_r0': ';'.join(old), 'needed_r1': ';'.join(new),
                     'r1_text_matches_rpm': int(source['text_r1']) == int(packaged['text_candidate']),
                     'r1_load_matches_rpm': int(source['load_file_bytes_r1']) == int(packaged['load_file_bytes_candidate']),
                     'r1_helper_import_count_matches_rpm': int(source['helper_imports_r1']) == int(packaged['helper_imports_candidate']),
                     'text_delta_bytes': source['text_delta'],
                     'load_delta_bytes': source['load_file_bytes_delta'],
                     'helper_imports_r1': source['helper_imports_r1'], 'status': 'AUDITED'})
    a.output.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for row in rows for k in row})
    with a.output.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({'rows': len(rows), 'r0_mismatch_excluded': sum(r['status'] != 'AUDITED' for r in rows),
                      'needed_order_equal': sum(r.get('needed_order_equal', False) for r in rows),
                      'needed_set_equal': sum(r.get('needed_set_equal', False) for r in rows),
                      'text_rpm_match': sum(r.get('r1_text_matches_rpm', False) for r in rows),
                      'load_rpm_match': sum(r.get('r1_load_matches_rpm', False) for r in rows),
                      'helper_rpm_match': sum(r.get('r1_helper_import_count_matches_rpm', False) for r in rows)}, indent=2))


if __name__ == '__main__':
    main()
