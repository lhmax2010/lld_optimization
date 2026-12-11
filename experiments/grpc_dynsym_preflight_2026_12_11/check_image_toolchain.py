#!/usr/bin/env python3
"""Check only the frozen 23 gRPC ELF against an extracted matching RPM.

The caller supplies local paths. No image or RPM is executed, and private
paths are not written to the CSV.
"""
import argparse
import csv
import hashlib
from pathlib import Path
import subprocess


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--census', type=Path, required=True)
    p.add_argument('--image-inventory', type=Path, required=True)
    p.add_argument('--rpm-root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    inventory = {r['path']: r for r in csv.DictReader(a.image_inventory.open())}
    rows = []
    for r in csv.DictReader(a.census.open()):
        path = r['path']
        f = a.rpm_root / path.lstrip('/')
        data = f.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != inventory[path]['sha256']:
            raise ValueError(f'image/RPM SHA mismatch: {path}')
        sections = subprocess.run(['readelf', '-W', '-S', str(f)], check=True,
                                  capture_output=True, text=True).stdout
        has_comment = any('.comment' in line.split() for line in sections.splitlines())
        comment = ''
        if has_comment:
            comment = subprocess.run(['readelf', '-p', '.comment', str(f)], check=True,
                                     capture_output=True, text=True).stdout
        markers = []
        for marker in (b'Linker: LLD', b'LLD ', b'GCC:', b'clang version', b'GNU ld'):
            if marker in data:
                markers.append(marker.decode())
        rows.append(dict(path=path, sha256=digest, comment_present=has_comment,
                         comment_text=' '.join(comment.split()),
                         embedded_markers=';'.join(markers),
                         relro_padding_present='.relro_padding' in sections))
    with a.output.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"verified={len(rows)} comment={sum(r['comment_present'] for r in rows)} "
          f"markers={sum(bool(r['embedded_markers']) for r in rows)} "
          f"relro_padding={sum(r['relro_padding_present'] for r in rows)}")


if __name__ == '__main__':
    main()
