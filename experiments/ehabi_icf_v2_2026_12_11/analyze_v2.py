#!/usr/bin/env python3
"""Compare original, repaired and v2 ICF on the same SHA-exact saved links."""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--v2-results', type=Path, required=True)
    p.add_argument('--metrics-module', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    spec = importlib.util.spec_from_file_location('d1_metrics', a.metrics_module)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    rows = []
    for item in json.loads(a.manifest.read_text()):
        original_dir = Path(item['results'])
        label = hashlib.sha256((item['component'] + '\0' + item['target']).encode()).hexdigest()[:16]
        v2dir = a.v2_results / label
        original = json.loads((original_dir / 'result.json').read_text())
        v2 = json.loads((v2dir / 'v2-result.json').read_text())
        if (not original['r0_exact'] or sha(original_dir / 'R0.elf') != original['original_sha256']
                or not v2['r0_exact'] or v2['status'] != 'PASS'):
            rows.append({'component': item['component'], 'target': item['target'],
                         'status': 'EXCLUDED_R0_OR_LINK_FAILURE'})
            continue
        files = {arm: original_dir / f'{arm}.elf' for arm in ('R0', 'R1', 'R2', 'R3')}
        files['R4'] = v2dir / 'R4.elf'
        metrics = {arm: helper.metrics(path) for arm, path in files.items()}
        folds = {arm: helper.folds(folder / f'{arm}.stdout') | helper.folds(folder / f'{arm}.stderr')
                 for arm, folder in (('R2', original_dir), ('R3', original_dir), ('R4', v2dir))}
        unwind = subprocess.run(['readelf', '--unwind', str(files['R4'])],
                                capture_output=True, text=True)
        row = {'component': item['component'], 'target': item['target'], 'status': 'PASS',
               'r0_sha256': original['original_sha256'], 'r4_sha256': sha(files['R4']),
               'old_folds': len(folds['R3']), 'repaired_folds': len(folds['R2']),
               'v2_folds': len(folds['R4']),
               'v2_new_vs_old_folds': len(folds['R4'] - folds['R3']),
               'v2_unwind_parse_ok': unwind.returncode == 0}
        for key in ('bytes', 'text', 'exidx', 'extab', 'load_file', 'load_mem'):
            row[f'baseline_{key}'] = metrics['R0'][key]
            for name, arm in (('original', 'R3'), ('repaired', 'R2'), ('v2', 'R4')):
                row[f'{name}_delta_{key}'] = metrics[arm][key] - metrics['R0'][key]
        rows.append(row)
    fields = sorted({key for row in rows for key in row})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    summary = {}
    for component in sorted({r['component'] for r in rows}):
        subset = [r for r in rows if r['component'] == component]
        passed = [r for r in subset if r['status'] == 'PASS']
        result = {'inputs': len(subset), 'passed': len(passed),
                  'r0_or_link_excluded': len(subset) - len(passed)}
        for key in ('old_folds', 'repaired_folds', 'v2_folds', 'v2_new_vs_old_folds',
                    'original_delta_text', 'repaired_delta_text', 'v2_delta_text',
                    'original_delta_load_file', 'repaired_delta_load_file', 'v2_delta_load_file'):
            result[key] = sum(int(r[key]) for r in passed)
        old_save = -result['original_delta_text']
        result['v2_text_saving_retention_percent'] = round(-result['v2_delta_text'] * 100 / old_save, 3) if old_save > 0 else None
        result['repaired_text_saving_retention_percent'] = round(-result['repaired_delta_text'] * 100 / old_save, 3) if old_save > 0 else None
        result['v2_unwind_parse_ok'] = sum(r['v2_unwind_parse_ok'] for r in passed)
        summary[component] = result
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
