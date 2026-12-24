#!/usr/bin/env python3
"""Freeze public package metadata and fetch logs only for installed ELF owners."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import runpy
import sys
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'tools/icf_image_check'))
from elf_image import sha256
from repository import Repo, package_nodes

HOST = 'https://download.tizen.org/RBS/TIZEN/Tizen/'
SNAPS = {'unified': HOST + 'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307/',
         'base': HOST + 'Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108/'}
IMAGE_NAME = 'tizen-unified-toolchain_20261214.135307_tizen-headed-armv7l'
IMAGE_SHA = '7fbd235901946633417de0aa4e3f0eca3035a258ce26e61b8b2f331f3dec8382'
IMAGE_DIR = 'images/standard/tizen-headed-armv7l/'
LOG_DIR = 'builddata/buildlogs/standard/armv7l/succeeded/'
ALIASES = {'sppc':'push', 'homescreen-app':'org.tizen.homescreen',
           'stt-engine-default':'org.tizen.stt-engine-default',
           'tts-engine-default':'org.tizen.tts-engine-default',
           'vc-engine-default':'org.tizen.vc-engine-default', 'hand-drawing-engine':'pen-wave'}


def save_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n')


def save_csv(path, rows, fields=None):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fields or list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


class LogIndex(HTMLParser):
    def __init__(self):
        super().__init__()
        self.entries = {}

    def handle_starttag(self, tag, attrs):
        if tag != 'a':
            return
        href = dict(attrs).get('href', '')
        if href.endswith('.buildlog.txt') and '/' not in href:
            self.entries[unquote(href).removesuffix('.buildlog.txt')] = href


def setup(work):
    evidence, indexes, pkgs = {}, {}, {}
    for role, url in SNAPS.items():
        repo = Repo(url + 'repos/standard/packages/', work / 'metadata', evidence)
        primary, filelists = (repo.metadata(kind) for kind in ('primary', 'filelists'))
        log_index = repo.fetch(url + LOG_DIR)
        index = LogIndex()
        index.feed(log_index.read_text(errors='replace'))
        indexes[role] = index.entries
        pkgs[role] = dict(primary=str(primary), filelists=str(filelists))
    save_json(work / 'metadata-local.json', dict(repos=pkgs, log_indexes=indexes))
    save_json(work / 'metadata-sha.json', evidence)
    print('Metadata ready; public log indexes:', {r: len(i) for r, i in indexes.items()}, flush=True)


def ownership(work, owners_to_complete, manifest):
    """Use published primary and filelists, restricted to exact installed RPMs."""
    metadata = json.loads((work / 'metadata-local.json').read_text())
    records, fallback = defaultdict(list), defaultdict(set)
    for role, paths in metadata['repos'].items():
        rpm_by_digest = {}
        for pkg in package_nodes(Path(paths['primary'])):
            name = pkg.findtext('{*}name') + '.' + pkg.findtext('{*}arch')
            version = pkg.find('{*}version')
            evr = version.get('ver') + '-' + version.get('rel')
            if name not in manifest or manifest[name] != (evr, version.get('vcs', '')):
                continue
            digest = pkg.findtext('{*}checksum')
            srpm = pkg.findtext('{*}format/{*}sourcerpm') or ''
            source = srpm.removesuffix('.src.rpm').rsplit('-', 2)[0]
            record = dict(repository=role, rpm=name, version=evr, vcs=version.get('vcs', ''),
                          source_package=source, rpm_sha256=digest,
                          rpm_url=SNAPS[role] + 'repos/standard/packages/' + pkg.find('{*}location').get('href'))
            rpm_by_digest[digest] = name
            records[name].append(record)
        for pkg in package_nodes(Path(paths['filelists'])):
            owner = rpm_by_digest.get(pkg.get('pkgid'))
            if not owner:
                continue
            for item in pkg.findall('{*}file'):
                if item.text in owners_to_complete:
                    fallback[item.text].add(owner)
    return records, fallback


def log_digest(path):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def logs(work, local, image_tools):
    trace = runpy.run_path(str(image_tools / 'scripts/trace-linkers.py'))
    metadata = json.loads((work / 'metadata-local.json').read_text())
    needed = {}
    previous = {}
    manifest_path = local / 'log-inputs.csv'
    if manifest_path.is_file():
        with manifest_path.open(newline='') as stream:
            previous = {row['url']: row for row in csv.DictReader(stream) if row['status'] == 'PASS'}
    with (local / 'elf-index.csv').open(newline='') as stream:
        for row in csv.DictReader(stream):
            role, source = row['repository'], row['source_package']
            if role not in SNAPS or not source:
                continue
            index = metadata['log_indexes'][role]
            vcs_tail = row['vcs'].split('#')[0].rsplit('/', 1)[-1]
            choices = [source, ALIASES.get(vcs_tail, vcs_tail), vcs_tail]
            found = next((name for name in choices if name in index), None)
            url = SNAPS[role] + LOG_DIR + index[found] if found else ''
            needed[role, source] = (found, url)

    def get(item):
        (role, source), (name, url) = item
        row = dict(repository=role, source_package=source, log_name=name or '',
                   url=url, sha256='', status='UNLISTED', error='')
        if not name:
            return row
        path = trace['load_log'](work / 'unused-log-roots', work / 'logs',
                                 (role, 'armv7l', name, url))
        if isinstance(path, str):
            row.update(status='UNAVAILABLE', error=path)
        else:
            prior_digest = previous.get(url, {}).get('sha256')
            row.update(status='PASS', sha256=prior_digest or log_digest(path))
        return row

    with ThreadPoolExecutor(max_workers=12) as pool:
        rows = list(pool.map(get, sorted(needed.items())))
    save_csv(manifest_path, rows)
    print('Package logs:', dict(Counter(row['status'] for row in rows)), flush=True)


def image_receipt(work):
    where = work / 'images'
    paths = ['SHA256SUMS', *(IMAGE_NAME + ext for ext in ('.tar.gz', '.files', '.packages', '.ks'))]
    checksums = {name.lstrip('*'): digest for digest, name in
                 (line.split() for line in (where / 'SHA256SUMS').read_text().splitlines())}
    result = {}
    for name in paths:
        digest = sha256(where / name)
        if (name != 'SHA256SUMS' and checksums[name] != digest
                or name.endswith('.tar.gz') and digest != IMAGE_SHA):
            raise ValueError(f'official SHA-256 mismatch: {name}')
        result[name] = dict(sha256=digest, url=SNAPS['unified'] + IMAGE_DIR + name)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('metadata', 'logs'))
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--local', type=Path, required=True)
    parser.add_argument('--image-tools', type=Path, required=True)
    args = parser.parse_args()
    if args.stage == 'metadata':
        setup(args.work.resolve())
    else:
        logs(args.work.resolve(), args.local.resolve(), args.image_tools.resolve())


if __name__ == '__main__':
    main()
