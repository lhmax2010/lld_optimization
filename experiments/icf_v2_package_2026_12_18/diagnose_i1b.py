#!/usr/bin/env python3
"""Locate the timestamp and affected data in an already-built Dali ELF pair."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import zlib


def parse_sections(path):
    output = subprocess.check_output(['readelf', '-SW', path], text=True)
    pattern = r'^\s*\[\s*(\d+)\]\s+(\.\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)'
    return {name: (int(index), typ, int(addr, 16), int(off, 16), int(size, 16))
            for index, name, typ, addr, off, size in re.findall(pattern, output, re.M)}


def symbols(path):
    output = subprocess.check_output(['readelf', '-sW', path], text=True)
    pattern = r'^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+(FUNC|OBJECT)\s+\S+\s+\S+\s+(\d+)\s+(\S+)'
    return [(int(addr, 16) & ~1 if typ == 'FUNC' else int(addr, 16), int(size), int(idx), name)
            for addr, size, typ, idx, name in re.findall(pattern, output, re.M)]


def section_bytes(data, row):
    _, typ, _, offset, size = row
    return data[offset:offset + size] if typ != 'NOBITS' else b''


def debug_crc(section):
    crc_offset = (section.index(b'\0') + 4) & ~3
    return struct.unpack_from('<I', section, crc_offset)[0]


def names_covering(table, index, address):
    return sorted(set(name for start, size, idx, name in table
                      if idx == index and start <= address < start + size))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ('published', 'baseline', 'published-debug', 'baseline-debug', 'output'):
        p.add_argument('--' + flag, type=Path, required=True)
    a = p.parse_args()
    files = [a.published, a.baseline]
    dbg = [a.published_debug, a.baseline_debug]
    blobs = [f.read_bytes() for f in files]
    tables = [parse_sections(f) for f in files]
    syms = [symbols(f) for f in dbg]
    crc = []
    for data, table, debug in zip(blobs, tables, dbg):
        expected = debug_crc(section_bytes(data, table['.gnu_debuglink']))
        content = debug.read_bytes()
        actual = zlib.crc32(content)
        if expected != actual:
            raise ValueError('debuginfo CRC differs from .gnu_debuglink')
        crc.append({'crc32': f'{actual:08x}', 'sha256': hashlib.sha256(content).hexdigest()})

    rows, words = [], {}
    for name in sorted(tables[0].keys() | tables[1].keys()):
        x, y = [t[name] for t in tables]
        before, after = [section_bytes(b, tab) for b, tab in zip(blobs, (x, y))]
        diff = [offset for offset, (u, v) in enumerate(zip(before, after)) if u != v]
        address = x[2] + diff[0] if diff else None
        rows.append(dict(section=name, type=x[1], published_bytes=x[4], baseline_bytes=y[4],
                         changed_bytes=len(diff) + abs(len(before)-len(after)),
                         first_vaddr=f'0x{address:x}' if address is not None else '',
                         published_symbols=';'.join(names_covering(syms[0], x[0], address)) if diff else '',
                         baseline_symbols=';'.join(names_covering(syms[1], y[0], address)) if diff else ''))
        if diff and name in {'.text', '.data.rel.ro', '.data'}:
            deltas = Counter()
            for off in sorted({n // 4 * 4 for n in diff}):
                old = struct.unpack_from('<I', before, off)[0]
                new = struct.unpack_from('<I', after, off)[0]
                deltas[new-old] += 1
            words[name] = dict(sorted(deltas.items()))

    stamp_re = rb'[A-Z][a-z]{2} [ 0-9][0-9] 20\d{2} \d\d:\d\d:\d\d\0'
    build_date = '_ZN4Dali18ADAPTOR_BUILD_DATEE'
    rodata, stamps = [], []
    for data, table, sym in zip(blobs, tables, syms):
        _, _, var_addr, offset, _ = table['.data.rel.ro']
        var, = {addr for addr, size, idx, name in sym if name == build_date and size == 4}
        pointer = struct.unpack_from('<I', data, offset + var - var_addr)[0]
        sec = table['.rodata']
        contents = section_bytes(data, sec)
        where = pointer - sec[2]
        match = re.compile(stamp_re).match(contents, where)
        if match is None:
            raise ValueError('ADAPTOR_BUILD_DATE does not point to a timestamp')
        rodata.append(contents[:where] + contents[match.end():])
        stamps.append(dict(symbol_vaddr=f'0x{var:x}', timestamp_vaddr=f'0x{pointer:x}',
                           timestamp=match.group()[:-1].decode(), storage_bytes=match.end()-where))
    result = dict(debuglink=crc, build_dates=stamps, rodata_equal_after_timestamp_removal=rodata[0]==rodata[1],
                  changed_word_deltas=words, elf_size=[len(b) for b in blobs])
    with (a.output/'i1b-sections.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (a.output/'i1b-diagnosis.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
