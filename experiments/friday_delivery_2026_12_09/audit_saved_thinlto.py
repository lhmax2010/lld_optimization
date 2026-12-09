#!/usr/bin/env python3
"""Summarize a saved two-side ELF record without rebuilding either RPM."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def canonical_exports(record):
    # Section indexes change with layout; they are not part of dynamic ABI.
    return Counter(tuple(symbol[:4]) for symbol in record['exported_symbols'])


def required_versions(record):
    return {symbol[0].rsplit('@', 1)[1] for symbol in record['imported_symbols']
            if '@' in symbol[0]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('saved_elf_json', type=Path)
    parser.add_argument('output_json', type=Path)
    args = parser.parse_args()
    raw = args.saved_elf_json.read_bytes()
    records = json.loads(raw)
    before = records['baseline']['elf']
    after = records['candidate']['elf']
    if set(before) != set(after):
        raise SystemExit('BLOCKED: unpaired ELF paths')
    rows = []
    removed_names = set()
    for path in sorted(before):
        a, b = before[path], after[path]
        removed = list((canonical_exports(a) - canonical_exports(b)).elements())
        added = list((canonical_exports(b) - canonical_exports(a)).elements())
        removed_names.update(symbol[0] for symbol in removed)
        rows.append({
            'path': path,
            'removed': len(removed),
            'removed_weak': sum(symbol[2] == 'WEAK' for symbol in removed),
            'removed_global': sum(symbol[2] == 'GLOBAL' for symbol in removed),
            'removed_func': sum(symbol[1] == 'FUNC' for symbol in removed),
            'removed_object': sum(symbol[1] == 'OBJECT' for symbol in removed),
            'added': len(added),
            'added_global': sum(symbol[2] == 'GLOBAL' for symbol in added),
            'needed_equal': a['needed'] == b['needed'],
            'soname_equal': a['soname'] == b['soname'],
            'version_requirements_equal': required_versions(a) == required_versions(b),
        })
    local_imports = {}
    for side, elfs in (('baseline', before), ('candidate', after)):
        found = [(path, symbol[0]) for path, rec in elfs.items()
                 for symbol in rec['imported_symbols']
                 if symbol[0].split('@', 1)[0] in removed_names]
        local_imports[side] = len(found)
    result = {
        'saved_input_sha256': hashlib.sha256(raw).hexdigest(),
        'paired_elf_count': len(rows),
        'removed_export_entries': sum(row['removed'] for row in rows),
        'removed_unique_names': len(removed_names),
        'removed_weak_entries': sum(row['removed_weak'] for row in rows),
        'removed_global_entries': sum(row['removed_global'] for row in rows),
        'removed_func_entries': sum(row['removed_func'] for row in rows),
        'removed_object_entries': sum(row['removed_object'] for row in rows),
        'added_export_entries': sum(row['added'] for row in rows),
        'local_imports_of_removed_names': local_imports,
        'soname_needed_versions_equal': all(
            row['needed_equal'] and row['soname_equal'] and
            row['version_requirements_equal'] for row in rows),
        'per_elf': rows,
        'scope': 'Only the saved RPM ELF set; external modules, dlsym and SDK consumers are UNKNOWN.',
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
