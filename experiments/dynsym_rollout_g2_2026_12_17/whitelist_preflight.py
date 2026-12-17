#!/usr/bin/env python3
"""Build a static allowlist screen, with missing runtime/build contracts explicit."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import re
import struct

from census import sha, write_csv

PILOT = 'inference-engine-tflite.armv7l'
LOADER = '/usr/lib/libinference-engine-interface-common.so.0.5.2'
ABI_PREFIXES = ('_ZGV', '_ZZ', '_ZTI', '_ZTS', '_ZTV', '_ZTT', '_ZTC')
CPP_SCOPES = re.compile(r'(19InferenceEngineImpl|24InferenceEngineInterface)')
PLUGINS = {'EngineCommonInit', 'EngineCommonDestroy'}
CONFIG = ('/hal/etc/inference/inference_engine_backend_path.ini', '/inference/inference_engine.ini')
NAMES = {0:'NOTYPE',1:'OBJECT',2:'FUNC',5:'COMMON',6:'TLS',10:'IFUNC'}
RETAIN_DYNSTR_TAGS = {
    1, 14, 15, 29, 0x6ffffefa, 0x6ffffefb, 0x7ffffffd, 0x7fffffff,
}
def indexed_rootfs(root, name, expected):
    fn = root / name.lstrip('/')
    if not fn.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'{name}: escapes extracted root')
    data = fn.read_bytes()
    if sha(data) != expected:
        raise ValueError(f'{name}: ELF SHA mismatch')
    return data

def str_delta(data, record, hidden):
    sections = {s['name']: s for s in record['sections']}
    if record['elf_class'] != 32:
        raise ValueError('whitelist analysis expects ELF32')
    def contents(name):
        s = sections[name]
        return data[s['offset']:s['offset']+s['size']]
    def unpack(fmt, payload, offset):
        return struct.unpack_from(('<' if record['endian']=='little' else '>')+fmt, payload, offset)
    strings = contents('.dynstr')
    syms = contents('.dynsym')
    keep_offsets = {0}
    skip_offsets = set()
    dynsym_size = sections['.dynsym']['entsize']
    for start in range(0,len(syms),dynsym_size):
        offset, _, _, info, visibility, index = unpack('IIIBBH',syms,start)
        export = index and info >> 4 in (1,2,10) and visibility & 3 in (0,3)
        if export and offset and strings[offset:strings.index(0,offset)].decode(
                errors='backslashreplace') in hidden:
            skip_offsets.add(offset)
        else:
            keep_offsets.add(offset)
    dynamic = contents('.dynamic')
    for start in range(0,len(dynamic),8):
        tag, value = unpack('II',dynamic,start)
        if tag in RETAIN_DYNSTR_TAGS:
            keep_offsets.add(value)
    for name, hdr, aux, aux_name_i, off_i, next_i, count_i in (
        ('.gnu.version_r','HHIII','IHHII',3,3,4,1),
        ('.gnu.version_d','HHHHIII','II',0,5,6,3),
    ):
        if name not in sections:
            continue
        table = contents(name)
        offset = 0
        for _ in range(sections[name]['info']):
            rec = unpack(hdr,table,offset)
            if name=='.gnu.version_r':
                keep_offsets.add(rec[2])
            item = offset+rec[off_i]
            for _ in range(rec[count_i]):
                sub = unpack(aux,table,item)
                keep_offsets.add(sub[aux_name_i])
                item += sub[-1]
            offset += rec[next_i]
    kept, removed = bytearray(len(strings)), bytearray(len(strings))
    for offsets, buf in ((keep_offsets,kept),(skip_offsets,removed)):
        for offset in offsets:
            size = strings.index(0,offset)+1-offset
            buf[offset:offset+size] = b'\x01'*size
    return sum(x and not y for x,y in zip(removed,kept,strict=True))

def main():
    p = argparse.ArgumentParser()
    for name in ('rootfs','details','index','output'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    elves = json.load(gzip.open(a.index,'rt'))
    details = {r['path']:r for r in json.load(gzip.open(a.details,'rt')) if r['image']=='rootfs.img'}
    dsos = {path:r for path,r in elves.items() if r['package']==PILOT and r['scope']=='dso'}
    exports = defaultdict(set)
    image_defs = defaultdict(set)
    imported = defaultdict(set)
    for path, row in elves.items():
        for name in row['imports']:
            imported[name].add(path)
        if row['scope']=='dso':
            for name, kind, _, _ in row['exports']:
                image_defs[name].add(path)
                if path in dsos:
                    exports[name].add(kind)
    memberships = {name:sites.intersection(dsos) for name,sites in image_defs.items() if name in exports}
    whitelist, hidden, affected_function_names, external_function_names = [], set(), set(), set()
    for name,kinds in sorted(exports.items()):
        other_dsos = image_defs[name] - dsos.keys()
        nonfunction = bool(kinds & {0,1,5,6}) or name.startswith(ABI_PREFIXES)
        reasons = []
        if name in imported:
            reasons.append('D2_IMAGE_UNDEFINED_NAME')
        if name in PLUGINS:
            reasons.append('D2_CONFIG_LOADER_ENTRY')
        if not name.startswith('_Z'):
            reasons.append('D2_ALL_C_LINKAGE_NAMES')
        if CPP_SCOPES.search(name):
            reasons.append('D2_CPP_INFERENCE_NAMESPACE')
        if nonfunction and len(memberships[name])>1:
            reasons.append('D13_MULTI_DSO_NONFUNCTION')
        if nonfunction and other_dsos:
            reasons.append('D13_EXTERNAL_DSO_NONFUNCTION')
        if not reasons:
            hidden.add(name)
            if not nonfunction and kinds & {2,10}:
                if len(memberships[name])>1:
                    affected_function_names.add(name)
                if other_dsos:
                    external_function_names.add(name)
        whitelist.append(dict(name=name, elf_types='|'.join(NAMES.get(k,str(k)) for k in sorted(kinds)),
                              decision='RETAIN' if reasons else 'HIDE_IF_CLOSURE_PROVEN',
                              reason=';'.join(reasons), image_import_elf=len(imported.get(name,[])),
                              pilot_defining_dsos=len(memberships[name]), outside_defining_dsos=len(other_dsos)))
    rows = []
    for path, elf in dsos.items():
        data = indexed_rootfs(a.rootfs,path,elf['sha256'])
        entries = [x for x in elf['exports'] if x[0] in hidden]
        sym = sum(x[2] for x in entries)
        strings = str_delta(data,details[path],hidden)
        est_hash = min(4*len(entries),elf['gnu_hash'])
        rows.append(dict(elf=path,sha256=elf['sha256'],base_exports=len(elf['exports']),
                         hide_entries=len(entries),dynsym_proxy=sym,dynstr_proxy=strings,
                         gnu_hash_proxy=est_hash,total_proxy=sym+strings+est_hash))
    ldr = elves[LOADER]
    ldata = indexed_rootfs(a.rootfs,LOADER,ldr['sha256'])
    aliases = {elf['soname'] for elf in dsos.values()} | {Path(path).name for path in dsos}
    incl = {path for path,row in elves.items() if aliases.intersection(row['needed'])}
    if ldr['lookup_apis'] != ['dlopen','dlsym'] or not all(name.encode()+b'\0' in ldata for name in sorted(PLUGINS | set(CONFIG))):
        raise ValueError('backend loader evidence changed')
    consumers = [
        dict(elf=LOADER,sha256=ldr['sha256'],relation='CONFIG_BACKEND_LOADER_CANDIDATE',
             evidence='dlopen;dlsym;'+ ';'.join(sorted(PLUGINS))+ ';'+';'.join(CONFIG)),
    ]
    consumers += [dict(elf=path,sha256=elves[path]['sha256'],relation='PILOT_DT_NEEDED',
                       evidence=';'.join(sorted(aliases.intersection(elves[path]['needed'])))) for path in sorted(incl)]
    for path,row in sorted(elves.items()):
        if ldr['soname'] in row['needed']:
            consumers.append(dict(elf=path,sha256=row['sha256'],relation='INTERFACE_DT_NEEDED',
                                  evidence=ldr['soname']))
    retained = [r for r in whitelist if r['decision']=='RETAIN']
    summary = dict(
        package=PILOT, elf_count=len(dsos), retain_names=len(retained),
        retain_by_type=dict(Counter(r['elf_types'] for r in retained)),
        retain_by_rule=dict(Counter(reason for r in retained for reason in r['reason'].split(';'))),
        hidden_names=len(hidden), hidden_entries=sum(r['hide_entries'] for r in rows),
        hidden_multi_defined_functions=len(affected_function_names),
        hidden_functions_also_defined_by_outside_dso=len(external_function_names),
        byte_proxy={key:sum(r[key] for r in rows) for key in ('dynsym_proxy','dynstr_proxy','gnu_hash_proxy','total_proxy')},
        direct_elf_count=len(incl),interface_importer_count=sum(r['relation']=='INTERFACE_DT_NEEDED' for r in consumers),
        verified_own_sdk_headers=0, sdk_contract='UNKNOWN', configured_runtime_closure='UNKNOWN',
        package_build_time_use='UNKNOWN', build_admission='DO_NOT_BUILD',
    )
    write_csv(a.output/'pilot-allowlist-screen.csv',whitelist)
    write_csv(a.output/'pilot-proxy.csv',rows)
    write_csv(a.output/'pilot-consumer-evidence.csv',consumers)
    (a.output/'pilot-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,indent=2,sort_keys=True))

if __name__=='__main__':
    main()
