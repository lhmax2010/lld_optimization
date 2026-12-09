#!/usr/bin/env python3
"""Bounded dynamic-symbol audit of already extracted Baseline sample ELFs."""
import csv
import hashlib
from pathlib import Path
import re
import subprocess

ROOT = Path('/home/linhao/lss/LLD_Optimization')
BASE = ROOT / 'experiments/quickbuild_image_validation/matched_baseline_1247737'
OUT = Path(__file__).resolve().parent / 'divide-helper-samples.csv'
inventory = {}
with (BASE / 'baseline-elf-inventory.csv').open() as f:
    for row in csv.DictReader(f):
        inventory[row['inode']] = row

rows = []
for path in sorted((BASE / 'samples/baseline').iterdir()):
    inode = path.name.split('-', 1)[0]
    row = inventory.get(inode)
    if row is None or not path.is_file():
        continue
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != row['sha256']:
        raise ValueError(f'identity mismatch: {path}')
    proc = subprocess.run(['readelf', '-W', '--dyn-syms', str(path)],
                          capture_output=True, text=True, check=True)
    symbols = set()
    for line in proc.stdout.splitlines():
        if ' UND ' not in line:
            continue
        m = re.search(r'(__aeabi_[iu]div(?:mod|0)?)(?:@\S+)?', line)
        if m:
            symbols.add(m.group(1))
    rows.append({'path': row['path'], 'package': row['package'],
                 'sha256_verified': 'True', 'bytes': row['size'],
                 'text_bytes': row['.text'], 'dynamic_helper_symbols': ';'.join(sorted(symbols)),
                 'dynamic_helper_count': len(symbols)})
with OUT.open('w') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
print(f'{len(rows)} identity-matched sample ELFs; {sum(bool(int(r["dynamic_helper_count"])) for r in rows)} with division-helper imports')
