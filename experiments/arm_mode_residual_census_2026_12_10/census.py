#!/usr/bin/env python3
"""Read-only ARM export proxy and non-ALLOC ELF section census."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import struct


def write_csv(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rootfs', type=Path, required=True)
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--d7-reader', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('saved_d7_reader', args.d7_reader)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    records = [r for r in json.load(gzip.open(args.inventory, 'rt')) if r['image'] == 'rootfs.img']
    if len(records) != 2837:
        raise SystemExit('unexpected rootfs ELF count')
    args.output.mkdir(parents=True, exist_ok=True)
    packages = defaultdict(Counter)
    sections = Counter()
    elfs = []
    for rec in records:
        path = args.rootfs / rec['path'].lstrip('/')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != rec['sha256']:
            raise SystemExit('saved ELF SHA mismatch')
        if rec['elf_class'] != 32:
            raise SystemExit('unexpected ELF class')
        endian = '<' if rec['endian'] == 'little' else '>'
        shoff = struct.unpack_from(endian + 'I', data, 32)[0]
        shentsize, shnum = struct.unpack_from(endian + 'HH', data, 46)
        shbytes = shentsize * shnum
        if shoff + shbytes > len(data):
            raise SystemExit('section table out of bounds')
        nonalloc = Counter()
        for section in rec['sections']:
            if section['flags'] & 2 or section['type'] == 8:
                continue
            if section['offset'] + section['size'] > len(data):
                raise SystemExit('section out of bounds')
            nonalloc[section['name'] or '(null)'] += section['size']
        exports, _ = reader.symbols(data, rec)
        funcs = {(s['value'], s['size']) for s in exports if s['type'] == 2 and s['size']}
        arm = sum(sz for address, sz in funcs if address % 2 == 0)
        thumb = sum(sz for address, sz in funcs if address % 2 == 1)
        package = rec.get('package') or 'UNKNOWN'
        text_bytes = sum(s['size'] for s in rec['sections']
                         if s['name'] == '.text' and s['type'] != 8)
        row = {'path': rec['path'], 'package': package, 'sha256': rec['sha256'],
               'elf_bytes': rec['size'], 'text_bytes': text_bytes,
               'arm_exported_func_size_proxy': arm, 'thumb_exported_func_size_proxy': thumb,
               'nonalloc_section_bytes': sum(nonalloc.values()),
               'section_table_bytes': shbytes, 'nonalloc_plus_sht_bytes': sum(nonalloc.values()) + shbytes,
               'symtab_present': int(any(s['name'] == '.symtab' for s in rec['sections']))}
        elfs.append(row)
        pkg = packages[package]
        for name in ('elf_bytes', 'text_bytes', 'arm_exported_func_size_proxy',
                     'thumb_exported_func_size_proxy', 'nonalloc_section_bytes',
                     'section_table_bytes', 'nonalloc_plus_sht_bytes', 'symtab_present'):
            pkg[name] += row[name]
        pkg['elf_count'] += 1
        sections.update(nonalloc)
    write_csv(args.output / 'per-elf.csv', elfs)
    write_csv(args.output / 'top20-packages.csv',
              [{'package': k, **v} for k, v in sorted(packages.items(),
               key=lambda kv: -kv[1]['nonalloc_plus_sht_bytes'])[:20]])
    write_csv(args.output / 'nonalloc-sections.csv',
              [{'section': k, 'bytes': v} for k, v in sections.most_common()])
    summary = {'elf_count': len(elfs), 'sha_exact': len(elfs),
               'elf_bytes': sum(r['elf_bytes'] for r in elfs),
               'text_bytes': sum(r['text_bytes'] for r in elfs),
               'arm_exported_func_size_proxy': sum(r['arm_exported_func_size_proxy'] for r in elfs),
               'thumb_exported_func_size_proxy': sum(r['thumb_exported_func_size_proxy'] for r in elfs),
               'nonalloc_section_bytes': sum(r['nonalloc_section_bytes'] for r in elfs),
               'section_table_bytes': sum(r['section_table_bytes'] for r in elfs),
               'symtab_elf_count': sum(r['symtab_present'] for r in elfs),
               'per_elf_csv_sha256': hashlib.sha256((args.output / 'per-elf.csv').read_bytes()).hexdigest()}
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
