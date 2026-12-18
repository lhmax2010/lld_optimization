#!/usr/bin/env python3
"""Measure filter A/B, versioned imports, ABI and the actual constructor slot."""
import argparse
import csv
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

EXPERIMENTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(EXPERIMENTS/'dynsym_rollout_g6_2026_12_17'),
                str(EXPERIMENTS/'dynsym_rollout_g4_2026_12_17')]
from baseline import sha, write_csv
from static_check import elf, rooted_file

NAME = 'libnnstreamer_filter_tensorflow2-lite.so'
GUEST_FILTER = Path('usr/lib/nnstreamer/filters') / NAME
METRICS = ('.dynsym','.dynstr','.gnu.hash','.text','.rodata')
ABI_FIELDS = ('needed','version','soname','runpath','stack','relro','bind_now','textrel')


def run(*argv):
    return subprocess.check_output(argv,text=True,stderr=subprocess.PIPE)


def needed_exports(root, target):
    providers = set()
    defined = set()
    missing = set()
    queue = [(GUEST_FILTER,target)]
    while queue:
        key,path = queue.pop()
        if path in providers:
            continue
        providers.add(path)
        data = elf(path)
        if path!=target:
            defined.update(data['defnames'])
        extra = []
        for runpath in data['runpath']:
            origin = '/'+str(Path(key).parent)
            extra.extend(d.replace('${ORIGIN}',origin).replace('$ORIGIN',origin) for d in runpath.split(':'))
        for name in data['needed']:
            guests = [name] if name.startswith('/') else [f'{d}/{name}' for d in (*extra,'/usr/lib','/lib')
                                                           if d.startswith('/')]
            for guest in guests:
                found = rooted_file(root,guest)
                if found:
                    queue.append((guest,found))
                    break
            else:
                missing.add(name)
    return defined,sorted(missing),len(providers)-1


def init_array(path):
    sections = run('readelf','-SW',path)
    section = re.search(r'^\s*\[\s*\d+\]\s+\.init_array\s+INIT_ARRAY\s+'
                        r'([a-f0-9]+)\s+([a-f0-9]+)\s+([a-f0-9]+)',sections,re.M)
    vaddr,offset,size = (int(s,16) for s in section.groups())
    with path.open('rb') as f:
        f.seek(offset)
        entries = struct.unpack(f'<{size//4}I',f.read(size))
    dynsym = run('readelf','--dyn-syms','-W',path)
    addresses = set(int(address,16) for address in re.findall(
        r'^\s*\d+:\s+([a-f0-9]+)\s+\d+\s+FUNC.*\s+init_filter_tflite$',dynsym,re.M))
    relocations = run('readelf','-rW',path)
    relative = set(int(address,16) for address in re.findall(
        r'^([a-f0-9]+)\s+\S+\s+R_ARM_RELATIVE\b',relocations,re.M))
    absolute = {int(slot,16):int(value,16) for slot,value in re.findall(
        r'^([a-f0-9]+)\s+\S+\s+R_ARM_ABS32\s+([a-f0-9]+)\s+init_filter_tflite$',
        relocations,re.M)}
    slots = [dict(slot=i,relocation='R_ARM_RELATIVE')
             for i,value in enumerate(entries) if value in addresses and vaddr+4*i in relative]
    slots.extend(dict(slot=i,relocation='R_ARM_ABS32') for i,addend in enumerate(entries)
                 if addend==0 and absolute.get(vaddr+4*i) in addresses)
    return dict(entry_count=len(entries),constructor_slots=slots)


def permissions(x):
    headers = run('readelf','-lW',x)
    return [s.strip() for s in re.findall(
        r'^\s+LOAD\s+0x\w+\s+0x\w+\s+0x\w+\s+0x\w+\s+0x\w+\s+([RWE ]+)\s+0x\w+$',headers,re.M)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('work','baseline-rpm','candidate-rpm','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a = p.parse_args()
    paths = [a.work/side/GUEST_FILTER for side in ('baseline','candidate')]
    x,y = map(elf,paths)
    metrics = dict(ELF=tuple(f.stat().st_size for f in paths))
    metrics.update({n:(x['sections'][n],y['sections'][n]) for n in METRICS})
    metrics['runtime_RPM'] = (a.baseline_rpm.stat().st_size,a.candidate_rpm.stat().st_size)
    write_csv(a.output/'size-ab.csv',[dict(metric=m,baseline_bytes=b,candidate_bytes=c,delta_bytes=c-b,
                                           delta_percent=f'{100*(c-b)/b:.4f}') for m,(b,c) in metrics.items()])
    fields = {n:x[n]==y[n] for n in ABI_FIELDS}
    fields['PT_LOAD_permissions'] = permissions(paths[0])==permissions(paths[1])
    fields['no_new_strong_undefined'] = not y['strong']-x['strong']
    for flag in ('--requires','--provides'):
        fields['rpm'+flag] = run('rpm','-qp',flag,a.baseline_rpm)==run('rpm','-qp',flag,a.candidate_rpm)
    with (a.output/'filter-allowlist.csv').open() as f:
        allowed = {n['name'] for n in csv.DictReader(f)}
    expected = {n:v for n,v in x['exports'].items() if n.partition('@')[0] in allowed}
    fields['kept_exports_exact'] = expected==y['exports']
    sides = {}
    for side,path,item in zip(('baseline','candidate'),paths,(x,y),strict=True):
        versions,missing,providers = needed_exports(a.work/side,path)
        undefined = item['strong']
        sides[side] = dict(sha256=sha(path),strong_imports=len(undefined),
                           resolved=len(undefined & versions),unresolved=sorted(undefined - versions),
                           missing_dt_needed=missing,reachable_providers=providers,
                           exports=len(item['exports']),init_array=init_array(path))
    b,c = (v['init_array'] for v in sides.values())
    result = dict(abi=fields,strict_abi_pass=all(fields.values()),sides=sides,
                  removed_strong_undefined=sorted(x['strong']-y['strong']),
                  added_strong_undefined=sorted(y['strong']-x['strong']),
                  strong_resolution_pass=all(not r['unresolved'] and not r['missing_dt_needed'] for r in sides.values()),
                  constructor_pass=(b==c and len(b['constructor_slots'])==1))
    (a.output/'static-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(dict(result,sizes=metrics),sort_keys=True))
    raise SystemExit(not all(result[k] for k in ('strict_abi_pass','strong_resolution_pass','constructor_pass')))


if __name__ == '__main__':
    main()
