#!/usr/bin/env python3
"""Compare exactly the 23 frozen gRPC library paths in two extracted roots."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'analysis'))
from elf_audit import parse_elf  # noqa: E402
from analyze import dynamic, section_ranges, symbols  # noqa: E402


SECTIONS = ('.dynsym', '.dynstr', '.gnu.hash', '.gnu.version',
            '.gnu.version_r', '.gnu.version_d', '.text', '.rodata',
            '.data.rel.ro', '.rel.dyn', '.rela.dyn', '.relr.dyn')


def inspect(path):
    data = path.read_bytes()
    elf = parse_elf(data)
    sections = section_ranges(path)
    syms = symbols(path)
    exported = {s[5] for s in syms if not s[1] and s[4] in ('DEFAULT', 'PROTECTED')}
    needed, soname = dynamic(path)
    return dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                exports=exported, needed=needed, soname=soname,
                load_filesz=sum(x['filesz'] for x in elf['loads']),
                sections={name: sections.get(name, (0, 0))[1] for name in SECTIONS})


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--census', type=Path, required=True)
    p.add_argument('--left-root', type=Path, required=True)
    p.add_argument('--right-root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    rows = []
    for row in csv.DictReader(a.census.open()):
        name = row['path']
        left = inspect(a.left_root / name.lstrip('/'))
        right = inspect(a.right_root / name.lstrip('/'))
        item = dict(path=name, left_sha256=left['sha256'], right_sha256=right['sha256'],
                    sha_equal=left['sha256'] == right['sha256'],
                    left_elf_bytes=left['bytes'], right_elf_bytes=right['bytes'],
                    elf_delta=right['bytes'] - left['bytes'],
                    left_load_filesz=left['load_filesz'], right_load_filesz=right['load_filesz'],
                    load_delta=right['load_filesz'] - left['load_filesz'],
                    left_exports=len(left['exports']), right_exports=len(right['exports']),
                    export_removed=len(left['exports'] - right['exports']),
                    export_added=len(right['exports'] - left['exports']),
                    left_soname=left['soname'], right_soname=right['soname'],
                    needed_equal=left['needed'] == right['needed'])
        for section in SECTIONS:
            key = section.lstrip('.').replace('.', '_')
            item['left_' + key] = left['sections'][section]
            item['right_' + key] = right['sections'][section]
            item[key + '_delta'] = right['sections'][section] - left['sections'][section]
        rows.append(item)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    summary = dict(elf_count=len(rows), sha_equal=sum(r['sha_equal'] for r in rows),
                   left_bytes=sum(r['left_elf_bytes'] for r in rows),
                   right_bytes=sum(r['right_elf_bytes'] for r in rows),
                   elf_delta=sum(r['elf_delta'] for r in rows),
                   export_removed=sum(r['export_removed'] for r in rows),
                   export_added=sum(r['export_added'] for r in rows),
                   needed_equal=sum(r['needed_equal'] for r in rows))
    print(json.dumps(summary, sort_keys=True))


if __name__ == '__main__':
    main()
