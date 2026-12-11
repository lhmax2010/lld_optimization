#!/usr/bin/env python3
"""Regenerate D-2/D-4 version map from a freshly built gRPC Baseline.

The consumer model remains the frozen image evidence. The caller supplies
private extraction paths; only symbol names and aggregate counts are output.
"""
import argparse
import csv
import json
from pathlib import Path
import re

from analyze import symbols, section_ranges
from pm_allowlist import demangle, public


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline-root', type=Path, required=True)
    p.add_argument('--image-root', type=Path)
    p.add_argument('--preflight', type=Path, required=True)
    p.add_argument('--previous-map', type=Path, required=True)
    p.add_argument('--baseline-image-comparison', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    census = list(csv.DictReader((a.preflight / 'grpc-elf-census.csv').open()))
    bindings = list(csv.DictReader((a.preflight / 'consumer-bindings.csv').open()))
    if len(census) != 23 or len(bindings) != 1049:
        raise ValueError('frozen input row count changed')
    exports = {}
    for row in census:
        path = a.baseline_root / row['path'].lstrip('/')
        exports[row['path']] = [s[0] for s in symbols(path)
                                if not s[1] and s[4] in ('DEFAULT', 'PROTECTED')]
    all_exports = set().union(*(set(x) for x in exports.values()))
    pretty = demangle(all_exports)
    public_names = {name for name, demangled in pretty.items()
                    if public(name, demangled)}
    binding_names = {row['symbol'] for row in bindings}
    allow = public_names | binding_names
    hidden = all_exports - allow
    if any(re.search(r'["\\\n]', name) for name in allow):
        raise ValueError('unsupported symbol name in version map')
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / 'd10-allowlist.txt').write_text('\n'.join(sorted(allow)) + '\n')
    (a.output / 'd10-allowlist.map').write_text(
        '\n'.join(['{', '  global:'] + ['    "' + x + '";' for x in sorted(allow)]
                  + ['  local: *;', '};']) + '\n')
    old = set(a.previous_map.read_text().splitlines())
    (a.output / 'd10-added-names.txt').write_text('\n'.join(sorted(allow - old)) + '\n')
    (a.output / 'd10-removed-names.txt').write_text('\n'.join(sorted(old - allow)) + '\n')
    rows = []
    for row in census:
        path = row['path']
        entries = exports[path]
        count = sum(x in hidden for x in entries)
        rows.append(dict(path=path, baseline_exports=len(entries),
                         hidden_entries=count, dynsym_proxy_bytes=16 * count,
                         gnu_hash_proxy_bytes=4 * count))
    with (a.output / 'd10-estimate.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    comparison = list(csv.DictReader(a.baseline_image_comparison.open()))
    previous_hidden = set((a.preflight / 'pm-hidden.txt').read_text().splitlines())
    previous_summary = json.loads((a.preflight / 'pm-allowlist-summary.json').read_text())
    prior_risks = list(csv.DictReader((a.preflight / 'pm-lookup-risks.csv').open()))
    exact = (len(comparison) == 23 and all(x['sha_equal'] == 'True' for x in comparison))
    reuse_risk = (exact and hidden == previous_hidden and
                  previous_summary['scanned_elf'] == 37 and
                  previous_summary['lookup_risk_rows'] == 0 and not prior_risks)
    risks = []
    if not reuse_risk:
        # A changed hidden set requires a fresh bounded scan of the new
        # Baseline libraries and frozen image consumers. Strings are heuristic.
        if a.image_root is None:
            raise ValueError('image-root required when exact risk reuse fails')
        possible = list(csv.DictReader((a.preflight / 'possible-consumers.csv').open()))
        for rel in sorted(set(exports) | {row['path'] for row in possible}):
            root = a.baseline_root if rel in exports else a.image_root
            path = root / rel.lstrip('/')
            imports = {s[0] for s in symbols(path) if s[1]}
            lookups = sorted(imports & {'dlopen', 'dlsym', 'dlvsym'})
            if lookups:
                risks.append(dict(path=rel, kind='lookup_import', examples=';'.join(lookups)))
            offset, size = section_ranges(path).get('.rodata', (0, 0))
            raw = path.read_bytes()[offset:offset + size] if size else b''
            literals = {x.decode('ascii', 'ignore') for x in re.findall(rb'[\x20-\x7e]{4,}', raw)}
            overlap = literals & hidden
            if overlap:
                risks.append(dict(path=rel, kind='hidden_name_literal',
                                  examples=';'.join(sorted(overlap)[:8])))
    with (a.output / 'd10-lookup-risks.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['path', 'kind', 'examples'],
                                lineterminator='\n')
        writer.writeheader()
        writer.writerows(risks)
    summary = dict(baseline_elf=len(census), binding_rows=len(bindings),
                   baseline_unique_exports=len(all_exports),
                   public_names=len(public_names), binding_names=len(binding_names),
                   allowlist_names=len(allow), hidden_unique_names=len(hidden),
                   added_vs_previous=len(allow - old), removed_vs_previous=len(old - allow),
                   dynsym_proxy_bytes=sum(r['dynsym_proxy_bytes'] for r in rows),
                   gnu_hash_proxy_bytes=sum(r['gnu_hash_proxy_bytes'] for r in rows),
                   lookup_risks=len(risks), risk_reused_exact=reuse_risk)
    (a.output / 'd10-allowlist-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, sort_keys=True))


if __name__ == '__main__':
    main()
