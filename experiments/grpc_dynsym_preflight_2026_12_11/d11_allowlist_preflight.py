#!/usr/bin/env python3
"""D-11 mechanical allowlist and one-shot static resolution preflight.

The image side reuses the frozen breadth-first binding model.  Private
same-name gRPC copies without a DT_NEEDED path to this package are excluded.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re

from analyze import symbols


def parse_link_argv(trace):
    rows = []
    for line in trace.open(errors='replace'):
        if 'execve("/usr/bin/ld.lld"' not in line or not line.rstrip().endswith('= 0'):
            continue
        pos = line.index('[', line.index('execve('))
        argv, _ = json.JSONDecoder().raw_decode(line[pos:])
        output = argv[argv.index('-o') + 1] if '-o' in argv else None
        rows.append((output, argv))
    if len(rows) != 45:
        raise ValueError('expected exactly 45 Baseline LLD execve rows')
    return rows


def exported(path):
    return [s[0] for s in symbols(path)
            if not s[1] and s[4] in ('DEFAULT', 'PROTECTED')]


def imported(path):
    return {s[0] for s in symbols(path) if s[1]}


def write_csv(path, rows, fields):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--trace', type=Path, required=True)
    p.add_argument('--build-dir', type=Path, required=True)
    p.add_argument('--package-root', type=Path, required=True)
    p.add_argument('--consumer-root', type=Path, required=True)
    p.add_argument('--preflight', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    census = list(csv.DictReader((a.preflight / 'grpc-elf-census.csv').open()))
    possible = list(csv.DictReader((a.preflight / 'possible-consumers.csv').open()))
    bindings = list(csv.DictReader((a.preflight / 'consumer-bindings.csv').open()))
    if (len(census), len(possible), len(bindings)) != (23, 14, 1049):
        raise ValueError('frozen image scope changed')
    original = set((a.preflight / 'd10-allowlist.txt').read_text().splitlines())
    links = parse_link_argv(a.trace)
    image_names = {Path(r['path']).name for r in census}
    package_exports = {}
    extras = {}
    for row in census:
        package_exports[row['path']] = exported(a.package_root / row['path'].lstrip('/'))
    for output, argv in links:
        if '-shared' not in argv or not output:
            continue
        path = a.build_dir / output
        if Path(output).name not in image_names:
            if not path.is_file():
                raise ValueError('non-image shared link output is missing')
            extras[Path(output).name] = exported(path)
    if not extras:
        raise ValueError('no extra package shared library discovered')
    provider_names = set().union(*(set(x) for x in package_exports.values()),
                                  *(set(x) for x in extras.values()))
    package_stems = {Path(x).name.split('.so', 1)[0][3:]
                     for x in list(package_exports) + list(extras)}

    # Rule (a): keep every dynamic export from non-image package DSOs.
    source_a = set().union(*(set(x) for x in extras.values()))
    # Rule (b): retain package-provided imports from all 45 LLD outputs.
    source_b = set()
    link_data = []
    for index, (output, argv) in enumerate(links, 1):
        path = a.build_dir / output if output else None
        present = bool(path and path.is_file())
        if present:
            if path.open('rb').read(4) != b'\x7fELF':
                raise ValueError(f'LLD output {index} is not ELF')
            matched = imported(path) & provider_names
        else:
            # CMake/driver probes remove their outputs.  A probe with a
            # package DSO on its link line is uninspectable and must fail.
            refs = [x for x in argv if
                    (x.startswith('-l') and x[2:] in package_stems) or
                    (any(ext in x for ext in ('.so', '.a')) and
                     any(Path(x).name.startswith('lib' + stem + ext)
                         for stem in package_stems for ext in ('.so', '.a')))]
            if refs:
                raise ValueError(f'missing LLD output {index} references package DSO')
            matched = set()
        source_b |= matched
        link_data.append((index, output, present, matched))

    allow = original | source_a | source_b
    if any(re.search(r'["\\\n]', x) for x in allow):
        raise ValueError('version script name needs unsupported quoting')
    (a.output / 'd11-allowlist.txt').write_text('\n'.join(sorted(allow)) + '\n')
    (a.output / 'd11-allowlist.map').write_text('\n'.join(
        ['{', '  global:'] + ['    "' + x + '";' for x in sorted(allow)] +
        ['  local: *;', '};']) + '\n')
    (a.output / 'd11-added-names.txt').write_text(
        '\n'.join(sorted(allow - original)) + '\n')

    # Image bindings are the frozen breadth-first DT_NEEDED model.  Check
    # each row against the saved consumer ELF before accepting the model.
    modeled = defaultdict(set)
    for row in bindings:
        modeled[row['consumer']].add(row['symbol'])
    if set(modeled) - {r['path'] for r in census + possible}:
        raise ValueError('frozen binding consumer escaped 37-ELF scope')
    checks = []
    for index, output, present, matched in link_data:
        missing = matched - allow
        checks.append(dict(scope='baseline_link', id=str(index),
                           target=output or '(implicit)', artifact_present=present,
                           package_imports=len(matched), missing=len(missing),
                           status='PASS' if not missing else 'FAIL'))
    image_rows = census + possible
    for row in image_rows:
        name = row['path']
        path = (a.package_root if name in package_exports else a.consumer_root) / name.lstrip('/')
        if not path.is_file():
            raise ValueError('image consumer missing: ' + name)
        actual = imported(path)
        expected = modeled[name]
        if expected - actual:
            raise ValueError('frozen binding absent from ELF: ' + name)
        missing = expected - allow
        checks.append(dict(scope='image_consumer', id='', target=name,
                           artifact_present=True, package_imports=len(expected),
                           missing=len(missing), status='PASS' if not missing else 'FAIL'))
    write_csv(a.output / 'd11-preflight.csv', checks,
              ['scope', 'id', 'target', 'artifact_present', 'package_imports', 'missing', 'status'])
    estimate = []
    for row in census:
        path = row['path']
        entries = package_exports[path]
        hidden = sum(x not in allow for x in entries)
        estimate.append(dict(path=path, baseline_exports=len(entries),
                             hidden_entries=hidden, dynsym_proxy_bytes=16 * hidden,
                             gnu_hash_proxy_bytes=4 * hidden))
    write_csv(a.output / 'd11-estimate.csv', estimate,
              ['path', 'baseline_exports', 'hidden_entries',
               'dynsym_proxy_bytes', 'gnu_hash_proxy_bytes'])
    summary = dict(
        original_names=len(original), added_names=len(allow - original),
        added_extra_exports=len(source_a - original),
        added_link_imports=len(source_b - original),
        added_from_b_only=len(source_b - original - source_a),
        added_overlap_a_b=len((source_a & source_b) - original),
        final_names=len(allow), extra_libraries={k: len(v) for k, v in extras.items()},
        link_outputs=45, present_link_outputs=sum(x[2] for x in link_data),
        absent_probe_outputs=sum(not x[2] for x in link_data),
        image_consumers=len(image_rows),
        preflight_pass=sum(x['status'] == 'PASS' for x in checks),
        preflight_fail=sum(x['status'] == 'FAIL' for x in checks),
        dynsym_proxy_bytes=sum(x['dynsym_proxy_bytes'] for x in estimate),
        gnu_hash_proxy_bytes=sum(x['gnu_hash_proxy_bytes'] for x in estimate),
        combined_proxy_bytes=sum(x['dynsym_proxy_bytes'] + x['gnu_hash_proxy_bytes']
                                 for x in estimate),
        lookup_risk_reuse='MONOTONIC_SUBSET_OF_D10_HIDDEN_SET',
        map_sha256=hashlib.sha256((a.output / 'd11-allowlist.map').read_bytes()).hexdigest(),
    )
    (a.output / 'd11-summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps(summary, sort_keys=True))
    if summary['preflight_fail'] or summary['combined_proxy_bytes'] < 200_000:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
