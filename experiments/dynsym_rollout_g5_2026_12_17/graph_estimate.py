#!/usr/bin/env python3
"""Partition WebAPI plugins and estimate export metadata using the G-2 parser."""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'dynsym_rollout_g2_2026_12_17'))
from whitelist_preflight import ABI_PREFIXES, str_delta

PACKAGE = 'webapi-plugins-profile_common.armv7l'
GLOBAL_PRELOAD = {'libtizen.so','libtizen_common.so','libtizen_application.so','libtizen_utils.so'}


def write(path, rows):
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    p=argparse.ArgumentParser()
    for key in ('published','image','index','details','closure','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    index=json.load(gzip.open(a.index,'rt'))
    details={r['path']:r for r in json.load(gzip.open(a.details,'rt')) if r['image']=='rootfs.img'}
    exports=defaultdict(set)
    imports=set()
    needed=defaultdict(set)
    for path,row in index.items():
        imports.update(row['imports'])
        for name in row['needed']:
            needed[name].add(path)
        if row['scope']=='dso':
            for name,_,_,_ in row['exports']:
                exports[name].add(path)
    dl=set(json.loads(a.closure.read_text())['lookup_names'])
    group={path:row for path,row in index.items() if row['package']==PACKAGE}
    by_name={Path(path).name:path for path in group}
    common={name for name in by_name if needed[name] or name in GLOBAL_PRELOAD}
    graph,provides,estimate=[],[],[]
    for name,path in sorted(by_name.items()):
        row=group[path]
        data=(a.published/path.lstrip('/')).read_bytes()
        assert hashlib.sha256(data).hexdigest()==row['sha256']
        alias=a.image/'usr/lib/tizen-extensions-crosswalk'/name
        assert alias.is_symlink() and str(alias.readlink())==path,(name,'missing profile alias')
        owned={sym[0] for sym in row['exports']}
        assert dl <= owned
        users=sorted(needed[name])
        preload=name in GLOBAL_PRELOAD
        role='DT_NEEDED_PROVIDER' if users else 'GLOBAL_PRELOAD_PROTECTED' if preload else 'LEAF'
        providers=sorted(set(row['needed']) & common)
        graph.append(dict(dso=name,role=role,published_sha256=row['sha256'],image_alias='/usr/lib/tizen-extensions-crosswalk/'+name,
                          dt_needed_users_count=len(users),dt_needed_users=';'.join(users),
                          global_preload=preload,crosswalk_entry=';'.join(sorted(dl)),
                          direct_protected_providers=';'.join(providers)))
        for provider in providers:
            provided={x[0] for x in index[by_name[provider]]['exports']}
            matches=sorted(set(row['imports']) & provided)
            provides.append(dict(dso=name,role=role,provider=provider,scope='DT_NEEDED_AND_MATCHING_NAME',
                                 imported_names=len(matches),names=';'.join(matches)))
        keeper=dl | (imports & owned)
        nonfunc_duplicate={sym for sym,kind,_,_ in row['exports']
                           if (kind in {0,1,5,6} or sym.startswith(ABI_PREFIXES))
                           and bool(exports[sym]-{path})}
        keeper.update(nonfunc_duplicate)
        # Protect any other non-mangled extension/SDK name even without a linked consumer.
        keeper.update(symbol for symbol in owned if not symbol.startswith('_Z'))
        hidden=owned-keeper
        entries=[sym for sym in row['exports'] if sym[0] in hidden]
        symbol_bytes=sum(sym[2] for sym in entries)
        strings=str_delta(data,details[path],hidden)
        hash_bytes=min(4*len(entries),row['gnu_hash'])
        estimate.append(dict(dso=name,role=role,baseline_exports=len(row['exports']),
                             retained_names=len(keeper),d13_nonfunctions=len(nonfunc_duplicate),
                             hypothetical_hidden_entries=len(entries),
                             dynsym_proxy=symbol_bytes,dynstr_proxy=strings,gnu_hash_proxy=hash_bytes,
                             proxy_bytes=symbol_bytes+strings+hash_bytes,
                             eligible_proxy_bytes=symbol_bytes+strings+hash_bytes if role=='LEAF' else 0))
    assert len(graph)==45
    write(a.output/'dso-graph.csv',graph)
    write(a.output/'protected-provider-imports.csv',provides)
    ranked=sorted(estimate,key=lambda r:(-r['eligible_proxy_bytes'],r['dso']))
    write(a.output/'estimate.csv',ranked)
    leaves=[r for r in ranked if r['role']=='LEAF']
    leaf_names=[r['dso'] for r in leaves]
    (a.output/'leaf-targets.txt').write_text('\n'.join(sorted(leaf_names))+'\n')
    result=dict(eligible_leaf_count=len(leaves),zero_dt_needed_count=sum(not r['dt_needed_users_count'] for r in graph),
                direct_provider_count=sum(r['role']=='DT_NEEDED_PROVIDER' for r in graph),
                additional_global_preload_exclusions=sum(r['role']=='GLOBAL_PRELOAD_PROTECTED' for r in graph),
                proxy_totals={k:sum(row[k] for row in leaves)
                              for k in ('dynsym_proxy','dynstr_proxy','gnu_hash_proxy','eligible_proxy_bytes')},
                top10=[{'dso':r['dso'],'bytes':r['eligible_proxy_bytes']} for r in leaves[:10]])
    (a.output/'graph-estimate-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':
    main()
