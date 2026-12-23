#!/usr/bin/env python3
"""Download only the fixed E-1 public Tizen inputs, with response hashes."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import csv
import hashlib
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

BASE = 'https://download.tizen.org/RBS/TIZEN/Tizen/'
SNAPSHOTS = {
    'b-base': ('Base', '20261219.095110'),
    'b-unified': ('Unified', '20261222.074058'),
    'official-base': ('Base', '20261214.053108'),
    'official-unified': ('Unified', '20261214.135307'),
}
LOG = 'builddata/buildlogs/standard/armv7l/{}/enlightenment.buildlog.txt'

def snapshot(arm):
    group, stamp = SNAPSHOTS[arm]
    return BASE+f'Tizen-{group}-Toolchain/tizen-{group.lower()}-toolchain_{stamp}/'

def download(item):
    destination, url = item
    if not url.startswith(BASE):
        raise ValueError('URL is outside the approved Tizen host')
    result = subprocess.run(['curl','--silent','--show-error','--max-time','90',
                             '--write-out','%{http_code}','-o',destination,url],
                            capture_output=True,text=True)
    content = destination.read_bytes() if destination.is_file() else b''
    return dict(file=destination.name, url=url, http=result.stdout.strip(),
                sha256=hashlib.sha256(content).hexdigest() if content else '',
                bytes=len(content), curl_exit=result.returncode)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scratch',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    a=p.parse_args()
    requests=[(a.scratch/f'{arm}-log.txt',snapshot(arm)+LOG.format(status))
              for arm,status in (('b-unified','failed'),('official-unified','succeeded'))]
    for arm in SNAPSHOTS:
        requests.append((a.scratch/f'{arm}-build.xml',snapshot(arm)+'build.xml'))
        requests.append((a.scratch/f'{arm}-repomd.xml',snapshot(arm)+'repos/standard/packages/repodata/repomd.xml'))
    requests.append((a.scratch/'b-source-repomd.xml',snapshot('b-unified')+'repos/standard/source/repodata/repomd.xml'))
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(download,requests))
        primary=[]
        for row in rows:
            if not row['file'].endswith('-repomd.xml') or row['http']!='200':
                continue
            record=ET.parse(a.scratch/row['file']).find("{*}data[@type='primary']")
            location=record.find('{*}location').attrib['href']
            primary.append((a.scratch/(row['file'].removesuffix('-repomd.xml')+'-primary.gz'),
                            row['url'].removesuffix('repodata/repomd.xml')+location))
        rows.extend(pool.map(download,primary))
    with a.manifest.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)
    for row in rows:
        print(row['file'],row['http'],row['bytes'])
if __name__=='__main__':
    main()
