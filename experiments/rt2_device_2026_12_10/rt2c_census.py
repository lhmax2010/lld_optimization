#!/usr/bin/env python3
"""Parse copied ELF32 ARM relocations and compare page exposure to smaps."""
import argparse
import csv
import hashlib
from pathlib import Path
import struct

PAGE = 4096


def pages(start, size):
    return set(range(start // PAGE, (start + size - 1) // PAGE + 1)) if size else set()


def decode_relr(data):
    if len(data) % 4:
        raise ValueError('bad RELR length')
    next_addr = None
    seen = set()
    for at in range(0, len(data), 4):
        word, = struct.unpack_from('<I', data, at)
        if word & 1:
            if next_addr is None:
                raise ValueError('RELR bitmap first')
            offsets = [next_addr + 4 * bit for bit in range(31) if word & (1 << (bit + 1))]
            next_addr += 124
        else:
            if word % 4:
                raise ValueError('unaligned RELR target')
            offsets = [word]
            next_addr = word + 4
        for off in offsets:
            if off in seen:
                raise ValueError('duplicate RELR target')
            seen.add(off)
            yield off


def elf_census(path):
    data = path.read_bytes()
    if data[:4] != b'\x7fELF' or data[4] != 1 or data[5] != 1:
        raise ValueError('not little-endian ELF32')
    if struct.unpack_from('<H', data, 18)[0] != 40:
        raise ValueError('not EM_ARM')
    phoff, shoff = struct.unpack_from('<II', data, 28)
    phsize, phnum, shsize, shnum, shstrndx = struct.unpack_from('<HHHHH', data, 42)
    if phsize < 32 or shsize < 40 or shstrndx >= shnum:
        raise ValueError('unsupported ELF headers')
    writable_ranges = []
    relro = set()
    bind_now = False
    for i in range(phnum):
        kind, off, addr, _, size, memsz, flags, _ = struct.unpack_from('<IIIIIIII', data, phoff+i*phsize)
        if kind == 1 and flags & 2:
            writable_ranges.append((addr, addr+memsz))
        elif kind == 0x6474e552:
            relro |= pages(addr, memsz)
        elif kind == 2:
            for pos in range(off, off+size, 8):
                tag, value = struct.unpack_from('<II', data, pos)
                if tag == 0:
                    break
                if tag == 24 or (tag == 30 and value & 8) or (tag == 0x6ffffffb and value & 1):
                    bind_now = True
    writable = set().union(*(pages(lo,hi-lo) for lo,hi in writable_ranges))
    relro &= writable
    sections = [struct.unpack_from('<IIIIIIIIII', data, shoff+i*shsize) for i in range(shnum)]
    names_sec = sections[shstrndx]
    names = data[names_sec[4]:names_sec[4]+names_sec[5]]
    def name(idx):
        start = sections[idx][0]
        return names[start:names.find(b'\0',start)].decode(errors='replace')
    groups = {k:set() for k in ('relative','symbol','jump','other')}
    counts = {k:0 for k in groups}
    seen_offsets = set()
    duplicates = outside = 0
    def add(off, kind):
        nonlocal duplicates, outside
        if off in seen_offsets:
            duplicates += 1
        seen_offsets.add(off)
        if not any(lo <= off and off+4 <= hi for lo,hi in writable_ranges):
            outside += 1
            return
        groups[kind].add(off//PAGE)
        counts[kind] += 1
    for i, sh in enumerate(sections):
        _, typ, flags, _, off, size, _, _, _, entry = sh
        if name(i) == '.relr.dyn':
            for target in decode_relr(data[off:off+size]):
                add(target,'relative')
        elif flags & 2 and typ in (4,9):
            step = entry or (8 if typ == 9 else 12)
            if step < 8 or size % step:
                raise ValueError('bad REL section')
            for pos in range(off,off+size,step):
                target,info = struct.unpack_from('<II',data,pos)
                t=info & 255
                if t == 0:
                    continue
                kind = ('relative' if t == 23 else 'jump' if t == 22 else
                        'symbol' if t in (2,20,21) else 'other')
                add(target,kind)
    eager = groups['relative'] | groups['symbol'] | groups['other']
    if bind_now:
        eager |= groups['jump']
    return {'writable_pages':len(writable),'relro_pages':len(relro),
            'eager_relocation_pages':len(eager),
            'relative_pages':len(groups['relative']),
            'symbol_pages':len(groups['symbol']),
            'relative_only_pages':len(groups['relative'] - groups['symbol'] - groups['jump'] - groups['other']),
            'symbol_only_pages':len(groups['symbol'] - groups['relative'] - groups['jump'] - groups['other']),
            'relative_targets':counts['relative'],'symbol_targets':counts['symbol'],
            'jump_targets':counts['jump'],'other_targets':counts['other'],
            'out_of_writable_targets':outside,'duplicate_targets':duplicates,
            'bind_now':bind_now}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--files-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    rows=[]
    for rec in csv.DictReader(a.manifest.open()):
        binary=a.files_dir / rec['sha256']
        digest=hashlib.sha256(binary.read_bytes()).hexdigest()
        if digest != rec['sha256']:
            raise SystemExit(f'SHA mismatch for {rec["path"]}')
        try:
            data=elf_census(binary)
            status='OK'
        except ValueError as e:
            data={}
            status=str(e)
        processes=int(rec['mapped_processes'])
        weighted_eager=data.get('eager_relocation_pages',0)*processes
        rows.append({**rec,'status':status,**data,
                     'weighted_eager_pages':weighted_eager,
                     'weighted_eager_kib':weighted_eager*4,
                     'observed_minus_exposure_kib':float(rec['private_dirty_kib'])-weighted_eager*4,
                     'weighted_relative_pages':data.get('relative_pages',0)*processes,
                     'weighted_symbol_pages':data.get('symbol_pages',0)*processes})
    with a.output.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
                              lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
    print(f'{len(rows)} files, {sum(r["status"] == "OK" for r in rows)} ELF32 ARM parsed')


if __name__=='__main__':
    main()
