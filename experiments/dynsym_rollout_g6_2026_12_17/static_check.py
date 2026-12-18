#!/usr/bin/env python3
"""Measure WebAPI package A/B and resolve strong versioned imports."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from baseline import BUILD, MODULES, ROOT, sha, write_csv
sys.path.append(str(Path(__file__).resolve().parent.parent/'dynsym_rollout_g4_2026_12_17'))
from verify import elf

FIELDS=('.dynsym','.dynstr','.gnu.hash','.text','.rodata')
ABI=('soname','needed','version','runpath','stack','relro','bind_now','textrel')
PRELOAD=('libtizen.so','libtizen_application.so','libtizen_utils.so')
LOADERS=('/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so',
         '/usr/share/chromium-efl/lib/libchromium-impl.so','/usr/lib/tizen-extensions-crosswalk/libnode-runtime.so')


def rooted_file(root, guest):
    """Follow guest absolute symlink targets inside the same mounted root."""
    path=PurePosixPath(guest)
    for _ in range(24):
        pending=[]
        link=False
        parts=path.parts[1:]
        for i,part in enumerate(parts):
            if part=='..':
                if pending:
                    pending.pop()
                continue
            pending.append(part)
            here=root.joinpath(*pending)
            if here.is_symlink():
                target=here.readlink()
                if not target.is_absolute():
                    target=PurePosixPath('/',*pending[:-1])/target
                path=PurePosixPath(target,*parts[i+1:])
                link=True
                break
        if not link:
            return here if here.is_file() else None
    raise ValueError('symlink cycle')


def closure(module, variant, target):
    system_paths=['/usr/lib','/lib']
    for config in (target/'etc/ld.so.conf', *sorted((target/'etc/ld.so.conf.d').glob('*.conf'))):
        if config.is_file():
            for line in config.read_text().splitlines():
                directory=line.partition('#')[0].strip()
                if directory.startswith('/') and directory not in system_paths:
                    system_paths.append(directory)
    pending=[(module,elf(module)),*((variant/x,elf(variant/x)) for x in PRELOAD)]
    visited=set()
    defined=set()
    missing=set()
    while pending:
        path,item=pending.pop()
        if path in visited:
            continue
        visited.add(path)
        if path!=module:
            defined.update(item['defnames'])
        search=list(system_paths)
        origin='/usr/lib/tizen-extensions-crosswalk/common' if path.is_relative_to(variant) else (
            '/'+str(path.parent.relative_to(target)))
        for field in item['runpath']:
            for directory in field.split(':'):
                resolved=directory.replace('${ORIGIN}',origin).replace('$ORIGIN',origin)
                if resolved.startswith('/'):
                    search.insert(0,resolved)
        for soname in item['needed']:
            found=variant/soname
            if not found.is_file():
                found=next((hit for directory in search
                            if (hit:=rooted_file(target,os.path.join(directory,soname)))),None)
            if found is None:
                missing.add(soname)
            else:
                pending.append((found,elf(found)))
    return defined,missing


def query(rpm,flag):
    return subprocess.check_output(['rpm','-qp',flag,rpm],text=True,stderr=subprocess.PIPE)


def main():
    p=argparse.ArgumentParser()
    for key in ('baseline','candidate','baseline-rpm','candidate-rpm','baseline-attempt','candidate-attempt',
                'target','image','leaves','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    oldmods,newmods=a.baseline/MODULES,a.candidate/MODULES
    leaves=set(a.leaves.read_text().splitlines())
    assert len(leaves)==40
    libraries=sorted(p.name for p in oldmods.glob('*.so'))
    assert len(libraries)==45 and set(libraries)=={p.name for p in newmods.glob('*.so')}
    loader_dependencies={pair for file in LOADERS for pair in elf(a.image/file.lstrip('/'))['defnames']}
    sizes,abis,resolution,loader_only=[],[],[],[]
    totals=Counter()
    for name in libraries:
        x,y=[elf(d/name) for d in (oldmods,newmods)]
        changes={'ELF':((oldmods/name).stat().st_size,(newmods/name).stat().st_size)}
        changes.update({field:(x['sections'].get(field,0),y['sections'].get(field,0)) for field in FIELDS})
        for k,(b,c) in changes.items():
            sizes.append(dict(dso=name,metric=k,baseline_bytes=b,candidate_bytes=c,delta_bytes=c-b,
                              delta_pct=f'{100*(c-b)/b:.4f}' if b else '0'))
            totals[k,'baseline']+=b
            totals[k,'candidate']+=c
        abis.append(dict(dso=name,**{k:x[k]==y[k] for k in ABI},
                         export_global=y['exports'].get('XW_Initialize')==('FUNC','GLOBAL','DEFAULT'),
                         retained_bindings_equal=all(x['exports'].get(k)==v for k,v in y['exports'].items()),
                         baseline_exports=len(x['exports']),candidate_exports=len(y['exports'])))
        if name not in leaves:
            continue
        for label,variant,record in (('baseline',oldmods,x),('candidate',newmods,y)):
            available,missing=closure(variant/name,variant,a.target)
            imports=record['strong']
            need_loader=sorted(imports-available)
            unresolved=[(n,v) for n,v in need_loader if (n,v) not in loader_dependencies]
            resolution.append(dict(dso=name,side=label,strong=len(imports),from_needed_preloads=len(imports & available),
                                   loader_only=len(need_loader),unknown=len(unresolved),missing_needed=';'.join(sorted(missing))))
            loader_only.extend(dict(dso=name,side=label,symbol=n,version=v,resolves_from_image_loader=(n,v) in loader_dependencies)
                              for n,v in need_loader)
    for metric in ('ELF',)+FIELDS:
        b,c=totals[metric,'baseline'],totals[metric,'candidate']
        sizes.append(dict(dso='all_45',metric=metric,baseline_bytes=b,candidate_bytes=c,delta_bytes=c-b,
                          delta_pct=f'{100*(c-b)/b:.4f}' if b else '0'))
    b,c=a.baseline_rpm.stat().st_size,a.candidate_rpm.stat().st_size
    sizes.append(dict(dso='common_runtime_rpm',metric='RPM',baseline_bytes=b,candidate_bytes=c,
                      delta_bytes=c-b,delta_pct=f'{100*(c-b)/b:.4f}'))
    for name,rows in (('size-ab.csv',sizes),('abi.csv',abis),('resolution.csv',resolution)):
        write_csv(a.output/name,rows)
    if loader_only:
        write_csv(a.output/'loader-only-symbols.csv',loader_only)
    else:
        (a.output/'loader-only-symbols.csv').write_text('dso,side,symbol,version,resolves_from_image_loader\n')
    loader_sets=[{(row['dso'],row['symbol'],row['version']) for row in loader_only if row['side']==side}
                 for side in ('baseline','candidate')]
    rpm_abi={flag:query(a.baseline_rpm,flag)==query(a.candidate_rpm,flag) for flag in ('--requires','--provides')}
    desc={}
    for label,attempt,variant in (('baseline',a.baseline_attempt,oldmods),('candidate',a.candidate_attempt,newmods)):
        built=attempt/ROOT/BUILD/'plugins.json'
        packed=variant/'plugins.json'
        desc[label]=dict(build_sha256=sha(built),packed_sha256=sha(packed),
                         size=built.stat().st_size,installed_matches=built.read_bytes()==packed.read_bytes())
    desc_match=(a.baseline_attempt/ROOT/BUILD/'plugins.json').read_bytes()==(
                a.candidate_attempt/ROOT/BUILD/'plugins.json').read_bytes()
    summary=dict(strict_abi_pass=all(rpm_abi.values()) and all(all(e[k] for k in ABI) for e in abis),
                 rpm_abi=rpm_abi,global_leaf_entries=sum(x['export_global'] for x in abis if x['dso'] in leaves),
                 imports={label:dict(strong=sum(r['strong'] for r in resolution if r['side']==label),
                                     needed_preloads=sum(r['from_needed_preloads'] for r in resolution if r['side']==label))
                          for label in ('baseline','candidate')},
                 closure_pass=all(not r['missing_needed'] and not r['unknown'] for r in resolution)
                                  and loader_sets[0]==loader_sets[1],
                 loader_only_symbols=len(loader_sets[0]),loader_only_lists_equal=loader_sets[0]==loader_sets[1],
                 desc_gentool_in_build=desc,desc_gentool_build_output_matches=desc_match,
                 top5_elf=sorted((r for r in sizes if r['dso'] in leaves and r['metric']=='ELF'),
                                 key=lambda r:r['delta_bytes'])[:5])
    (a.output/'static-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,sort_keys=True))


if __name__=='__main__':
    main()
