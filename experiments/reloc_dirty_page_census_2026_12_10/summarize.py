#!/usr/bin/env python3
"""Publish selected, path-level summaries from the local M1 census CSV."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path


def write(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def number(row, key):
    return int(row.get(key) or 0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--raw-csv', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    rows = list(csv.DictReader(a.raw_csv.open()))
    if len(rows) != 2837:
        raise SystemExit('expected the exact 2837-ELF Baseline census')
    a.output.mkdir(parents=True, exist_ok=True)
    top_fields = ('path', 'rpm', 'writable_load_pages', 'relro_writable_pages',
                  'eager_reloc_target_pages', 'eager_relro_target_pages',
                  'relative_pages', 'symbol_pages', 'jump_pages',
                  'exclusive_relative_pages', 'exclusive_symbol_pages',
                  'data_pages', 'bss_pages', 'g0_identity', 'g0_mapped_processes')
    top = sorted(rows, key=lambda r: -number(r, 'eager_reloc_target_pages'))[:30]
    write(a.output / 'top30-static.csv', [{k: r[k] for k in top_fields} for r in top])
    matched = [r for r in rows if r['g0_identity'] == 'MATCH']
    matched_fields = ('path', 'g0_mapped_processes', 'g0_private_dirty_kib',
                      'eager_reloc_target_pages', 'eager_relro_target_pages',
                      'weighted_eager_page_exposure', 'exclusive_relative_pages',
                      'exclusive_symbol_pages', 'writable_load_pages')
    write(a.output / 'g0-exact-matches.csv', [{k: r[k] for k in matched_fields} for r in matched])
    unmatched = [r for r in rows if number(r, 'g0_mapped_processes') and r['g0_identity'] != 'MATCH']
    write(a.output / 'g0-unmatched-paths.csv', [
        {'path': r['path'], 'identity_status': r['g0_identity']}
        for r in unmatched])
    totals = {key: sum(number(r, key) for r in rows) for key in (
        'writable_load_pages', 'relro_writable_pages', 'reloc_target_pages_all',
        'eager_reloc_target_pages', 'relative_pages', 'symbol_pages',
        'jump_pages', 'other_pages', 'exclusive_relative_pages',
        'exclusive_symbol_pages', 'data_pages', 'bss_pages',
        'data_bss_overlap_pages', 'relative_targets', 'symbol_targets',
        'jump_targets', 'other_targets')}
    summary = {
        'elf_count': len(rows), 'status_counts': dict(Counter(r['status'] for r in rows)),
        'static_page_incidence_totals': totals,
        'g0_identity_counts_for_mapped_paths': dict(Counter(
            r['g0_identity'] for r in rows if number(r, 'g0_mapped_processes'))),
        'g0_exact_weighted_eager_page_exposure': sum(number(r, 'weighted_eager_page_exposure') for r in matched),
        'g0_exact_observed_private_dirty_kib': sum(number(r, 'g0_private_dirty_kib') for r in matched),
        'g0_path_only_unmatched_weighted_eager_page_exposure': sum(
            number(r, 'weighted_eager_page_exposure') for r in unmatched),
        'g0_exact_weighted_exclusive_symbol_pages': sum(
            number(r, 'weighted_symbol_only_page_ceiling') for r in matched),
        'g0_exact_weighted_exclusive_relative_pages': sum(
            number(r, 'weighted_relative_only_page_ceiling') for r in matched),
    }
    (a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
