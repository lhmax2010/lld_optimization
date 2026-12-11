#!/usr/bin/env python3
"""Record installed GBS package identities without publishing a build root.

The caller supplies the isolated build root, its RPM cache, and its raw log.
The output contains only package NEVRA, public download URL, and SHA-256.
"""
import argparse
import csv
import hashlib
from pathlib import Path
import re
import subprocess


FORMAT = '%{NAME}|%{EPOCH}|%{VERSION}|%{RELEASE}|%{ARCH}\n'


def query(*args):
    result = subprocess.run(['rpm', *args, '--qf', FORMAT], text=True,
                            capture_output=True, check=True)
    return [tuple('0' if part == '(none)' else part for part in line.split('|'))
            for line in result.stdout.splitlines()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--build-root', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    installed = set(query('--root', str(args.build_root), '--dbpath', '/var/lib/rpm', '-qa'))
    urls = {}
    pattern = re.compile(r'downloading (https://download\.tizen\.org/\S+?\.rpm)')
    for line in args.log.read_text(errors='replace').splitlines():
        found = pattern.search(line)
        if found:
            url = found.group(1)
            urls.setdefault(url.rsplit('/', 1)[-1], set()).add(url)
    rpms = sorted(args.cache.rglob('*.rpm'))
    identities = query('-qp', *map(str, rpms))
    if len(rpms) != len(identities):
        raise SystemExit('RPM identity count differs from cached RPM count')
    records = []
    for path, identity in zip(rpms, identities):
        if identity not in installed:
            continue
        candidates = sorted(urls.get(path.name, ()))
        records.append(dict(name=identity[0], epoch=identity[1],
                            version=identity[2], release=identity[3],
                            arch=identity[4], source_url=';'.join(candidates),
                            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                            url_status='EXACT_LOG' if len(candidates) == 1 else 'UNKNOWN'))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(sorted(records, key=lambda x: (x['name'], x['arch'])))
    print('installed', len(installed), 'matched_cache', len(records),
          'exact_url', sum(x['url_status'] == 'EXACT_LOG' for x in records))


if __name__ == '__main__':
    main()
