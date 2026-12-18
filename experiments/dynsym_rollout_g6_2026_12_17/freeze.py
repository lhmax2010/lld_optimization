#!/usr/bin/env python3
"""Populate a two-snapshot cache with the audited RPM closure."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit

EXPECTED = {
    'base':'Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108',
    'unified':'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307',
}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser()
    for k in ('ledger','reused','frozen','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--offline',action='store_true')
    a=p.parse_args()
    rows=list(csv.DictReader(a.ledger.open()))
    assert len(rows)==637
    paths=set()
    for row in rows:
        role=row['repo']
        u=urlsplit(row['url'])
        prefix='/RBS/TIZEN/Tizen/'+EXPECTED[role]+'/repos/standard/packages/'
        assert u.scheme=='https' and u.netloc=='download.tizen.org' and u.path.startswith(prefix)
        assert re.fullmatch(r'[0-9a-f]{64}',row['sha256'])
        key=(role,Path(u.path).name)
        assert key not in paths
        paths.add(key)

    def populate(row):
        role=row['repo']
        filename=row['url'].rsplit('/',1)[1]
        original=a.reused/role/filename
        target=a.frozen/role/filename
        digest=row['sha256']
        cached=original.is_file() and sha(original)==digest
        status='PASS'
        code='LOCAL'
        if not (target.is_file() and sha(target)==digest):
            if cached:
                try:
                    os.link(original,target)
                except OSError:
                    shutil.copyfile(original,target)
            elif not a.offline:
                partial=target.with_suffix('.rpm.part')
                r=subprocess.run(['curl','--fail','--silent','--show-error','--proto','=https',
                                  '--retry','1','--max-time','180','-o',partial,
                                  '--write-out','%{http_code}',row['url']],capture_output=True,text=True)
                code=r.stdout or '000'
                if not r.returncode and code=='200' and sha(partial)==digest:
                    partial.replace(target)
                else:
                    status='FAIL'
            else:
                status='FAIL'
        if status=='PASS' and sha(target)!=digest:
            status='FAIL'
        return dict(**row,origin='REUSED_HASH_MATCH' if cached else 'SUPPLEMENT',http=code,verified=status)

    with ThreadPoolExecutor(max_workers=8) as pool:
        result=list(pool.map(populate,rows))
    with (a.output/'frozen-inputs.csv').open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(result[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(result)
    summary=dict(total=len(result),reused=sum(r['origin']=='REUSED_HASH_MATCH' for r in result),
                 supplement=sum(r['origin']=='SUPPLEMENT' and r['verified']=='PASS' for r in result),
                 verified=sum(r['verified']=='PASS' for r in result),
                 failures=[dict(name=r['name'],http=r['http']) for r in result if r['verified']!='PASS'])
    (a.output/'freeze-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,sort_keys=True))
    raise SystemExit(bool(summary['failures']))

if __name__=='__main__':
    main()
