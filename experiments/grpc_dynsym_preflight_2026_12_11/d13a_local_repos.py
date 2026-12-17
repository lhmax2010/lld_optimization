#!/usr/bin/env python3
"""Preserve the two packages repositories used by the gRPC Baseline."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

CONFIG_SHA = '4f9f17e1e3aa7d97b4018c7925491502882c3c1b767735e7b8bb3df1b9d4d489'
SOURCES = {
    'Tizen-Base-Toolchain/tizen-base-toolchain_20261208.114415': 'base',
    'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261209.132643': 'unified',
}
FIELDS = ['name', 'epoch', 'version', 'release', 'arch']
RPM_QUERY = '%{NAME}|%{EPOCHNUM}|%{VERSION}|%{RELEASE}|%{ARCH}\n'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(rows, output):
    expected = {row['local_file']: row for row in rows}
    actual = {str(path.relative_to(output)): path for path in output.glob('*/*.rpm')}
    if set(expected) != set(actual) or len(expected) != 159:
        raise ValueError('local RPM inventory mismatch')
    for name, path in actual.items():
        if sha(path) != expected[name]['sha256']:
            raise ValueError('cached RPM hash mismatch: ' + name)
    for name, path in actual.items():
        nevr = subprocess.check_output(['rpm', '-qp', '--qf', RPM_QUERY, str(path)],
                                       text=True).strip().split('|')
        if nevr != [expected[name][key] for key in FIELDS]:
            raise ValueError('cached RPM NEVRA mismatch: ' + name)
    if sha(output / 'frozen_project.conf') != CONFIG_SHA:
        raise ValueError('saved project configuration hash mismatch')


def main():
    p = argparse.ArgumentParser()
    for name in ('manifest', 'cache', 'config', 'output', 'evidence'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    source = list(csv.DictReader(a.manifest.open()))
    if len(source) != 159 or sha(a.config) != CONFIG_SHA:
        raise SystemExit('frozen inputs failed identity check')
    a.output.mkdir(parents=True)
    for name in SOURCES.values():
        (a.output / name).mkdir()
    shutil.copyfile(a.config, a.output / 'frozen_project.conf')
    rows = []
    for row in source:
        url = urlsplit(row['source_url'])
        rel = Path(url.path)
        snapshot = '/'.join(rel.parts[4:6])
        if snapshot not in SOURCES or url.hostname != 'download.tizen.org':
            raise ValueError('unexpected source URL in frozen manifest')
        repo = SOURCES[snapshot]
        matches = [f for f in a.cache.glob('*/' + rel.name) if sha(f) == row['sha256']]
        if len(matches) != 1:
            raise ValueError('no unique cached RPM for ' + rel.name)
        local = Path(repo) / rel.name
        os.link(matches[0], a.output / local)
        rows.append(dict(row, repository=repo, local_file=str(local)))

    for name in SOURCES.values():
        repo = a.output / name
        subprocess.run(['createrepo_c', '--quiet', '--checksum', 'sha256', str(repo)], check=True)
    verify(rows, a.output)
    a.evidence.mkdir(exist_ok=True, parents=True)
    with (a.evidence / 'd13a-local-rpms.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    receipt = dict(rpm_count=len(rows), repositories=list(SOURCES.values()),
                   per_repository={name: sum(row['repository'] == name for row in rows)
                                   for name in SOURCES.values()},
                   project_config_sha256=CONFIG_SHA,
                   metadata_sha256={name: sha(a.output / name / 'repodata/repomd.xml')
                                    for name in SOURCES.values()},
                   rpm_sha_matches=len(rows), rpm_nevra_matches=len(rows), status='PASS')
    (a.evidence / 'd13a-repo-admission.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, sort_keys=True))


if __name__ == '__main__':
    main()
