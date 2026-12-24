#!/usr/bin/env python3
"""Audit the shipped ARM Chromium relocation tables and target pages."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
import hashlib
import heapq
import json
import mmap
from pathlib import Path
import runpy
import struct
import sys
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
k1 = runpy.run_path(str(ROOT/'experiments/link_gap_census_2026_12_23/k1-elf.py'))
from elf_image import Elf, sha256

NAMES = ('libchromium-impl.so', 'libv8.so', 'libnode.so')
PAGE = 4096
CATS = ('vtable', 'typeinfo', 'function_pointer_table', 'string_pointer_array', 'other_data', 'no_symbol')


@contextmanager
def mapped(path):
    with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        yield Elf(data)


def match(runtime, debug):
    name, expected = runtime.debuglink()
    actual = zlib.crc32(debug.data)
    result = dict(build_id=runtime.build_id(), debug_build_id=debug.build_id(),
                  expected_crc32=f'{expected:08x}', actual_crc32=f'{actual:08x}',
                  debug_name=name, debug_sha256=hashlib.sha256(debug.data).hexdigest())
    if not result['build_id'] or result['build_id'] != result['debug_build_id'] or actual != expected:
        raise ValueError(f'debuinfo identity mismatch: {name}')
    return result


def sections(elf, names):
    return {name:elf.sections[name][4] if name in elf.sections else 0 for name in names}


def arm_symbols(elf, table):
    hdr = elf.unpack('HHIIIIIHHHHHH', 16)
    shoff, shent = hdr[5], hdr[10]
    index, _, _, offset, size = elf.sections[table]
    _, _, _, _, _, _, link, _, _, step = elf.unpack('IIIIIIIIII', shoff + index * shent)
    _, _, _, _, pool, _, _, _, _, _ = elf.unpack('IIIIIIIIII', shoff + link * shent)
    for at in range(offset, offset + size, step):
        n, val, length, info, _, shndx = elf.unpack('IIIBBH', at)
        yield (val, length, info & 15, shndx,
               elf.data[pool+n:elf.data.find(b'\0',pool+n)].decode(errors='replace') if n else '')


def dynamic_relocations(elf):
    hdr = elf.unpack('HHIIIIIHHHHHH', 16)
    for index, kind, _, offset, size in elf.sections.values():
        if kind not in (4, 9):
            continue
        _, _, flags, _, _, _, _, _, _, step = elf.unpack('IIIIIIIIII', hdr[5]+index*hdr[10])
        if not flags & 2:
            continue
        for at in range(offset, offset+size, step):
            target, info = elf.unpack('II', at)
            if info & 255:
                yield target, info & 255, info >> 8, elf.unpack('i', at+8)[0] if kind == 4 else None


def impl_static(elf):
    kinds = Counter((kind, bool(sym)) for _, kind, sym, _ in dynamic_relocations(elf))
    tags = defaultdict(list)
    for tag, value in struct.iter_unpack('<iI', elf.section_data('.dynamic')):
        if tag == 0:
            break
        tags[tag].append(value)
    dynsym = elf.section_data('.dynsym')
    exports = sum(bool(n and index and info >> 4 in (1, 2, 10) and vis & 3 in (0, 3))
                  for n, _, _, info, vis, index in struct.iter_unpack('<IIIBBH', dynsym))
    return dict(
        relocation_types={f'{kind}:{"symbol" if sym else "no_symbol"}': n
                          for (kind, sym), n in sorted(kinds.items())},
        dynsym_entries=len(dynsym)//16,
        defined_visible_dynamic_exports=exports,
        defined_visible_dynamic_export_record_bytes=16*exports,
        dt_symbolic=16 in tags or any(v & 2 for v in tags[30]),
        bind_now=24 in tags or any(v & 8 for v in tags[30]) or any(v & 1 for v in tags[0x6ffffffb]),
        dt_relr=36 in tags,
        sections=sections(elf, ('.text','.dynsym','.dynstr','.gnu.hash',
                                 '.ARM.extab','.ARM.exidx','.data.rel.ro')))


def page_attribution(runtime, debug, segments):
    rw = [x for x in segments if x['type'] == 1 and x['flags'] & 2]
    relro = [x for x in segments if x['type'] == 0x6474e552]
    def contains(ranges, address):
        return any(p['vaddr'] <= address < p['vaddr']+p['memsz'] for p in ranges)
    def read_ptr(address):
        for x in rw:
            v = address-x['vaddr']
            if 0 <= v <= x['filesz']-4:
                return runtime.unpack('I', x['offset']+v)[0]
        return 0

    funcs, objects = set(), []
    for val,length,kind,section,name in arm_symbols(debug,'.symtab'):
        if not name or not section or not val:
            continue
        if kind in (2,10):
            funcs.add(val & ~1)
        elif kind in (0,1) and length and contains(rw+relro,val):
            fixed = 'vtable' if name.startswith('_ZTV') else 'typeinfo' if name.startswith(('_ZTI','_ZTS')) else ''
            objects.append((val,length,fixed))
    objects.sort()
    ro = runtime.sections.get('.rodata')
    dynsyms = list(arm_symbols(runtime, '.dynsym'))

    def pointer_kind(address, kind, index, explicit):
        sym = dynsyms[index] if index else None
        # GLOB_DAT and JUMP_SLOT carry the symbol directly. TLS and COPY do not
        # describe ordinary pointer tables.
        if sym and kind in (2, 21, 22) and sym[2] in (2, 10):
            return 'function'
        if kind != 23 and (kind != 2 or not sym or not sym[3]):
            return ''
        pointer = read_ptr(address) if explicit is None else explicit
        if sym:
            pointer = (pointer + sym[0]) & 0xffffffff
        if pointer & ~1 in funcs:
            return 'function'
        if ro and ro[2] <= pointer < ro[2]+ro[4]:
            pos = ro[3]+pointer-ro[2]
            end = runtime.data.find(b'\0',pos,min(ro[3]+ro[4],pos+256))
            if end > pos and all(c in (9,10,13) or 32 <= c < 127 for c in runtime.data[pos:end]):
                return 'string'
        return ''

    rows = []
    pool = []
    current = 0
    pointer_evidence = defaultdict(Counter)
    excluded, categories = Counter(), Counter()
    for address,kind,index,explicit in sorted(dynamic_relocations(runtime)):
        lane = 'relative' if kind == 23 else 'symbolic' if index else 'other_dynamic'
        if not contains(rw+relro,address):
            excluded[lane] += 1
            continue
        while current < len(objects) and objects[current][0] <= address:
            val,length,fixed = objects[current]
            heapq.heappush(pool, (not bool(fixed),length,-val,current))
            current += 1
        while pool and objects[pool[0][-1]][0]+objects[pool[0][-1]][1] <= address:
            heapq.heappop(pool)
        obj = pool[0][-1] if pool else -1
        if obj >= 0 and not objects[obj][2]:
            pointer_evidence[obj][pointer_kind(address,kind,index,explicit)] += 1
        rows.append((address,lane,obj,contains(relro,address)))
    pages = defaultdict(Counter)
    for address,lane,obj,in_relro in rows:
        cat = 'no_symbol'
        if obj >= 0:
            ea = pointer_evidence[obj]
            cat = objects[obj][2] or (
                'function_pointer_table' if len(ea) == 1 and ea['function'] >= 2 else
                'string_pointer_array' if len(ea) == 1 and ea['string'] >= 2 else 'other_data')
        pages[address//PAGE]['relro' if in_relro else 'non_relro'] += 1
        pages[address//PAGE][lane] += 1
        pages[address//PAGE][cat] += 1
        categories[lane,cat] += 1

    out, dominant = [], Counter()
    bound = 0
    for page,counts in sorted(pages.items()):
        present = {cat:counts[cat] for cat in CATS if counts[cat]}
        peak = max(present.values())
        choices = [cat for cat,n in present.items() if n == peak]
        primary = choices[0] if len(choices)==1 else 'mixed_tie'
        dominant[primary] += 1
        only_vtables = present.keys() <= {'vtable','typeinfo'}
        bound += only_vtables
        out.append(dict(page_vaddr=f'0x{page*PAGE:08x}', dominant=primary,
                        vtable_typeinfo_only=only_vtables, **{k:counts[k] for k in
                        ('relro','non_relro','relative','symbolic','other_dynamic',*CATS)}))
    return out, dict(pages=len(pages), pages_with_relro=sum(bool(q['relro']) for q in out),
                     vtable_typeinfo_only=bound, dominant_pages=dominant,
                     relocations_by_lane={lane:{cat:categories[lane,cat] for cat in CATS}
                                          for lane in ('relative','symbolic','other_dynamic')},
                     outside_scope=excluded)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scratch',type=Path)
    p.add_argument('k1_elf_evidence',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    decoder=runpy.run_path(str(ROOT/'experiments/reloc_dirty_page_census_2026_12_10/census.py'))['decode_relr']
    with args.k1_elf_evidence.open(newline='') as stream:
        cohort={Path(x['path']).name:x for x in csv.DictReader(stream)
                if x['source_package']=='chromium-efl' and x['linker_class']=='LLD-other'}
    assert len(cohort)==15 and set(NAMES)<=cohort.keys()
    relr, impl = [],{}
    for name,row in cohort.items():
        keys=('relative_entries','relative_bytes','eligible_relative_bytes','relr_encoded_bytes','relr_potential_bytes')
        old={k:int(row[k]) for k in keys}
        relr.append(dict(elf=name,sha256=row['sha256'],**old, basis='K-1 exact frozen ELF'))
        if name not in NAMES:
            continue
        binary=args.scratch/name
        debug,=list((args.scratch/'debug').rglob(name+'.debug'))
        assert sha256(binary)==row['sha256']
        with mapped(binary) as elf,mapped(debug) as dbgf:
            identity=match(elf,dbgf)
            kind, seg, _, _=k1['headers'](elf,32)
            now=k1['relative'](elf,kind,[x for x in seg if x['type']==1 and x['flags']&2],decoder)
            for key,val in old.items():
                if key=='relr_potential_bytes':
                    assert now['eligible_relative_bytes']-now['relr_encoded_bytes']==val
                else:
                    assert now[key]==val
            relr[-1].update(basis='recomputed, round-trip and K-1 match')
            identity['comments']=dbgf.section_data('.comment').decode(errors='replace').strip('\0').split('\0')
            identity['sections']=sections(elf,('.text','.rel.dyn','.rel.plt','.ARM.exidx','.ARM.extab',
                                              '.dynsym','.dynstr','.gnu.hash','.data.rel.ro'))
            identity['dynamic']=k1['dynamic'](elf)['needed']
            if name=='libchromium-impl.so':
                pages,rollup=page_attribution(elf,dbgf,seg)
                impl=rollup
                k1['inputs']['save_csv'](args.output/'w1-pages.csv',pages)
                k1['inputs']['save_json'](args.output/'w1-impl-static.json',impl_static(elf))
            elif name=='libv8.so':
                pages,rollup=page_attribution(elf,dbgf,seg)
                k1['inputs']['save_csv'](args.output/'w1-v8-pages.csv',pages)
                k1['inputs']['save_json'](args.output/'w1-v8-dirty-summary.json',rollup)
            k1['inputs']['save_json'](args.scratch/(name+'-identity.json'),identity)
    k1['inputs']['save_csv'](args.output/'w1-relr.csv',relr)
    k1['inputs']['save_json'](args.output/'w1-dirty-summary.json',impl)
    k1['inputs']['save_json'](args.output/'w1-elf-identities.json',{
        name:json.loads((args.scratch/(name+'-identity.json')).read_text()) for name in NAMES})
    print(json.dumps(impl,sort_keys=True))


if __name__=='__main__':
    main()
