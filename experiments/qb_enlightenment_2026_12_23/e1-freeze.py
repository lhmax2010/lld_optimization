#!/usr/bin/env python3
"""Recreate the exact B-arm dependency inputs from its retained snapshot."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

BASE='https://download.tizen.org/RBS/TIZEN/Tizen/'
SNAPS={
    'base':'Tizen-Base-Toolchain/tizen-base-toolchain_20261219.095110',
    'unified':'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261222.074058',
}
SRC='enlightenment-0.20.0-tz11_5.1.1.src.rpm'

def sha(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def fetch(url, wanted, destination):
    if not url.startswith(BASE):
        raise ValueError('unsupported input source')
    if not destination.is_file() or sha(destination)!=wanted:
        temp=destination.with_suffix('.part')
        subprocess.run(['curl','--fail','--silent','--show-error','--continue-at','-','--max-time','900',
                        url,'-o',temp],check=True,capture_output=True)
        if sha(temp)!=wanted:
            raise ValueError('download SHA mismatch for '+destination.name)
        temp.replace(destination)
    return sha(destination)

def catalogue(public, role, meta_name):
    md=ET.parse(public/f'{meta_name}-repomd.xml')
    primary=public/f'{meta_name}-primary.gz'
    if sha(primary)!=md.find("{*}data[@type='primary']/{*}checksum").text:
        raise ValueError('snapshot metadata SHA mismatch')
    with gzip.open(primary) as stream:
        for pkg in ET.parse(stream).getroot():
            name=pkg.findtext('{*}name')
            ver=pkg.find('{*}version').attrib
            arch=pkg.findtext('{*}arch')
            href=pkg.find('{*}location').attrib['href']
            section='source' if arch=='src' else 'packages'
            yield dict(repo=role,name=name,arch=arch,version=ver['ver'],release=ver['rel'],vcs=ver.get('vcs',''),
                       nvr=f"{name}-{ver['ver']}-{ver['rel']}",href=href,
                       sha256=pkg.findtext('{*}checksum'),url=BASE+f'{SNAPS[role]}/repos/standard/{section}/{href}')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('public','scratch','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--cache',type=Path,nargs='*',default=[])
    a=p.parse_args()
    if ET.parse(a.public/'b-unified-build.xml').findtext('base_id')!=SNAPS['base'].split('/')[-1]:
        raise ValueError('Unified build.xml selects another Base')
    package_repo=a.scratch/'repositories'
    for role in SNAPS:
        (package_repo/role).mkdir(parents=True,exist_ok=True)
    srpm,=[r for r in catalogue(a.public,'unified','b-source') if r['href']==SRC]
    fetch(srpm['url'],srpm['sha256'],a.scratch/SRC)
    md=ET.parse(a.public/'b-unified-repomd.xml')
    records=[record for record in md.findall('{*}data')
             if record.find('{*}location').attrib['href'].endswith('-build.conf.gz')]
    config_record,=records
    path=config_record.find('{*}location').attrib['href']
    config_url=BASE+SNAPS['unified']+'/repos/standard/packages/'+path
    config_gz=a.scratch/'project.conf.gz'
    config_checksum=fetch(config_url,config_record.find('{*}checksum').text,config_gz)
    config=package_repo/'project.conf'
    config.write_bytes(gzip.decompress(config_gz.read_bytes()))
    holders=defaultdict(list)
    for role in SNAPS:
        for row in catalogue(a.public,role,'b-'+role):
            if row['arch'] in {'armv7l','armv7hl','noarch'}:
                holders[row['nvr']].append(row)
    logged=(a.public/'b-unified-log.txt').read_text(errors='replace')
    requested={int(num):nvr for num,nvr in re.findall(
        r'\[\s*(\d+)/265\]\s+(?:keeping|cumulate|installing)\s+(\S+)',logged)}
    if set(requested)!=set(range(1,266)):
        raise ValueError('incomplete B log package list')
    absent=[nvr for nvr in requested.values() if not holders[nvr]]
    if absent:
        (a.output/'e1-freeze-summary.json').write_text(json.dumps(dict(status='BLOCKED',missing=absent),indent=2)+'\n')
        raise ValueError('snapshot is missing logged RPM providers')
    picked=[holders[nvr][0] for nvr in requested.values()]
    if len({row['name'] for row in picked})!=265:
        raise ValueError('non-unique B dependency list')
    def acquire(row):
        filename=Path(row['href']).name
        dest=package_repo/row['repo']/filename
        for cache in a.cache:
            match=next((x for x in (cache/row['repo']/filename,cache/filename)
                        if x.is_file() and sha(x)==row['sha256']),None)
            if match:
                if not dest.exists():
                    shutil.copyfile(match,dest)
                return dict(row,acquisition='SHA_REUSE')
        try:
            fetch(row['url'],row['sha256'],dest)
        except (subprocess.SubprocessError,OSError,ValueError):
            return dict(row,acquisition='FAILED')
        return dict(row,acquisition='PUBLIC')
    with ThreadPoolExecutor(max_workers=8) as pool:
        manifest=list(pool.map(acquire,picked))
    with (a.output/'e1-frozen-inputs.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(manifest[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(manifest)
    unavailable=[row['nvr'] for row in manifest if row['acquisition']=='FAILED']
    state=dict(status='BLOCKED' if unavailable else 'PASS', packages=len(manifest),
               reused=sum(x['acquisition']=='SHA_REUSE' for x in manifest),source=srpm,
               configuration=dict(url=config_url,compressed_sha256=config_checksum,sha256=sha(config)),
               missing=unavailable)
    (a.output/'e1-freeze-summary.json').write_text(json.dumps(state,indent=2)+'\n')
    print(json.dumps(state,sort_keys=True))
    if unavailable:
        raise SystemExit(1)
    for role in SNAPS:
        subprocess.run(['createrepo_c','--quiet',str(package_repo/role)],check=True)

if __name__=='__main__':
    main()
