#!/usr/bin/env python3
"""Verify Crosswalk lookup call sites and find image loaders missed by filename scans."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re

SITES={
    'lwe':('lwe','third_party/deviceapi/src/Extension.cpp'),
    'chromium':('chromium','tizen_src/chromium_impl/components/xwalk_extensions/browser/xwalk_extension.cc'),
    'wrt_node':('chromium','wrt/src/service/node/xwalk_extension_node.cc'),
    'desc_gentool':('webapi','src/tool/desc_gentool.cc'),
}


def call_sites(path):
    source=path.read_text()
    records=[]
    for m in re.finditer(r'\bdlsym\s*\(\s*([^,]+),\s*([^\n]+?)\)',source):
        arg=m[2].strip()
        records.append(dict(line=source.count('\n',0,m.start())+1,
                            handle=m[1].strip(),name=arg.strip('"') if re.fullmatch(r'"[^"\\]+"',arg) else 'UNKNOWN'))
    return records


def main():
    p=argparse.ArgumentParser()
    for key in ('lwe','chromium','webapi','image','index','details','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    sources={}
    for key,(repo,relative) in SITES.items():
        path=getattr(a,repo)/relative
        records=call_sites(path)
        assert [x['name'] for x in records]==['XW_Initialize'],key
        sources[key]=dict(file=relative,lookup=records,source_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    index=json.load(gzip.open(a.index,'rt'))
    details={r['path']:r for r in json.load(gzip.open(a.details,'rt')) if r['image']=='rootfs.img'}
    seen=[]
    for path,row in index.items():
        if not {'dlopen','dlsym'} <= set(row['lookup_apis']):
            continue
        data=(a.image/path.lstrip('/')).read_bytes()
        literal=b'XW_Initialize\0'
        if literal not in data:
            continue
        sections=[s for s in details[path]['sections'] if s['type']==1 and s['flags']&2 and not s['flags']&4]
        if not any(literal in data[s['offset']:s['offset']+s['size']] for s in sections):
            continue
        assert hashlib.sha256(data).hexdigest()==row['sha256']
        seen.append(dict(path=path,sha256=row['sha256'],source=row['source']))
    expected={'/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so',
              '/usr/share/chromium-efl/lib/libchromium-impl.so',
              '/usr/lib/tizen-extensions-crosswalk/libnode-runtime.so'}
    observed={r['path'] for r in seen}
    result=dict(lookup_names=['XW_Initialize'],source_lookup_sites=sources,
                image_xw_loader_literals=sorted(seen,key=lambda r:r['path']),
                other_loader_literal_candidates=sorted(observed-expected),
                expected_loaders_with_literal=sorted(observed&expected),
                names_status='PASS',coverage='sha-checked image literal screen and published-source Crosswalk call sites')
    (a.output/'closure.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':
    main()
