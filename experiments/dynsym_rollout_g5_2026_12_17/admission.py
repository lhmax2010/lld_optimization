#!/usr/bin/env python3
"""Compare the saved metadata-only resolver result to the published build inputs."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT='https://download.tizen.org/RBS/TIZEN/Tizen/'
SNAPSHOTS={'base':'Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108',
           'unified':'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser()
    for key in ('metadata','source-primary','solver','warnings','buildxml','buildlog','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    build=ET.parse(a.buildxml).getroot()
    assert build.findtext('id')==SNAPSHOTS['unified'].split('/')[-1]
    assert build.findtext('base_id')==SNAPSHOTS['base'].split('/')[-1]
    chosen={}
    for line in a.solver.read_text().splitlines():
        if not line.endswith('.rpm'):
            continue
        name,full=line.split(' ',1)
        role,*parts=Path(full).relative_to(a.metadata).parts
        chosen[role,'/'.join(parts)]=name
    records={}
    for role,snapshot in SNAPSHOTS.items():
        base=a.metadata/role
        item=ET.parse(base/'repodata/repomd.xml').getroot().find('{*}data[@type="primary"]')
        primary=base/item.find('{*}location').attrib['href']
        assert sha(primary)==item.findtext('{*}checksum')
        for node in ET.parse(gzip.open(primary,'rb')).getroot():
            filename=node.find('{*}location').attrib['href']
            if (role,filename) not in chosen:
                continue
            identity=node.find('{*}version').attrib
            name=node.findtext('{*}name')
            assert name==chosen[role,filename]
            records[role,filename]=dict(repo=role,name=name,epoch=identity.get('epoch','0'),
                version=identity['ver'],release=identity['rel'],arch=node.findtext('{*}arch'),
                sha256=node.findtext('{*}checksum'),url=f'{ROOT}{snapshot}/repos/standard/packages/{filename}')
    assert records.keys()==chosen.keys()
    observed={int(m[1]):m[3] for m in re.finditer(r'\[\s*(\d+)/637\]\s+(keeping|cumulate|installing)\s+(\S+)',
                                              a.buildlog.read_text())}
    assert len(observed)==len(records)==637
    nvr={f"{row['name']}-{row['version']}-{row['release']}" for row in records.values()}
    matched=len(nvr & set(observed.values()))
    warns=a.warnings.read_text().splitlines()
    missing=[line for line in warns+a.solver.read_text().splitlines()
             if re.search(r'nothing provides|unresolvable',line,re.I)]
    with (a.output/'baseline-dependencies.csv').open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(next(iter(records.values()))),lineterminator='\n')
        w.writeheader()
        w.writerows(row for _,row in sorted(records.items()))
    sources=[e for e in ET.parse(gzip.open(a.source_primary,'rb')).getroot()
             if e.findtext('{*}name')=='webapi-plugins' and e.findtext('{*}arch')=='src']
    assert len(sources)==1
    source=sources[0]
    srpm=[dict(entry.attrib) for entry in source.findall('{*}format/{*}requires/{*}entry')]
    result=dict(base=build.findtext('base_id'),unified=build.findtext('id'),
                build_xml_sha256=sha(a.buildxml),source_nevr='webapi-plugins-2.92-0',
                source_vcs=source.find('{*}version').get('vcs'),source_requires_count=len(srpm),
                metadata_solver_selected=len(records),published_log_nevr_matches=matched,
                missing_provider_diagnostics=missing,solver_warnings=warns,
                source_metadata_sha256=sha(a.source_primary),baseline_exact_bytes='NOT_TESTED')
    (a.output/'baseline-admission.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':
    main()
