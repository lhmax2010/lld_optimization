#!/usr/bin/env python3
"""Collect public RBS repository metadata. Never fetch RPM payloads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

from census import write_csv

BASE = 'https://download.tizen.org/RBS/TIZEN/Tizen/'
FAMILY = ('Base', 'Unified')
ALLOWED = re.compile(
    re.escape(BASE)
    + r'Tizen-(Base|Unified)-Toolchain/(?:tizen-(base|unified)-toolchain_'
    + r'\d{8}\.\d{6}/repos/standard/(?:source/|packages/)(?:repodata/'
    + r'(?:repomd\.xml|[0-9a-f]+-primary\.xml\.gz))?)?\Z'
)

def collect(url, scratch, requests):
    if not ALLOWED.fullmatch(url):
        raise ValueError('not an allow-listed metadata URL')
    target = scratch / hashlib.sha256(url.encode()).hexdigest()
    result = subprocess.run(
        ['curl', '--silent', '--show-error', '--max-time', '35', '--proto', '=https',
         '--output', str(target), '--write-out', '%{http_code}', url],
        capture_output=True, text=True,
    )
    content = target.read_bytes() if target.exists() else b''
    ok = result.returncode == 0 and result.stdout == '200'
    requests.append(dict(url=url, http=result.stdout or 'UNKNOWN',
                         sha256=hashlib.sha256(content).hexdigest() if ok else '',
                         bytes=len(content) if ok else '', curl_exit=result.returncode))
    return content if ok else None

def read_repo(url, scratch, requests):
    repomd = collect(urljoin(url, 'repodata/repomd.xml'), scratch, requests)
    if repomd is None:
        return dict(status='REPOMD_UNAVAILABLE', packages=[])
    root = ET.fromstring(repomd)
    primary = root.find('{*}data[@type="primary"]')
    loc = primary.find('{*}location').get('href')
    checksum = primary.find('{*}checksum')
    url = urljoin(url, loc)
    data = collect(url, scratch, requests)
    if data is None or hashlib.new(checksum.get('type'), data).hexdigest() != checksum.text:
        return dict(status='PRIMARY_UNAVAILABLE_OR_SHA_MISMATCH', packages=[])
    packages = []
    for _, node in ET.iterparse(gzip.open(scratch / hashlib.sha256(url.encode()).hexdigest(), 'rb'), events=('end',)):
        if not node.tag.endswith('}package'):
            continue
        version = node.find('{*}version').attrib
        name = node.findtext('{*}name')
        arch = node.findtext('{*}arch')
        if arch in ('armv7l', 'noarch', 'src', 'nosrc'):
            packages.append(dict(
                name=name, arch=arch, ver=version['ver'], rel=version['rel'],
                epoch=version.get('epoch','0'), vcs=version.get('vcs',''),
                checksum=node.findtext('{*}checksum'),
                source=node.findtext('{*}format/{*}sourcerpm'),
                requires=[n.attrib for n in node.findall('{*}format/{*}requires/{*}entry')],
                provides=[n.attrib for n in node.findall('{*}format/{*}provides/{*}entry')],
            ))
        node.clear()
    return dict(status='PASS', packages=packages)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--scratch', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.scratch.mkdir(parents=True, exist_ok=True)
    requests = []
    work = {}
    for name in FAMILY:
        url = f'{BASE}Tizen-{name}-Toolchain/'
        content = collect(url, a.scratch, requests)
        if content:
            pattern = rf'href="(tizen-{name.lower()}-toolchain_\d{{8}}\.\d{{6}})/"'
            for snapshot in sorted(set(re.findall(pattern, content.decode('ascii', errors='ignore')))):
                for kind in ('source', 'packages'):
                    work[snapshot, kind] = urljoin(url, f'{snapshot}/repos/standard/{kind}/')
    if work:
        latest = max((key for key in work if key[0].startswith('tizen-unified') and key[1] == 'source'),
                     default=None)
        if latest:
            collect(work[latest], a.scratch, requests)
    def read(item):
        (snapshot, kind), url = item
        return dict(snapshot=snapshot, kind=kind, url=url, **read_repo(url, a.scratch, requests))
    with ThreadPoolExecutor(max_workers=4) as pool:
        catalog = list(pool.map(read, work.items()))
    (a.scratch / 'catalog.json.gz').write_bytes(gzip.compress(json.dumps(catalog).encode()))
    write_csv(a.output / 'metadata-access.csv', sorted(requests, key=lambda r:r['url']))
    write_csv(a.output / 'metadata-repositories.csv', [
        {**{k:v for k,v in row.items() if k != 'packages'}, 'package_count':len(row['packages'])}
        for row in catalog
    ] or [dict(snapshot='', kind='', url='', status='INDEX_UNAVAILABLE', package_count=0)])

if __name__ == '__main__':
    main()
