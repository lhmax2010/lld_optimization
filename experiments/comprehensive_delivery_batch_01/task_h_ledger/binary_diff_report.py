#!/usr/bin/env python3
"""Non-blocking digest of existing ELF pair CSVs; no ELF rescanning or gates."""
import argparse
import collections
import csv
import hashlib
from pathlib import Path


def number(row, names):
    for name in names:
        if name in row and row[name] not in ('', None):
            try:
                return int(row[name])
            except ValueError:
                pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pair_csv', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--label', required=True)
    args = ap.parse_args()
    with args.pair_csv.open(newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit('empty pair CSV')
    comparable = []
    unknown = []
    for row in rows:
        delta = number(row, ('delta_elf_bytes', 'bytes_delta'))
        (comparable if delta is not None else unknown).append((row, delta))
    decreased = sorted((x for x in comparable if x[1] < 0), key=lambda x: x[1])
    increased = sorted((x for x in comparable if x[1] > 0), key=lambda x: -x[1])
    statuses = collections.Counter(r.get('pair_status', r.get('status', 'UNKNOWN')) for r in rows)
    source = collections.Counter(r.get('source_equal', 'NOT_RECORDED') for r in rows)
    note = ('Size differences are observations only. Check source, dependency, build input, ABI, '
            'runtime and security evidence before causal attribution or promotion.')
    lines = [f'# LLVM Binary Difference Report: {args.label}', '',
             f'Input SHA-256: `{hashlib.sha256(args.pair_csv.read_bytes()).hexdigest()}`.',
             f'Rows: {len(rows)}; numeric pairs: {len(comparable)}; unknown: {len(unknown)}.',
             f'Pair status: {dict(statuses)}.', f'Source identity field: {dict(source)}.',
             f'ELF delta sum over numeric pairs: {sum(x[1] for x in comparable):+,} B.',
             '', f'**Non-blocking diagnostic.** {note}', '']
    for title, group in [('Largest decreases', decreased), ('Largest increases', increased)]:
        lines += [f'## {title}', '', '| Path | Package | ELF delta (B) |', '|---|---|---:|']
        for row, delta in group[:15]:
            lines.append(f"| `{row.get('path', 'UNKNOWN')}` | {row.get('package', row.get('rpm_a', 'UNKNOWN'))} | {delta:+,} |")
        if not group:
            lines.append('| None | | 0 |')
        lines.append('')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text('\n'.join(lines))
    print(args.output)


if __name__ == '__main__':
    main()
