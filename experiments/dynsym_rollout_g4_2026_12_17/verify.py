#!/usr/bin/env python3
"""Measure shipped ELF/RPM deltas and verify ABI and isolated nnfw A/B evidence."""
import argparse
import csv
from collections import Counter
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess

from admit import elf_files, sha

TARGETS = ('cpu','ruy','train')
METRICS = ('.dynsym','.dynstr','.gnu.hash','.text','.rodata')
FACTORIES = ('onert_backend_create','onert_backend_destroy')
SYM = re.compile(r'^\s*\d+:\s+[0-9a-f]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)')
BACKEND = 'usr/lib/nnfw/backend'
PKG = 'nnfw-1.28.0-1'


def run(*cmd):
    return subprocess.check_output(cmd,text=True,stderr=subprocess.PIPE)


@lru_cache(maxsize=None)
def elf(path):
    dynamic=run('readelf','-dW',path)
    sections=dict((m[1],int(m[2],16)) for m in re.finditer(
        r'^\s*\[\s*\d+\]\s+(\.\S+)\s+\S+\s+[0-9a-f]+\s+[0-9a-f]+\s+([0-9a-f]+)',
        run('readelf','-SW',path),re.M))
    headers=run('readelf','-lW',path)
    needed=re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',dynamic)
    needs=[]
    provider=None
    for line in run('readelf','-VW',path).splitlines():
        m=re.search(r'File: (\S+)',line)
        if m:
            provider=m[1]
        m=re.search(r'Name: (\S+)',line)
        if m and provider:
            needs.append((provider,m[1]))
    strong=set()
    exports={}
    defnames=set()
    for l in run('readelf','--dyn-syms','--wide',path).splitlines():
        m=SYM.match(l)
        if not m:
            continue
        kind,bind,vis,index,symbol=m.groups()
        name,_,suffix=symbol.partition('@')
        if index=='UND':
            if bind=='GLOBAL':
                strong.add((name,suffix))
        elif bind in {'GLOBAL','WEAK','UNIQUE'} and vis in {'DEFAULT','PROTECTED'}:
            exports[symbol]=(kind,bind,vis)
            if not suffix or suffix.startswith('@'):
                defnames.add((name,''))
            if suffix:
                defnames.add((name,suffix.removeprefix('@')))
    return dict(needed=needed,sections=sections,version=needs,strong=strong,exports=exports,defnames=defnames,
                soname=re.findall(r'\(SONAME\).*?\[([^\]]+)\]',dynamic),
                runpath=re.findall(r'\((?:RPATH|RUNPATH)\).*?\[([^\]]+)\]',dynamic),
                stack=re.findall(r'^\s*GNU_STACK .*?\s([RWE ]+)\s+0x[\da-f]+$',headers,re.M),
                relro='GNU_RELRO' in headers,bind_now='BIND_NOW' in dynamic,textrel='TEXTREL' in dynamic)


def resolve(item, level):
    defined=set()
    pending=list(item['needed'])
    visited=set()
    missing=[]
    while pending:
        name=pending.pop()
        if name in visited:
            continue
        visited.add(name)
        path=next((directory/name for directory in level if (directory/name).is_file()),None)
        if path is None:
            missing.append(name)
            continue
        provider=elf(path)
        defined.update(provider['defnames'])
        pending.extend(provider['needed'])
    return dict(needed_names=len(item['strong']),resolved_names=len(item['strong'] & defined),
                missing_dependencies=sorted(missing),
                unresolved=[list(x) for x in sorted(item['strong']-defined)])


