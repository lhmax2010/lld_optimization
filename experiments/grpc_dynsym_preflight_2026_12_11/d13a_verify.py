#!/usr/bin/env python3
"""Measure D-13a against both frozen Baseline and D-11."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re
import subprocess

from analyze import NEEDED, SONAME, write_csv
from d11_verify import HERE, abi_report, elf, resolution, rpm_report, sha
from d13a_identity import REL_ROOT


def image_consumers(inventory, package, preflight, rootfs, cache):
    records = list(csv.DictReader(inventory.open()))
    outsiders = [row for row in records if row['type'] == '3' and row['path'] not in package]
    paths = {row['path']: preflight / 'image-elf' / str(i) for i, row in enumerate(outsiders)}
    executable = [row for row in records if row['type'] == '2']
    for row in executable:
        if row['image'] != 'rootfs.img':
            raise ValueError('unexpected executable filesystem')
        dest = cache / row['path'].lstrip('/')
        if not dest.is_file():
            dest.parent.mkdir(exist_ok=True, parents=True)
            subprocess.run(['debugfs','-R',f'dump "{row["path"]}" "{dest}"',str(rootfs)],
                           check=True, capture_output=True)
        paths[row['path']] = dest
    def identify(row):
        path = paths[row['path']]
        if sha(path) != row['sha256']:
            raise ValueError('saved image ELF hash mismatch: ' + row['path'])
        out = subprocess.check_output(['readelf','-Wd',str(path)], text=True, errors='backslashreplace')
        return row['path'], (SONAME.findall(out) or [Path(row['path']).name])[0], set(NEEDED.findall(out))

    census = list(csv.DictReader((HERE/'grpc-elf-census.csv').open()))
    names = {row['soname'] for row in census}
    reverse = defaultdict(list)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for item in pool.map(identify, outsiders + executable):
            for dependency in item[2]:
                reverse[dependency].append(item)
    direct = {path for soname in names for path, _, _ in reverse[soname]}
    reached = set()
    pending = list(names)
    while pending:
        soname = pending.pop()
        if soname in reached:
            continue
        reached.add(soname)
        pending.extend(name for _, name, _ in reverse[soname])
    consumers = sorted({path for soname in reached for path, _, _ in reverse[soname]})
    return consumers, dict(elf_scanned=len(outsiders)+len(executable), direct=sorted(direct),
                           transitive_only=sorted(set(consumers)-direct))


def measure_size(rows):
    return {field.removeprefix('left_'): [sum(int(row[field]) for row in rows),
                                          sum(int(row['right_'+field.removeprefix('left_')]) for row in rows)]
            for field in rows[0] if field.startswith('left_') and field not in ('left_sha256','left_soname')}


def main():
    p = argparse.ArgumentParser()
    for name in ('baseline', 'candidate', 'baseline-extract', 'candidate-extract', 'rootfs',
                 'image-preflight', 'inventory', 'evidence', 'cache'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    identities = json.loads((a.evidence/'d13a-identity.json').read_text())
    if not all(identities[gate] for gate in ('deps_pass','tool_gate','argv_gate','project_config_matches')):
        raise SystemExit('build identity gate failed')
    paths = [row['path'] for row in csv.DictReader((HERE/'grpc-elf-census.csv').open())]
    comparison = list(csv.DictReader((a.evidence/'d13a-elf-ab.csv').open()))
    trees = (a.baseline_extract, a.candidate_extract)
    allow = set(re.findall(r'^    "([^"]+)";$', (HERE/'d13-allowlist.map').read_text(), re.M))
    captures = a.evidence/'raw-static'
    captures.mkdir(exist_ok=True)
    abi = abi_report(paths, trees, captures, allow=allow)
    r = rpm_report((a.baseline, a.candidate), (a.baseline/REL_ROOT, a.candidate/REL_ROOT), captures)
    consumers, consumer_scope = image_consumers(a.inventory, set(paths), a.image_preflight, a.rootfs, a.cache)
    removed = []
    resolved = resolution(paths, trees, a.rootfs, a.inventory, a.cache, captures,
                          consumers=consumers, removed_edges=removed)
    earlier = json.loads((HERE/'d11-verification.json').read_text())
    size_now, size_then = measure_size(comparison), earlier['elf_bytes']
    rows = []
    for metric, values in size_now.items():
        rows.append(dict(metric=metric, baseline=values[0], d11=size_then[metric][1], d13a=values[1],
                         d13a_minus_baseline=values[1]-values[0], d13a_minus_d11=values[1]-size_then[metric][1]))
    for row in r['rpm_rows']:
        prev = next(x for x in earlier['rpm']['rpm_rows'] if x['rpm'] == row['rpm'])
        rows.append(dict(metric=row['rpm'], baseline=row['baseline'], d11=prev['candidate'], d13a=row['candidate'],
                         d13a_minus_baseline=row['delta'], d13a_minus_d11=row['candidate']-prev['candidate']))
    write_csv(a.evidence/'d13a-size-ab.csv', rows)
    qemu = json.loads((a.evidence/'d13a-qemu-summary.json').read_text())
    strict = (all(abi[name] == len(paths) for name in ('soname_equal','needed_order_equal',
                                                     'needed_set_equal','version_records_equal','security_equal'))
              and abi['missing_allowlisted'] == 0
              and all(row['provides_equal'] and row['requires_equal'] for row in r['rpm_rows']))
    dep_reduction = (all(row['no_imports_proven'] for row in removed)
                     and resolved['passing_strong'] == resolved['targets']
                     and qemu['candidate']['status'] == 'PASS')
    for row in removed:
        row['qemu_helloworld'] = qemu['candidate']['status']
        soname = elf(a.candidate_extract / row['path'].lstrip('/'))['soname']
        row['tested_library_in_helloworld_closure'] = soname in qemu['candidate']['package_sonames']
    result = dict(strict_abi='PASS' if strict else 'FAIL',
                  dependency_reduction='PASS' if dep_reduction else 'FAIL', removed_dependencies=removed,
                  abi=abi, rpm=r, image_consumers=consumer_scope, resolution=resolved, elf_bytes=size_now)
    (a.evidence/'d13a-verification.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))


if __name__ == '__main__':
    main()
