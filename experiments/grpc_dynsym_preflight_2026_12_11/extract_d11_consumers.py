#!/usr/bin/env python3
"""Extract only frozen gRPC consumer ELF from a saved ext4 image, without mount."""
import argparse
import csv
import hashlib
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--image', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--consumers', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    expected = {r['path']: r['sha256'] for r in csv.DictReader(a.inventory.open())}
    rows = list(csv.DictReader(a.consumers.open()))
    if len(rows) != 14:
        raise SystemExit('frozen consumer count changed')
    a.output.mkdir(parents=True, exist_ok=True)
    for row in rows:
        name = row['path']
        if name not in expected:
            raise SystemExit('consumer missing from frozen image inventory: ' + name)
        dest = a.output / name.lstrip('/')
        dest.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(['debugfs', '-R', f'dump {name} {dest}', str(a.image)],
                                text=True, capture_output=True)
        if result.returncode or not dest.is_file() or sha(dest) != expected[name]:
            raise SystemExit('targeted extraction failed identity gate: ' + name)
    print('consumer ELF extracted and SHA matched:', len(rows))


if __name__ == '__main__':
    main()
