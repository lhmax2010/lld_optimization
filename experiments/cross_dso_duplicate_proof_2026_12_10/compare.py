#!/usr/bin/env python3
"""Bounded same-name FUNC byte comparison for two frozen ELF pairs."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import struct


def module(path):
    spec = importlib.util.spec_from_file_location('saved_d7', path)
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out


def unique_functions(data, rec, reader):
    exports, _ = reader.symbols(data, rec)
    names = defaultdict(list)
    for sym in exports:
        if sym['type'] == 2 and sym['size']:
            names[sym['name']].append(sym)
    return {name: values[0] for name, values in names.items() if len(values) == 1}, sum(
        len(values) - 1 for values in names.values() if len(values) > 1)


def body(data, rec, sym):
    start = sym['value'] & ~1
    size = sym['size']
    for load in rec['loads']:
        if start >= load['vaddr'] and start + size <= load['vaddr'] + load['filesz']:
            offset = load['offset'] + start - load['vaddr']
            return data[offset:offset + size]
    return None


def relocation_sites(data, rec):
    endian = '<' if rec['endian'] == 'little' else '>'
    sites = {}
    for section in rec['sections']:
        if section['type'] not in (9, 4) or not section['entsize']:
            continue
        if section['type'] != 9 or rec['elf_class'] != 32:
            continue
        for pos in range(section['offset'], section['offset'] + section['size'], section['entsize']):
            address, info = struct.unpack_from(endian + 'II', data, pos)
            sites[address] = info & 0xff
    return sites


def mask(body_bytes, start, sites):
    result = bytearray(body_bytes)
    covered = []
    for address, typ in sites.items():
        if start <= address and address + 4 <= start + len(body_bytes):
            off = address - start
            result[off:off + 4] = b'\0' * 4
            covered.append((off, typ))
    return bytes(result), tuple(sorted(covered))


def union_bytes(intervals):
    total = 0
    end = 0
    for start, stop in sorted(intervals):
        if stop > end:
            total += stop - max(start, end)
            end = stop
    return total


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--rootfs', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--d7-reader', type=Path, required=True)
    p.add_argument('--pair', nargs=2, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    inventory = {r['path']: r for r in json.load(gzip.open(a.inventory, 'rt'))
                 if r['image'] == 'rootfs.img'}
    reader = module(a.d7_reader)
    rows, summaries = [], []
    for left, right in a.pair:
        if left not in inventory or right not in inventory:
            raise SystemExit('pair path not in frozen inventory')
        inputs = []
        for name in (left, right):
            rec = inventory[name]
            data = (a.rootfs / name.lstrip('/')).read_bytes()
            if hashlib.sha256(data).hexdigest() != rec['sha256']:
                raise SystemExit('input ELF SHA mismatch')
            symbols, duplicate_names = unique_functions(data, rec, reader)
            inputs.append((data, rec, symbols, duplicate_names, relocation_sites(data, rec)))
        (data_a, rec_a, sym_a, dup_a, sites_a), (data_b, rec_b, sym_b, dup_b, sites_b) = inputs
        counts = Counter()
        exact_intervals_a, exact_intervals_b = [], []
        pair_id = Path(left).name + ' / ' + Path(right).name
        for name in sorted(sym_a.keys() & sym_b.keys()):
            x, y = sym_a[name], sym_b[name]
            first, second = body(data_a, rec_a, x), body(data_b, rec_b, y)
            if first is None or second is None:
                cls = 'BODY_UNAVAILABLE'
            elif len(first) == len(second) and first == second:
                cls = 'EXACT_BYTES'
                exact_intervals_a.append((x['value'] & ~1, (x['value'] & ~1) + x['size']))
                exact_intervals_b.append((y['value'] & ~1, (y['value'] & ~1) + y['size']))
            elif len(first) == len(second):
                mx, sx = mask(first, x['value'] & ~1, sites_a)
                my, sy = mask(second, y['value'] & ~1, sites_b)
                cls = ('RELOCATION_MASK_MATCH' if sx and sx == sy and mx == my
                       else 'UNRESOLVED_BYTE_DIFFERENCE')
            else:
                cls = 'DIFFERENT_FUNCTION_SIZE'
            counts[cls] += 1
            rows.append({'pair': pair_id, 'symbol': name, 'class': cls,
                         'left_addr': x['value'] & ~1, 'right_addr': y['value'] & ~1,
                         'left_size': x['size'], 'right_size': y['size'],
                         'left_body_sha256': hashlib.sha256(first).hexdigest() if first else '',
                         'right_body_sha256': hashlib.sha256(second).hexdigest() if second else ''})
        summaries.append({'pair': pair_id, 'left_sha256': rec_a['sha256'], 'right_sha256': rec_b['sha256'],
                          'left_package': rec_a['package'], 'right_package': rec_b['package'],
                          'left_version': rec_a.get('package_version'), 'right_version': rec_b.get('package_version'),
                          'left_source_vcs': rec_a.get('source'), 'right_source_vcs': rec_b.get('source'),
                          'shared_unique_func_names': sum(counts.values()),
                          'ambiguous_duplicate_names_left': dup_a,
                          'ambiguous_duplicate_names_right': dup_b,
                          'exact_function_bytes_union_left': union_bytes(exact_intervals_a),
                          'exact_function_bytes_union_right': union_bytes(exact_intervals_b),
                          'counts': dict(counts)})
    with (a.output / 'per-symbol.local.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    digest = hashlib.sha256((a.output / 'per-symbol.local.csv').read_bytes()).hexdigest()
    (a.output / 'summary.json').write_text(json.dumps({'pairs': summaries,
        'per_symbol_csv_sha256': digest}, indent=2) + '\n')
    print(json.dumps({'pairs': summaries, 'per_symbol_csv_sha256': digest}))


if __name__ == '__main__':
    main()
