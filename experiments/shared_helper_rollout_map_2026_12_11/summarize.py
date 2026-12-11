#!/usr/bin/env python3
"""Join saved D4 static helper census to image RPM and idle-mapping metadata."""
import argparse
import collections
import csv
import hashlib
import importlib.util
from pathlib import Path
import sys


def main():
    ap = argparse.ArgumentParser()
    for name in ('census', 'inventory', 'snapshots-dir', 'g0-analyzer', 'output-dir'):
        ap.add_argument('--' + name, type=Path, required=True)
    a = ap.parse_args()
    inventory = {r['path']: r for r in csv.DictReader(a.inventory.open()) if r['image'] == 'rootfs.img'}
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('g0_parser', a.g0_analyzer)
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    process_counts = collections.defaultdict(list)
    for snap in range(1, 4):
        _, blocks = parser.read_blocks(a.snapshots_dir / f'snapshot-{snap}.txt.gz')
        _, _, mappings, _ = parser.process_snapshot(blocks, snap)
        path_processes = collections.defaultdict(set)
        for row in mappings:
            path_processes[row['path']].add((row['pid'], row['starttime']))
        for path, members in path_processes.items():
            process_counts[path].append(len(members))
    records = list(csv.DictReader(a.census.open()))
    rows = []
    for r in records:
        if not int(r['static_union_bytes']):
            continue
        i = inventory.get(r['path'])
        if not i or i['sha256'] != r['sha256']:
            raise SystemExit('inventory and census identity mismatch')
        members = {}
        for token in r['matched_members'].split(';'):
            if not token:
                continue
            member, count = token.rsplit(':', 1)
            members[member] = int(count)
        # Member fingerprints are not a symbol/callsite census. One import per
        # matched member is only a proxy model, never an observed binding.
        got_proxy = len(members)
        mapped = process_counts.get(r['path'])
        process_count = max(mapped) if mapped else 0
        rows.append(dict(path=r['path'], package=i['package'], sha256=r['sha256'],
                         static_matched_bytes=r['static_union_bytes'],
                         div32_matched_bytes=r['32-bit division_bytes'],
                         div32_matched_instances=sum(v for k, v in members.items() if k in ('_udivsi3.o', '_divsi3.o')),
                         member_count=got_proxy, got_bytes_proxy=4 * got_proxy,
                         possible_extra_got_pages_upper=1 if got_proxy else 0,
                         idle_mapped_processes=process_count,
                         runtime_page_process_upper=process_count if got_proxy else 0,
                         idle_status='MAPPED' if mapped else 'NOT_MAPPED_IN_SAVED_IDLE',
                         dynamic_helper_imports=r['dynamic_helper_imports']))
    rows.sort(key=lambda r: (-int(r['static_matched_bytes']), int(r['runtime_page_process_upper']), r['path']))
    packages = collections.defaultdict(list)
    for row in rows:
        packages[row['package']].append(row)
    package_rows = []
    for pkg, items in packages.items():
        package_rows.append(dict(package=pkg, elf_count=len(items),
                                 static_matched_bytes=sum(int(x['static_matched_bytes']) for x in items),
                                 div32_matched_bytes=sum(int(x['div32_matched_bytes']) for x in items),
                                 div32_matched_instances=sum(int(x['div32_matched_instances']) for x in items),
                                 got_bytes_proxy=sum(int(x['got_bytes_proxy']) for x in items),
                                 mapped_elf_count=sum(x['idle_status'] == 'MAPPED' for x in items),
                                 runtime_page_process_upper=sum(int(x['runtime_page_process_upper']) for x in items)))
    package_rows.sort(key=lambda r: (-r['static_matched_bytes'], r['runtime_page_process_upper'], r['package']))
    a.output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in (('elf-rollout.csv', rows), ('package-rollout.csv', package_rows)):
        with (a.output_dir / name).open('w', newline='') as out:
            writer = csv.DictWriter(out, fieldnames=list(data[0]), lineterminator='\n')
            writer.writeheader();writer.writerows(data)
    print(dict(input_count=len(records), matched_elf_count=len(rows), package_count=len(package_rows),
               matched_bytes=sum(int(x['static_matched_bytes']) for x in rows),
               mapped_elf_count=sum(x['idle_status'] == 'MAPPED' for x in rows),
               got_bytes_proxy=sum(int(x['got_bytes_proxy']) for x in rows),
               runtime_page_process_upper=sum(int(x['runtime_page_process_upper']) for x in rows),
               census_sha256=hashlib.sha256(a.census.read_bytes()).hexdigest()))


if __name__ == '__main__':
    main()
