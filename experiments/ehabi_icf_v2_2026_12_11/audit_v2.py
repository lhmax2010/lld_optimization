#!/usr/bin/env python3
"""Run the saved D2 input-level signature rules over v2 fold logs."""
import argparse
import csv
import importlib.util
import json
from pathlib import Path
import struct


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--audit-module', type=Path, required=True)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    spec = importlib.util.spec_from_file_location('d2_input_audit', a.audit_module)
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    rows = []
    for item in json.loads(a.manifest.read_text()):
        folder = Path(item['results'])
        pairs = audit.parse_fold_log(folder / 'R4.stdout') + audit.parse_fold_log(folder / 'R4.stderr')
        for selected, removed in pairs:
            if not audit.split_description(removed)[1].startswith('.text'):
                continue
            try:
                left, left_reason = audit.read_signature(Path(item['root']), item['cwd'], selected)
                right, right_reason = audit.read_signature(Path(item['root']), item['cwd'], removed)
                if left[0] == right[0] == 'GENERATED_CANTUNWIND':
                    status = 'NO_EXIDX_BOTH'
                elif (left == right or
                      (left[0] == 'GENERATED_CANTUNWIND' and right == ('CANTUNWIND', None)) or
                      (right[0] == 'GENERATED_CANTUNWIND' and left == ('CANTUNWIND', None))):
                    status = 'SAME'
                else:
                    status = 'DIFFERENT'
                reason = f'selected={left_reason}; removed={right_reason}'
            except (audit.ParseError, OSError, struct.error, ValueError) as exc:
                status, reason = 'UNPARSEABLE', str(exc)
            rows.append({'component': item['component'], 'target': item['target'],
                         'selected': selected, 'removed': removed, 'status': status,
                         'reason': reason})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    counts = {status: sum(row['status'] == status for row in rows)
              for status in ('SAME', 'DIFFERENT', 'NO_EXIDX_BOTH', 'UNPARSEABLE')}
    print(json.dumps({'folds': len(rows), 'counts': counts,
                      'extab_pairs': sum('extab' in row['reason'] for row in rows)}, indent=2))


if __name__ == '__main__':
    main()