def main():
    p=argparse.ArgumentParser()
    for arg in ('baseline','candidate','baseline-rpm','candidate-rpm','target','models','runs','output','probe','qemu'):
        p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args()
    control={}
    for name, obj in elf_files(a.baseline).items():
        if f'/{BACKEND}/' not in name:
            control[name]=sha(obj)==sha(a.candidate/name)
    size=[]
    abi={}
    counts=Counter()
    for backend in TARGETS:
        name=f'libbackend_{backend}.so'
        paths=[root/PKG/BACKEND/name for root in (a.baseline,a.candidate)]
        x,y=[elf(path) for path in paths]
        sizes={'ELF':tuple(path.stat().st_size for path in paths)}
        sizes.update({k:(x['sections'].get(k,0),y['sections'].get(k,0)) for k in METRICS})
        for metric,(b,c) in sizes.items():
            size.append((name,metric,b,c))
            counts[metric,'baseline']+=b
            counts[metric,'candidate']+=c
        resolve_results={}
        for side,item,variant in (('baseline',x,a.baseline),('candidate',y,a.candidate)):
            deps=(variant/PKG/'usr/lib',variant/PKG/BACKEND,a.target/'usr/lib',a.target/'lib')
            resolve_results[side]=resolve(item,deps)
        abi[name]=dict(
            strict={key:x[key]==y[key] for key in ('soname','needed','version','runpath','stack','relro','bind_now','textrel')},
            factory_global={n:y['exports'].get(n)==('FUNC','GLOBAL','DEFAULT') for n in FACTORIES},
            strong_resolution=resolve_results,
            new_exports=sorted(y['exports'].keys()-x['exports'].keys()),
            changed_retained_exports=sum(x['exports'].get(n)!=record for n,record in y['exports'].items()),
            exported_before=len(x['exports']),exported_after=len(y['exports']))
    for metric in ('ELF',)+METRICS:
        size.append(('three_backends',metric,counts[metric,'baseline'],counts[metric,'candidate']))
    size.append(('nnfw','Runtime RPM',a.baseline_rpm.stat().st_size,a.candidate_rpm.stat().st_size))
    with (a.output/'size-ab.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['scope','metric','baseline_bytes','candidate_bytes','delta_bytes','delta_pct'])
        w.writerows((scope,metric,b,c,c-b,f'{100*(c-b)/b:.4f}' if b else '0')
                    for scope,metric,b,c in size)
    rpm={flag:run('rpm','-qp',flag,a.baseline_rpm)==run('rpm','-qp',flag,a.candidate_rpm)
         for flag in ('--provides','--requires')}
    result=dict(controls_byte_identical=control,rpm_abi=rpm,abi=abi)
    result['strict_pass']=all(rpm.values()) and all(all(x['strict'].values()) for x in abi.values())
    result['symbol_gates_pass']=all(
        all(x['factory_global'].values()) and all(not r['unresolved'] and not r['missing_dependencies']
                                                 for r in x['strong_resolution'].values())
        for x in abi.values())
    (a.output/'static-verification.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    trials=[]
    bytes_by_mode={}
    for stage in ('cpu','ruy','train'):
        per_trial=[]
        backend_path=f'/variant/usr/lib/nnfw/backend/libbackend_{stage}.so'
        for path in sorted((a.runs/stage).glob('*/*')):
            loader=(path/'loader.log').read_text(errors='replace')
            output=path/'result.bin'
            payload=output.read_bytes() if output.is_file() else None
            if payload is not None:
                per_trial.append(payload)
            factory_evidence=all(any(
                f"to {backend_path} [0]: normal symbol `{factory}'" in line for line in loader.splitlines())
                for factory in FACTORIES)
            reduced_errors=[line for line in loader.splitlines()
                            if line.startswith(('Error during model loading :','load_model_from_file status='))]
            trials.append(dict(backend=stage,repeat=path.parent.name,side=path.name,
                               status=int((path/'exit-code').read_text()),factory_evidence=factory_evidence,
                               output_bytes=len(payload) if payload is not None else 0,
                               output_sha256=hashlib.sha256(payload).hexdigest() if payload is not None else None,
                               error=reduced_errors,loader_log_sha256=sha(path/'loader.log')))
        bytes_by_mode[stage]=bool(per_trial) and len(set(per_trial))==1 and len(per_trial)>=2
    runtime=dict(qemu_sha256=sha(a.qemu),probe_sha256=sha(a.probe),
                 loader_sha256=sha(a.target/'lib/ld-linux.so.3'),
                 models={str(path.relative_to(a.models)):sha(path) for path in a.models.rglob('*') if path.is_file()},
                 compared_outputs_identical=bytes_by_mode,trials=trials)
    (a.output/'qemu-verification.json').write_text(json.dumps(runtime,indent=2,sort_keys=True)+'\n')
    print('strict ABI',result['strict_pass'],'symbol gates',result['symbol_gates_pass'])
    for name, x in abi.items():
        print(name,x['exported_before'],x['exported_after'],
              [(side,r['resolved_names'],r['needed_names'],r['unresolved']) for side,r in x['strong_resolution'].items()])
    print('control byte identity',sum(control.values()),len(control), 'inference equality',bytes_by_mode)

if __name__=='__main__':
    main()
