#!/usr/bin/env python3
"""Pair the frozen image gRPC ELF with public debuginfo and count CU producers.

Only summaries and hashes are emitted. Extracted RPMs and raw DWARF stay local.
"""
import argparse
import collections
import csv
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'analysis'))
from elf_audit import parse_elf  # noqa: E402


def section(data, name):
    parsed = parse_elf(data)
    item = next(x for x in parsed['sections'] if x['name'] == name)
    return data[item['offset']:item['offset'] + item['size']]


def producer_kind(text):
    if 'clang version' in text.lower():
        return 'Clang'
    if 'GNU' in text or 'GCC' in text:
        return 'GNU'
    return 'OTHER'


def count_units(path):
    proc = subprocess.Popen(['readelf', '--debug-dump=info', str(path)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, errors='replace')
    counts = collections.Counter()
    cu = None

    def finish():
        if cu is None:
            return
        source = '/grpc-1.76.0-' in cu['dir'] or '/grpc-1.76.0-' in cu['name']
        kind = producer_kind(cu['producer'])
        counts[('grpc' if source else 'other', kind)] += 1

    for line in proc.stdout:
        if 'Compilation Unit @ offset' in line:
            finish()
            cu = {'name': '', 'dir': '', 'producer': ''}
        elif cu is not None and 'DW_AT_' in line:
            for key, attr in (('name', 'DW_AT_name'), ('dir', 'DW_AT_comp_dir'),
                              ('producer', 'DW_AT_producer')):
                if attr in line and not cu[key]:
                    cu[key] = line.split(' : ', 1)[-1].strip()
    finish()
    proc.stdout.close()
    error = proc.stderr.read()
    if proc.wait() != 0:
        raise RuntimeError(f'readelf failed for {path.name}: {error[:200]}')
    return counts


def main():
    p = argparse.ArgumentParser()
    for key in ('census', 'inventory', 'runtime-root', 'debug-root', 'output'):
        p.add_argument('--' + key, type=Path, required=True)
    a = p.parse_args()
    inventory = {r['path']: r for r in csv.DictReader(a.inventory.open())}
    rows = []
    for r in csv.DictReader(a.census.open()):
        name = r['path']
        runtime = a.runtime_root / name.lstrip('/')
        data = runtime.read_bytes()
        if hashlib.sha256(data).hexdigest() != inventory[name]['sha256']:
            raise ValueError(f'image/RPM hash mismatch: {name}')
        link = section(data, '.gnu_debuglink')
        end = link.index(0)
        debug_name = link[:end].decode('utf-8')
        crc_at = (end + 4) & ~3
        expected_crc = int.from_bytes(link[crc_at:crc_at + 4], 'little')
        debug = a.debug_root / 'usr/lib/debug' / name.lstrip('/')
        debug = debug.with_name(debug_name)
        debug_data = debug.read_bytes()
        actual_crc = zlib.crc32(debug_data)
        if actual_crc != expected_crc:
            raise ValueError(f'debuglink CRC mismatch: {name}')
        comment = section(debug_data, '.comment')
        marker = re.findall(rb'Linker: LLD [^\x00]+', comment)
        counts = count_units(debug)
        rows.append(dict(path=name, runtime_sha256=inventory[name]['sha256'],
                         debug_sha256=hashlib.sha256(debug_data).hexdigest(),
                         debuglink_crc32=f'{actual_crc:08x}',
                         linker_marker=';'.join(x.decode() for x in marker),
                         grpc_clang_cu=counts[('grpc', 'Clang')],
                         grpc_gnu_cu=counts[('grpc', 'GNU')],
                         grpc_other_cu=counts[('grpc', 'OTHER')],
                         other_clang_cu=counts[('other', 'Clang')],
                         other_gnu_cu=counts[('other', 'GNU')],
                         other_other_cu=counts[('other', 'OTHER')]))
        print(f'{len(rows)}/23 {name} linker={rows[-1]["linker_marker"]} '
              f'grpc_CUs={sum(counts[("grpc", k)] for k in ("Clang", "GNU", "OTHER"))}',
              flush=True)
    with a.output.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
