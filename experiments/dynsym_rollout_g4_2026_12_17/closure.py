#!/usr/bin/env python3
"""Check nnfw backend lookup and immutable image consumer evidence."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re

TARGETS = {'libbackend_cpu.so','libbackend_ruy.so','libbackend_train.so'}
FACTORIES = {'onert_backend_create','onert_backend_destroy'}
CORE = '/usr/lib/libonert_core.so'


def main():
    p=argparse.ArgumentParser()
    for arg in ('source','image','index','output'):
        p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args()
    manager='runtime/onert/core/src/compiler/BackendManager.cc'
    code=(a.source/manager).read_text()
    starts=list(re.finditer(r'\bdlsym\s*\(',code))
    names={m[1] for m in re.finditer(r'\bdlsym\(handle, "([^"]+)"\)',code)}
    assert len(starts)==len(names)==2 and names==FACTORIES
    assert '"libbackend_" + backend + SHARED_LIB_EXT' in code
    idx=json.load(gzip.open(a.index,'rt'))
    objects={path:data for path,data in idx.items()
             if Path(path).name in TARGETS or path==CORE}
    assert set(Path(path).name for path in objects)==TARGETS | {'libonert_core.so'}
    for path, data in objects.items():
        elf=a.image/path.lstrip('/')
        assert hashlib.sha256(elf.read_bytes()).hexdigest()==data['sha256'], path
    edges=[]
    for path, data in objects.items():
        name=Path(path).name
        defined={row[0] for row in data['exports']}
        if name in TARGETS:
            assert names <= defined, path
        for caller, c in idx.items():
            if name not in c['needed']:
                continue
            if name not in TARGETS and caller not in objects:
                continue
            assert hashlib.sha256((a.image/caller.lstrip('/')).read_bytes()).hexdigest()==c['sha256'],caller
            matches=sorted(set(c['imports']) & defined)
            edges.append(dict(caller=caller,provider=path,needed=name,matched_names=len(matches),
                              consumer_sha256=c['sha256'],provider_sha256=data['sha256']))
    with (a.output/'image-link-edges.csv').open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(edges[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(sorted(edges,key=lambda e:(e['caller'],e['provider'])))
    counts={name:sum(row['needed']==name for row in edges) for name in sorted(TARGETS)}
    result=dict(status='PASS',backend_lookup_names=sorted(names),dt_needed_users=counts,
                total_image_elf=len(idx))
    (a.output/'closure.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
