#!/usr/bin/env python3
"""Implement the PM D-2 allowlist and D-4 static table estimate.

Input is the already verified image rootfs and preflight binding CSV. The
estimate is a proxy, never a measured ELF reduction or an ABI guarantee.
"""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess

from analyze import symbols, section_ranges


def demangle(names):
    names = sorted(names)
    process = subprocess.run(['c++filt', '-n'], input='\n'.join(names) + '\n',
                             text=True, capture_output=True, check=True)
    output = process.stdout.splitlines()
    if len(output) != len(names):
        raise RuntimeError('demangler output count differs')
    return dict(zip(names, output))


def public(raw, pretty):
    if raw.startswith(('grpc_', 'gpr_', 'census', 'upb_', '_upb_',
                       'address_sorting_')):
        return True
    if pretty.startswith(('grpc::', 'grpc_event_engine::')):
        return True
    metadata = ('vtable for ', 'VTT for ', 'typeinfo for ',
                'typeinfo name for ', 'guard variable for ',
                'non-virtual thunk to ', 'virtual thunk to ',
                'covariant return thunk to ')
    return any(pretty.startswith(prefix + namespace)
               for prefix in metadata
               for namespace in ('grpc::', 'grpc_event_engine::'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rootfs', type=Path, required=True)
    parser.add_argument('--preflight', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    census = list(csv.DictReader((args.preflight / 'grpc-elf-census.csv').open()))
    binds = list(csv.DictReader((args.preflight / 'consumer-bindings.csv').open()))
    if len(census) != 23 or len(binds) != 1049:
        raise SystemExit('frozen preflight row count changed')
    exports = {}
    for row in census:
        path = args.rootfs / row['path'].lstrip('/')
        exports[row['path']] = [s[0] for s in symbols(path)
                                if not s[1] and s[4] in ('DEFAULT', 'PROTECTED')]
    unique_exports = set().union(*(set(value) for value in exports.values()))
    names = demangle(unique_exports)
    public_set = {raw for raw, pretty in names.items() if public(raw, pretty)}
    binding_set = {row['symbol'] for row in binds}
    allow = public_set | binding_set
    if binding_set - allow:
        raise AssertionError('binding coverage lost')
    hidden = unique_exports - allow
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'pm-allowlist.txt').write_text('\n'.join(sorted(allow)) + '\n')
    (args.output / 'pm-hidden.txt').write_text('\n'.join(sorted(hidden)) + '\n')
    # Quote raw names so version-script pattern metacharacters are literal.
    # ELF symbol names containing a quote or backslash require manual review.
    if any(re.search(r'["\\\n]', name) for name in allow):
        raise SystemExit('unsupported quoting in ELF name')
    lines = ['{', '  global:'] + ['    "' + name + '";'
             for name in sorted(allow)] + ['  local: *;', '};']
    (args.output / 'pm-allowlist.map').write_text('\n'.join(lines) + '\n')
    rows = []
    for row in census:
        path = row['path']
        hidden_entries = sum(raw in hidden for raw in exports[path])
        rows.append({'path': path, 'export_entries': len(exports[path]),
                     'hidden_entries': hidden_entries,
                     'dynsym_proxy_bytes': 16 * hidden_entries,
                     'gnu_hash_proxy_bytes': 4 * hidden_entries,
                     'combined_proxy_bytes': 20 * hidden_entries})
    with (args.output / 'pm-estimate.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    # Recheck only previously identified direct/package users and other
    # same-name possible users; this is a bounded heuristic, not proof.
    consumers = list(csv.DictReader((args.preflight / 'possible-consumers.csv').open()))
    check_paths = set(exports) | {row['path'] for row in consumers}
    risks = []
    for rel in sorted(check_paths):
        path = args.rootfs / rel.lstrip('/')
        sym = symbols(path)
        lookup_imports = sorted({s[0] for s in sym if s[1]} &
                                {'dlopen', 'dlsym', 'dlvsym'})
        if lookup_imports:
            risks.append((rel, 'lookup_import', ';'.join(lookup_imports)))
        offset, size = section_ranges(path).get('.rodata', (0, 0))
        raw = path.read_bytes()[offset:offset + size] if size else b''
        literals = {s.decode('ascii', 'ignore') for s in
                    re.findall(rb'[\x20-\x7e]{4,}', raw)}
        overlap = literals & hidden
        if overlap:
            risks.append((rel, 'hidden_name_literal', ';'.join(sorted(overlap)[:8])))
    with (args.output / 'pm-lookup-risks.csv').open('w', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(('path', 'kind', 'examples'))
        writer.writerows(risks)
    summary = {'grpc_elf_count': len(census), 'binding_rows': len(binds),
               'public_unique_names': len(public_set),
               'binding_unique_names': len(binding_set),
               'allowlist_unique_names': len(allow),
               'hidden_unique_names': len(hidden),
               'hidden_export_entries': sum(int(x['hidden_entries']) for x in rows),
               'dynsym_proxy_bytes': sum(int(x['dynsym_proxy_bytes']) for x in rows),
               'gnu_hash_proxy_bytes': sum(int(x['gnu_hash_proxy_bytes']) for x in rows),
               'combined_proxy_bytes': sum(int(x['combined_proxy_bytes']) for x in rows),
               'lookup_risk_rows': len(risks),
               'scanned_elf': len(check_paths)}
    (args.output / 'pm-allowlist-summary.json').write_text(
        json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps(summary, sort_keys=True))


if __name__ == '__main__':
    main()
