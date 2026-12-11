#!/usr/bin/env python3
"""Compare address-independent dynamic ABI facts for saved R0/R1 relinks."""
import argparse
import collections
import csv
import hashlib
from pathlib import Path
import re
import subprocess


def readelf(path, *args):
    return subprocess.check_output(['readelf', '-W', *args, str(path)], text=True)


def facts(path):
    dynamic = readelf(path, '-d')
    needed_soname = tuple(re.findall(r'\((?:NEEDED|SONAME)\).*?\[(.*?)\]', dynamic))
    versions = tuple(sorted(re.findall(r'Name: ([^\s]+)', readelf(path, '--version-info'))))
    symbols = collections.Counter()
    for line in readelf(path, '--dyn-syms').splitlines():
        p = line.split()
        if len(p) >= 8 and p[0].endswith(':') and p[0][:-1].isdigit():
            symbols[(p[3], p[4], p[5], p[6] == 'UND', p[7], p[2])] += 1
    return needed_soname, versions, symbols


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--results-dir', type=Path, required=True)
    p.add_argument('--relink-csv', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    rows = []
    for row in csv.DictReader(a.relink_csv.open()):
        folder = a.results_dir / hashlib.sha256(row['target'].encode()).hexdigest()[:16]
        left, right = facts(folder/'R0.elf'), facts(folder/'R1.elf')
        rows.append(dict(target=row['target'], needed_soname_equal=left[0] == right[0],
                         version_names_equal=left[1] == right[1],
                         normalized_dynsym_equal=left[2] == right[2]))
    with a.output.open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
    print('all ABI checks equal', all(all(r[k] for k in r if k != 'target') for r in rows))


if __name__ == '__main__':
    main()
