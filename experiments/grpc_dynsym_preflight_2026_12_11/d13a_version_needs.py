#!/usr/bin/env python3
"""Compare the four D-13a GNU version needs tables by provider and name."""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess


LIBRARIES = (
    'libgpr.so.51.0.0',
    'libgrpc.so.51.0.0',
    'libgrpc_authorization_provider.so.1.76.0',
    'libgrpc_unsecure.so.51.0.0',
)


def needs(path):
    text = subprocess.check_output(['readelf', '-WV', str(path)], text=True)
    recording = False
    provider = None
    entries = set()
    for line in text.splitlines():
        if 'Version needs section' in line:
            recording = "'.gnu.version_r'" in line
        elif re.match(r'^Version (definition|symbols) section', line):
            recording = False
        elif recording:
            file_match = re.search(r'File: (\S+)\s+Cnt:', line)
            version_match = re.search(r'Name: (\S+)\s+Flags:', line)
            if file_match:
                provider = file_match[1]
            if version_match:
                if provider is None:
                    raise ValueError('version requirement has no provider')
                entries.add((provider, version_match[1]))
    return entries


def main():
    p = argparse.ArgumentParser()
    for name in ('baseline', 'candidate', 'output'):
        p.add_argument('--' + name, required=True, type=Path)
    a = p.parse_args()
    rows = []
    for lib in LIBRARIES:
        left, right = [needs(root / 'usr/lib' / lib) for root in (a.baseline, a.candidate)]
        for change, diff in [('added', right - left), ('removed', left - right)]:
            rows.extend((lib, change, provider, version) for provider, version in sorted(diff))
    with a.output.open('w', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(('library', 'change', 'provider', 'version'))
        writer.writerows(rows)
    added = sum(row[1] == 'added' for row in rows)
    print(json.dumps(dict(status='PASS' if added == 0 else 'FAIL',
                          added=added, removed=len(rows)-added, changes=rows)))
    return bool(added)


if __name__ == '__main__':
    raise SystemExit(main())
