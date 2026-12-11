#!/usr/bin/env python3
"""Conservative same-name and independent-provider census; no binding claim."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import re

from analyze import section_ranges, symbols, write_csv


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--rootfs', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--bindings', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    records = [r for r in csv.DictReader(a.inventory.open())
               if (a.rootfs / r['path'].lstrip('/')).is_file()]
    grpc = {r['path'] for r in records if r['package'] == 'libgrpc.armv7l'
            and r['path'].startswith('/usr/lib/')}
    direct = {r['consumer'] for r in csv.DictReader(a.bindings.open())} - grpc
    with ThreadPoolExecutor(max_workers=4) as pool:
        parsed = dict(zip((r['path'] for r in records),
                          pool.map(lambda r: symbols(a.rootfs / r['path'].lstrip('/')), records)))
    grpc_exports = {}
    for name in grpc:
        for s in parsed[name]:
            if not s[1] and s[4] in ('DEFAULT', 'PROTECTED'):
                grpc_exports.setdefault(s[0], set()).add(name)
    possible = []
    for r in records:
        name = r['path']
        if name in grpc:
            continue
        overlap = sorted({s[0] for s in parsed[name] if s[1]} & grpc_exports.keys())
        if overlap:
            possible.append(dict(path=name, package=r['package'],
                                 direct_grpc_needed=name in direct,
                                 same_name_undefined=len(overlap),
                                 examples=';'.join(overlap[:8]),
                                 status='POSSIBLE_ONLY'))
    write_csv(a.output / 'possible-consumers.csv', possible,
              ['path', 'package', 'direct_grpc_needed', 'same_name_undefined', 'examples', 'status'])
    independent = {r['path'] for r in records if r['path'].startswith('/usr/lib/')
                   and Path(r['path']).name.startswith(('libabsl_', 'libprotobuf', 'libproto'))
                   and r['path'] not in grpc}
    collisions = []
    for name in sorted(independent):
        for s in parsed[name]:
            if s[1] or s[4] not in ('DEFAULT', 'PROTECTED'):
                continue
            if s[0] in grpc_exports:
                collisions.append(dict(symbol=s[0], independent_library=name,
                                       grpc_libraries=';'.join(sorted(grpc_exports[s[0]])),
                                       status='LOAD_ORDER_OR_VERSION_REVIEW'))
    write_csv(a.output / 'provider-collisions.csv', collisions,
              ['symbol', 'independent_library', 'grpc_libraries', 'status'])
    hidden = set((a.output / 'provisional-hidden.txt').read_text().splitlines())
    lookup_risks = []
    for name in sorted(grpc | {x['path'] for x in possible}):
        imports = {s[0] for s in parsed[name] if s[1]}
        lookups = sorted(imports & {'dlopen', 'dlsym', 'dlvsym'})
        if lookups:
            lookup_risks.append(dict(path=name, kind='dynamic_lookup_import',
                                     count=len(lookups), examples=';'.join(lookups)))
        image = a.rootfs / name.lstrip('/')
        offset, size = section_ranges(image).get('.rodata', (0, 0))
        raw = image.read_bytes()[offset:offset + size] if size else b''
        strings = {x.decode('ascii', 'ignore') for x in re.findall(rb'[\x20-\x7e]{4,}', raw)}
        overlap = sorted(strings & hidden)
        if overlap:
            lookup_risks.append(dict(path=name, kind='hidden_export_name_string',
                                     count=len(overlap), examples=';'.join(overlap[:8])))
    write_csv(a.output / 'dynamic-lookup-risks-all.csv', lookup_risks,
              ['path', 'kind', 'count', 'examples'])
    print(f'possible_consumer_elf={len(possible)}; direct={sum(x["direct_grpc_needed"] for x in possible)}; '
          f'independent_libraries={len(independent)}; collision_rows={len(collisions)}; '
          f'dynamic_lookup_risk_rows={len(lookup_risks)}')


if __name__ == '__main__':
    main()
