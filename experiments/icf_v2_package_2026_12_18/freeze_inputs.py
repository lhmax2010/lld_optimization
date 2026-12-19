#!/usr/bin/env python3
"""Freeze the published dali-adaptor dependency closure and comparison RPMs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'dynsym_rollout_g9_2026_12_18'))
from freeze import CONFIG_SHA, SNAPSHOTS, build_ids, catalogue, download, sha, write_csv

SRPM = 'dali3-adaptor-3.0.0-1.src.rpm'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('metadata','solver','published-log','source','configuration','spec','scratch','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--cache',type=Path,nargs='+',required=True)
    a = p.parse_args()
    xml = ET.parse(a.metadata/'unified-build.xml')
    assert xml.findtext('id')==SNAPSHOTS['unified'].split('/')[-1]
    assert xml.findtext('base_id')==SNAPSHOTS['base'].split('/')[-1]
    assert sha(a.configuration)==CONFIG_SHA
    index = {(r['repo'],r['href']):r for role in SNAPSHOTS
             for r in catalogue(a.metadata,role,f'{role}-primary.gz',role)}
    wanted = []
    for line in a.solver.read_text().splitlines():
        if line.endswith('.rpm'):
            name,location = line.split(' ',1)
            role,arch,filename = Path(location).parts[-3:]
            record = index[role,f'{arch}/{filename}']
            assert record['name']==name
            wanted.append(record)
    publication = a.published_log.read_text(errors='replace')
    installs = {int(i):n for i,n in re.findall(
        r'\[\s*(\d+)/459\]\s+(?:keeping|cumulate|installing)\s+(\S+)',publication)}
    assert len(wanted)==len(installs)==459
    assert sorted(installs.values())==build_ids(wanted)
    ref = [r for r in index.values() if r['repo']=='unified'
           and r['srpm']==SRPM and r['arch'] in {'armv7l','noarch'}]
    src, = (r for r in catalogue(a.metadata,'unified-src','unified-src-primary.gz','unified')
            if r['href']==SRPM)
    assert sha(a.source)==src['sha256'] and len(ref)==10
    assert all(row['vcs']==src['vcs'] for row in ref)
    repos = a.scratch/'frozen-repos'
    reference = a.scratch/'reference'
    for directory in (reference,*(repos/role for role in SNAPSHOTS)):
        directory.mkdir(parents=True,exist_ok=True)

    def acquire(record,is_reference=False):
        filename = Path(record['href']).name
        cache = [root/record['repo']/filename for root in a.cache]
        cache.extend(root/filename for root in a.cache)
        return download(record,reference if is_reference else repos/record['repo'],cache)

    with ThreadPoolExecutor(max_workers=7) as workers:
        frozen = list(workers.map(acquire,wanted))
        published = list(workers.map(lambda r:acquire(r,True),ref))
    write_csv(a.output/'frozen-inputs.csv',frozen)
    write_csv(a.output/'published-rpms.csv',published)
    failures = [r['name'] for r in frozen+published if not r['verified']]
    if not failures:
        for role in SNAPSHOTS:
            subprocess.run(['createrepo_c','--quiet',str(repos/role)],check=True)
        conf = repos/'frozen_project.conf'
        shutil.copyfile(a.configuration,conf)
        deps = subprocess.check_output(['/usr/lib/build/createrepomddeps',
                                        *(str(repos/role)+'/' for role in SNAPSHOTS)])
        (repos/'deps').write_bytes(deps)
        solve = subprocess.run(['/usr/lib/build/expanddeps','--dist',str(conf),
                                '--archpath','armv7l','--depfile',str(repos/'deps'),str(a.spec)],
                               text=True,capture_output=True)
        (repos/'solve.txt').write_text(solve.stdout)
        (repos/'solve.err').write_text(solve.stderr)
        targets = {(r['repo'],Path(r['href']).name) for r in frozen}
        found = {tuple(Path(line.split(' ',1)[1]).parts[-2:])
                 for line in solve.stdout.splitlines() if line.endswith('.rpm')}
        if solve.returncode or targets!=found:
            failures.append('local_459_closure_mismatch')
    result = dict(source=src,published_build_log_sha256=sha(a.published_log),
                  build_xml_sha256=sha(a.metadata/'unified-build.xml'),project_config_sha256=CONFIG_SHA,
                  dependency_count=len(frozen),same_public_nvr_count=len(installs),
                  dependency_reused=sum(r['acquisition']=='REUSED' for r in frozen),
                  dependency_downloaded=sum(r['acquisition']=='DOWNLOAD' and r['verified'] for r in frozen),
                  reference_count=len(published),
                  reference_downloaded=sum(r['acquisition']=='DOWNLOAD' and r['verified'] for r in published),
                  failures=failures)
    (a.output/'freeze-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(bool(failures))


if __name__=='__main__':
    main()
