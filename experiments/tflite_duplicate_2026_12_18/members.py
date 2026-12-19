#!/usr/bin/env python3
"""Disambiguate same-named archive members and sum attributed link-map bytes."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'dynsym_rollout_g6_2026_12_17'))
from baseline import write_csv

METRICS = ('.text','.rodata')
ARCHIVE = re.compile(r'libtensorflow2-lite\.a\(([^)]+)\)')
MAP_ROW = re.compile(r'^\s*[a-f0-9]+\s+[a-f0-9]+\s+([a-f0-9]+)\s+(\d+)( +)(.*)$')


def normalized(name):
    # Match LLVM's and GNU's different spacing of nested C++ templates.
    return ''.join(name.split())


def ar(path):
    data = path.read_bytes()
    assert data.startswith(b'!<arch>\n')
    view = memoryview(data)
    pos = 8
    members = {}
    by_name = defaultdict(set)
    symbols = []
    offsets = ()
    long_names = b''
    while pos < len(data):
        header = data[pos:pos+60]
        name = header[:16].decode().strip()
        size = int(header[48:58])
        start = pos+60
        body = view[start:start+size]
        if name == '/':
            n, = struct.unpack_from('>I',body)
            offsets = struct.unpack_from(f'>{n}I',body,4)
            symbols = [s.decode() for s in bytes(body[4+4*n:]).split(b'\0') if s]
        elif name == '//':
            long_names = bytes(body)
        else:
            if name.startswith('/'):
                first = int(name[1:])
                name = long_names[first:long_names.index(b'/\n',first)].decode()
            name = name.removesuffix('/')
            by_name[name].add(pos)
            members[pos] = (name,body)
        pos = start+size+(size&1)
    demangled = subprocess.check_output(['c++filt'],input='\n'.join(symbols)+'\n',text=True).splitlines()
    by_symbol = defaultdict(set)
    for offset,raw,dem in zip(offsets,symbols,demangled,strict=True):
        by_symbol[normalized(raw)].add(offset)
        by_symbol[normalized(dem)].add(offset)
    return members,by_name,by_symbol


def section_headers(elf):
    assert bytes(elf[:6])==b'\x7fELF\x01\x01'
    shoff, = struct.unpack_from('<I',elf,32)
    entry,count,names = struct.unpack_from('<HHH',elf,46)
    header = lambda i:struct.unpack_from('<10I',elf,shoff+entry*i)
    name_off,name_size = header(names)[4:6]
    strings = bytes(elf[name_off:name_off+name_size])
    for i in range(1,count):
        idx,_,_,_,_,size,_,_,align,_ = header(i)
        yield strings[idx:strings.index(b'\0',idx)].decode(),size,align


def extract_identities(directory,by_name,by_symbol):
    extracted = {}
    with (directory/'why-extract.tsv').open() as f:
        for row in csv.DictReader(f,delimiter='\t'):
            match = ARCHIVE.search(row['extracted'])
            if not match:
                continue
            name = match[1]
            candidates = by_name[name]
            matched = candidates & by_symbol[normalized(row['symbol'])]
            if len(matched)!=1:
                matched = candidates
            if len(matched)!=1:
                raise ValueError(f'ambiguous extraction: {name}: {row["symbol"]}')
            offset, = matched
            if offset in extracted:
                raise ValueError(f'duplicate extraction of archive offset {offset}')
            extracted[offset]=row['symbol']
    return extracted


def mapped(directory,members,extracted):
    from_sections = defaultdict(set)
    same_names = defaultdict(set)
    for offset in extracted:
        name,body = members[offset]
        same_names[name].add(offset)
        if sum(other_name==name for other_name,_ in members.values()) > 1:
            for section,size,align in section_headers(body):
                from_sections[name,section,size,align].add(offset)
    counts = Counter()
    unresolved = []
    output = ''
    with (directory/'link.map').open() as f:
        for line in f:
            m = MAP_ROW.match(line)
            if not m:
                continue
            size,align,indent,label = int(m[1],16),int(m[2]),len(m[3]),m[4]
            if indent==1:
                output = label.strip()
            if output not in METRICS or indent!=9 or not size or not (member:=ARCHIVE.search(label)):
                continue
            section = label.rsplit(':(',1)[1].removesuffix(')')
            name = member[1]
            options = same_names[name]
            if len(options)>1:
                matched = from_sections[name,section,size,align]
                if len(matched)==1:
                    options = matched
            if len(options)==1:
                counts[next(iter(options)),output,section] += size
            else:
                unresolved.append(dict(member=name,section=section,output_section=output,
                                       bytes=size,possible_offsets=sorted(options)))
    return counts,unresolved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('archive','scratch','output'):
        parser.add_argument('--'+key,type=Path,required=True)
    a = parser.parse_args()
    saved = json.loads((a.output/'link-identities.json').read_text())
    assert all(r['byte_equal'] for r in saved)
    assert {r['archive_sha256'] for r in saved}=={hashlib.sha256(a.archive.read_bytes()).hexdigest()}
    members,by_name,by_symbol = ar(a.archive)
    sides = ('inference','nnstreamer')
    both = {side:extract_identities(a.scratch/side,by_name,by_symbol) for side in sides}
    mappings = {side:mapped(a.scratch/side,members,both[side]) for side in sides}
    common = both['inference'].keys() & both['nnstreamer'].keys()
    union = both['inference'].keys() | both['nnstreamer'].keys()
    sizes = defaultdict(Counter)
    for side,(counts,_ambiguous) in mappings.items():
        for (offset,output,_section),size in counts.items():
            sizes[side][offset,output]+=size
    result = []
    for offset in sorted(union):
        name,body = members[offset]
        record = dict(member=name,archive_offset=offset,member_sha256=hashlib.sha256(body).hexdigest(),
                      scope='common' if offset in common else 'inference_only' if offset in both['inference']
                      else 'nnstreamer_only')
        for side in sides:
            record[f'{side}_trigger']=both[side].get(offset,'')
            for key in METRICS:
                record[f'{side}{key}_bytes']=sizes[side][offset,key]
        result.append(record)
    write_csv(a.output/'members.csv',result)
    left,right = (mappings[side][0] for side in sides)
    matched = {metric:sum(min(left[k],right[k]) for k in left.keys() & right.keys() if k[1]==metric)
               for metric in METRICS}
    detail = {side:dict(extractions=len(both[side]),unique_members=len(both[side])-len(common),
                        common={m:sum(sizes[side][offset,m] for offset in common) for m in METRICS},
                        unique={m:sum(sizes[side][o,m] for o in both[side] if o not in common) for m in METRICS},
                        unattributed=mappings[side][1]) for side in sides}
    report = dict(archive_member_count=len(members),shared_extractions=len(common),
                  sides=detail,same_input_section_bytes=matched)
    (a.output/'member-summary.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    main()
