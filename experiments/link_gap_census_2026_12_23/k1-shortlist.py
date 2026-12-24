#!/usr/bin/env python3
"""Select spec-level LDFLAGS overrides and the largest dual-hash candidates."""
import argparse
import csv
from pathlib import Path

# Prefer overrides with direct assignment evidence. Bluetooth is not a primary
# representative component. The next slots use measured dual-hash bytes.
OVERRIDES = ('dbus', 'libphonenumber', 'sqlcipher', 'zlib')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packages', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with args.packages.open(newline='') as stream:
        rows = {r['source_package']: r for r in csv.DictReader(stream)}
    shortlist = []
    for package in OVERRIDES:
        row = rows[package]
        if 'ldflags_override' not in row['gaps']:
            raise ValueError(f'{package} lacks the selected override evidence')
        shortlist.append((row, 'LDFLAGS override', 'Append package flags to distro LDFLAGS in spec',
                          None))
    hash_rows = sorted((r for r in rows.values() if int(r['dual_hash_bytes']) > 0
                        and r['source_package'] not in OVERRIDES),
                       key=lambda r: (-int(r['dual_hash_bytes']), r['source_package']))
    shortlist.extend((r, 'dual hash', 'Set -Wl,--hash-style=gnu on only the affected final links',
                      int(r['dual_hash_bytes']))
                     for r in hash_rows[:10-len(shortlist)])
    if len(shortlist) != 10:
        raise ValueError('shortlist does not contain ten eligible packages')
    result = [dict(rank=i, source_package=row['source_package'], trial_gap=gap,
                   static_bytes=estimate if estimate is not None else 'NOT_TESTED',
                   all_observed_gaps=row['gaps'], possible_change=change, owner=row['owner'],
                   evidence='dual .hash/.gnu.hash sections' if estimate is not None else
                   'explicit assignment or tested final argv linked to log assignment',
                   published_rpm_rebuild_byte_identity='NOT_TESTED')
              for i, (row, gap, change, estimate) in enumerate(shortlist, 1)]
    with args.output.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(result[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(result)


if __name__ == '__main__':
    main()
