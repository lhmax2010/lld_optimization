#!/usr/bin/env python3
"""Freeze only the OBS solver-selected RPMs by their published digests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = 'https://download.tizen.org/RBS/TIZEN/Tizen/'
SNAPSHOTS = {'base':'Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108',
             'unified':'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307'}

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def read_primary(path):
    with gzip.open(path,'rb') as stream:
        for _,node in ET.iterparse(stream,events=('end',)):
            if not node.tag.endswith('}package'):
                continue
            loc=node.find('{*}location').get('href')
            ver=node.find('{*}version').attrib
            chk=node.find('{*}checksum')
            yield loc,(node.findtext('{*}name'),ver.get('epoch','0'),ver['ver'],ver['rel'],
                       node.findtext('{*}arch'),chk.text,chk.get('type'))
            node.clear()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--metadata',type=Path,required=True)
    p.add_argument('--solver',type=Path,required=True)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--local-only',action='store_true')
    a=p.parse_args()
    selections={}
    for line in a.solver.read_text().splitlines():
        if not line.endswith('.rpm'):
            continue
        name,filename=line.split(' ',1)
        rel=Path(filename).relative_to(a.metadata.resolve())
        role,*parts=rel.parts
        selections[role,'/'.join(parts)]=name
    if not selections:
        raise SystemExit('empty dependency closure')
    records={}
    for role,snapshot in SNAPSHOTS.items():
        (a.root/role).mkdir(parents=True,exist_ok=True)
        md=ET.parse(a.metadata/role/'repodata/repomd.xml').getroot()
        entry=md.find('{*}data[@type="primary"]')
        pc=a.metadata/role/entry.find('{*}location').get('href')
        if sha(pc)!=entry.findtext('{*}checksum'):
            raise ValueError('primary checksum mismatch')
        for loc,attributes in read_primary(pc):
            if (role,loc) not in selections:
                continue
            name,epoch,ver,rel,arch,digest,algo=attributes
            if name!=selections[role,loc] or algo!='sha256' or arch not in {'armv7l','noarch'}:
                raise ValueError(f'invalid metadata for {name} in {role}')
            records[role,loc]=dict(repo=role,name=name,epoch=epoch,version=ver,release=rel,arch=arch,
                                  sha256=digest,url=f'{ROOT}{snapshot}/repos/standard/packages/{loc}')
    if records.keys()!=selections.keys():
        raise ValueError('metadata did not resolve exactly the selected dependency inputs')
    def obtain(item):
        (role,loc),row=item
        output=a.root/role/Path(loc).name
        ok=output.is_file() and sha(output)==row['sha256']
        if not ok and not a.local_only:
            tmp=output.with_suffix('.rpm.part')
            result=subprocess.run(['curl','-fsS','--proto','=https','--max-time','120','-o',tmp,row['url']],
                                  capture_output=True)
            if not result.returncode and sha(tmp)==row['sha256']:
                tmp.rename(output)
                ok=True
        return dict(**row,verified='PASS' if ok else 'FAIL')
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(obtain,sorted(records.items())))
    with a.manifest.open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    passed=sum(r['verified']=='PASS' for r in rows)
    print(f'{passed}/{len(rows)} verified')
    if passed!=len(rows):
        raise SystemExit(1)

if __name__=='__main__':
    main()
