#!/usr/bin/env python3
"""Freeze the G-8 OBS closure and all published ARMv7l/noarch nnstreamer RPMs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

ROOT = 'https://download.tizen.org/RBS/TIZEN/Tizen/'
SNAPSHOTS = {
    'base': 'Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108',
    'unified': 'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307',
}
SRPM = 'nnstreamer-2.7.0-0.src.rpm'
CONFIG_SHA = '4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write_csv(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def catalogue(metadata, repotype, filename, role):
    repomd = ET.parse(metadata / f'{repotype}-repomd.xml')
    identifier = repomd.find('{*}data[@type="primary"]/{*}checksum').text
    path = metadata / filename
    if sha(path) != identifier:
        raise ValueError(f'{filename}: checksum mismatch')
    with gzip.open(path, 'rb') as stream:
        for p in ET.parse(stream).getroot():
            v = p.find('{*}version')
            arch = p.findtext('{*}arch')
            href = p.find('{*}location').get('href')
            digest = p.findtext('{*}checksum')
            if not re.fullmatch('[a-f0-9]{64}', digest):
                raise ValueError(href)
            directory = 'source' if arch == 'src' else 'packages'
            yield dict(repo=role, name=p.findtext('{*}name'), epoch=v.get('epoch', '0'),
                       version=v.get('ver'), release=v.get('rel'), arch=arch, vcs=v.get('vcs', ''),
                       srpm=p.findtext('{*}format/{*}sourcerpm') or '', sha256=digest, href=href,
                       url=f'{ROOT}{SNAPSHOTS[role]}/repos/standard/{directory}/{href}')


def download(row, directory, cache):
    filename = Path(row['href']).name
    target = directory / filename
    expected = row['sha256']
    origin = 'LOCAL_G9'
    code = 'LOCAL'
    if not (target.is_file() and sha(target) == expected):
        for candidate in cache:
            if candidate.is_file() and sha(candidate) == expected:
                part = target.with_suffix('.link')
                part.unlink(missing_ok=True)
                try:
                    os.link(candidate, part)
                except OSError:
                    shutil.copyfile(candidate, part)
                part.replace(target)
                origin = 'REUSED'
                break
        else:
            origin = 'DOWNLOAD'
            part = target.with_suffix('.part')
            r = subprocess.run(['curl', '--proto', '=https', '--fail', '--silent', '--show-error',
                                '--retry', '1', '--max-time', '240', '--output', str(part),
                                '--write-out', '%{http_code}', row['url']],
                               text=True,capture_output=True)
            code = r.stdout or '000'
            if r.returncode == 0 and sha(part) == expected:
                part.replace(target)
    ok = target.is_file() and sha(target) == expected
    return dict(row, acquisition=origin, http=code, verified=ok)


def build_ids(rows):
    return sorted(f"{p['name']}-{p['version']}-{p['release']}" for p in rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('metadata','solver','configuration','spec','source','scratch','output','published-log'):
        p.add_argument('--'+key, type=Path, required=True)
    p.add_argument('--cache', type=Path, nargs='+',required=True)
    a = p.parse_args()
    cfg = ET.parse(a.metadata/'unified-build.xml')
    if any(cfg.findtext(f) != SNAPSHOTS[k].split('/')[-1]
           for f,k in [('id','unified'),('base_id','base')]):
        raise ValueError('unexpected build.xml pair')
    if sha(a.configuration) != CONFIG_SHA:
        raise ValueError('unexpected project configuration')
    by_href = {(r['repo'], r['href']):r for role in SNAPSHOTS
               for r in catalogue(a.metadata,role,f'{role}-primary.gz',role)}
    closure = []
    for line in a.solver.read_text().splitlines():
        if not line.endswith('.rpm'):
            continue
        name, path = line.split(' ',1)
        role, arch, rpm = Path(path).parts[-3:]
        record = by_href[role,f'{arch}/{rpm}']
        if record['name'] != name:
            raise ValueError(f'{name}: source resolution identity mismatch')
        closure.append(record)
    if len({(r['repo'], r['href']) for r in closure}) != len(closure) or len(closure) != 345:
        raise ValueError('expected a unique 345-RPM closure')
    published_log = a.published_log.read_text(errors='replace')
    installs = {int(i):name for i,name in re.findall(
        r'\[\s*(\d+)/345\]\s+(?:keeping|cumulate|installing)\s+(\S+)', published_log)}
    if sorted(installs.values()) != build_ids(closure):
        raise ValueError('published resolver NEVR set mismatch')
    refs = [r for r in by_href.values() if r['repo'] == 'unified'
            and r['srpm']==SRPM and r['arch'] in {'armv7l','noarch'}]
    source, = (r for r in catalogue(a.metadata,'unified-src','unified-src-primary.gz','unified')
               if r['href']==SRPM)
    if sha(a.source) != source['sha256'] or len(refs) != 29:
        raise ValueError('source RPM or reference set changed')
    if not all(r['vcs']==source['vcs'] for r in refs):
        raise ValueError('mixed published VCS')
    repos = a.scratch/'frozen-repos'
    reference = a.scratch/'reference'
    for dest in (reference, *(repos/role for role in SNAPSHOTS)):
        dest.mkdir(parents=True,exist_ok=True)

    def freeze(row, reference_only=False):
        filename = Path(row['href']).name
        candidates = [parent/row['repo']/filename for parent in a.cache]
        candidates.extend(parent/filename for parent in a.cache)
        return download(row, reference if reference_only else repos/row['repo'], candidates)

    with ThreadPoolExecutor(max_workers=8) as pool:
        frozen = list(pool.map(freeze,closure))
        published = list(pool.map(lambda r: freeze(r,True),refs))
    write_csv(a.output/'frozen-inputs.csv',frozen)
    write_csv(a.output/'published-rpms.csv',published)
    failures = [r['name'] for r in frozen+published if not r['verified']]
    if not failures:
        for role in SNAPSHOTS:
            subprocess.run(['createrepo_c','--quiet',str(repos/role)],check=True)
        conf = repos/'frozen_project.conf'
        shutil.copyfile(a.configuration,conf)
        dirs = [str(repos/role)+'/' for role in SNAPSHOTS]
        deps = subprocess.check_output(['/usr/lib/build/createrepomddeps',*dirs])
        (repos/'deps').write_bytes(deps)
        solve = subprocess.run(['/usr/lib/build/expanddeps','--dist',str(conf),
                                '--archpath','armv7l','--depfile',str(repos/'deps'),str(a.spec)],
                               text=True,capture_output=True)
        (repos/'solve.txt').write_text(solve.stdout)
        (repos/'solve.err').write_text(solve.stderr)
        expected = {(r['repo'], Path(r['href']).name) for r in frozen}
        local = {tuple(Path(line.split(' ',1)[1]).parts[-2:])
                 for line in solve.stdout.splitlines() if line.endswith('.rpm')}
        if solve.returncode or local != expected:
            failures.append('local_345_closure_mismatch')
    summary = dict(source=source, published_log_sha256=sha(a.published_log),
                   build_xml_sha256=sha(a.metadata/'unified-build.xml'), project_config_sha256=CONFIG_SHA,
                   closure=len(frozen), matches_published_log=len(installs),
                   reused=sum(r['acquisition']=='REUSED' for r in frozen),
                   downloaded=sum(r['acquisition']=='DOWNLOAD' and r['verified'] for r in frozen),
                   reference_count=len(published),
                   reference_downloaded=sum(r['acquisition']=='DOWNLOAD' and r['verified'] for r in published),
                   failures=failures)
    (a.output/'freeze-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,sort_keys=True))
    raise SystemExit(bool(failures))


if __name__ == '__main__':
    main()
