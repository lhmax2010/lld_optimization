#!/usr/bin/env python3
"""Replay E-1b dependency expansion with SHA-verified public repository metadata."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
FETCH = runpy.run_path(str(HERE / 'e1-fetch.py'))
FROZEN = runpy.run_path(str(HERE / 'e1-freeze.py'))
SNAPSHOT, DOWNLOAD = FETCH['snapshot'], FETCH['download']
SHA, FETCH_RPM, SOURCE = FROZEN['sha'], FROZEN['fetch'], FROZEN['SRC']
BUILD = Path('/usr/lib/build')
STANDARD = 'repos/standard/packages/'
SNAPS = ('b-base', 'official-base', 'official-unified', 'b-unified')
MIXED = ('b-base', 'official-unified')
ARCHES = ('armv7l', 'aarch64', 'x86_64')
PARTIAL = (FETCH['BASE'] + 'Tizen-Unified-Toolchain/'
           'tizen-unified-toolchain_20261223.120505/')


def json_out(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def checked_download(destination, url, checksum=None):
    if checksum:
        FETCH_RPM(url, checksum, destination)
        return dict(url=url, sha256=checksum, http='200')
    receipt = DOWNLOAD((destination, url))
    if receipt['curl_exit'] or receipt['http'] != '200':
        raise ValueError(f"{url}: HTTP {receipt['http']} curl {receipt['curl_exit']}")
    return {key: receipt[key] for key in ('url', 'sha256', 'http')}


def md_item(meta, kind):
    return meta.find(f"{{*}}data[@type='{kind}']")


def md_config(meta):
    return next(item for item in meta.findall('{*}data')
                if item.find('{*}location').get('href').endswith('-build.conf.gz'))


def item_source(item):
    checksum = item.find('{*}checksum')
    if checksum.get('type') != 'sha256':
        raise ValueError('repodata did not publish SHA-256')
    return item.find('{*}location').get('href'), checksum.text


def configure(work, e1):
    evidence = {}
    prior = {}
    with (HERE / 'e1-public-inputs.csv').open(newline='') as stream:
        prior.update({row['file']: row for row in csv.DictReader(stream)})
    for label in SNAPS:
        dest = work / 'metadata' / label / 'repodata'
        dest.mkdir(parents=True, exist_ok=True)
        for suffix in ('repomd.xml', 'primary.gz', 'build.xml'):
            name = f'{label}-{suffix}'
            source = e1 / 'public' / name
            if SHA(source) != prior[name]['sha256']:
                raise ValueError(f'frozen E-1 SHA differs: {name}')
            evidence[name] = {key: prior[name][key] for key in ('url', 'sha256')}
        index = e1 / 'public' / f'{label}-repomd.xml'
        shutil.copyfile(index, dest / 'repomd.xml')
        meta = ET.parse(index).getroot()
        href, checksum = item_source(md_item(meta, 'primary'))
        primary = e1 / 'public' / f'{label}-primary.gz'
        if SHA(primary) != checksum:
            raise ValueError(f'repomd primary SHA differs: {label}')
        shutil.copyfile(primary, dest.parent / href)
    label = 'official-unified'
    meta = ET.parse(work / 'metadata' / label / 'repodata/repomd.xml').getroot()
    href, digest = item_source(md_config(meta))
    local = work / 'official-build.conf.gz'
    receipt = checked_download(local, SNAPSHOT(label) + STANDARD + href, digest)
    config = work / 'project.conf'
    config.write_bytes(gzip.decompress(local.read_bytes()))
    evidence['selected_build_config'] = dict(receipt, uncompressed_sha256=SHA(config))
    source = e1 / SOURCE
    expected = json.loads((HERE / 'e1-freeze-summary.json').read_text())['source']
    if SHA(source) != expected['sha256']:
        raise ValueError('E-1 source RPM differs from the frozen SHA')
    evidence['source'] = expected
    stage = work / 'source'
    stage.mkdir(exist_ok=True)
    if not (stage / 'enlightenment.spec').is_file():
        with subprocess.Popen(['rpm2cpio', source], stdout=subprocess.PIPE) as rpm:
            subprocess.run(['cpio', '-idm', '--quiet', '--no-absolute-filenames'],
                           cwd=stage, stdin=rpm.stdout, check=True)
            if rpm.wait():
                raise RuntimeError('cannot unpack exact source RPM')
    return evidence


def solve(work, label, arch, repos, conf=None):
    depfile = work / f'{label}.deps'
    result = subprocess.run([BUILD / 'createrepomddeps',
                             *(str(work / 'metadata' / name) + '/' for name in repos)],
                            capture_output=True, check=True)
    depfile.write_bytes(result.stdout)
    result = subprocess.run([BUILD / 'expanddeps', '--dist', conf or work / 'project.conf',
                             '--archpath', arch, '--depfile', depfile,
                             work / 'source/enlightenment.spec'], capture_output=True, text=True)
    (work / f'{label}.stdout').write_text(result.stdout)
    (work / f'{label}.stderr').write_text(result.stderr)
    rpms = [line.split(' ', 1)[1] for line in result.stdout.splitlines() if line.endswith('.rpm')]
    if not result.returncode and not rpms:
        raise ValueError(f'solver returned no RPMs: {label}')
    errors = result.stderr.splitlines() if result.returncode else []
    if result.returncode:
        # Some versions report unresolvable dependencies in the rpmlist stream.
        errors.extend(line for line in result.stdout.splitlines() if not line.endswith('.rpm'))
    return dict(arch=arch, exit=result.returncode, dependencies=len(rpms),
                errors=errors,
                notices=result.stderr.splitlines() if not result.returncode else [],
                repositories=repos)


def packages(work, label):
    directory = work / 'metadata' / label
    rel, _ = item_source(md_item(ET.parse(directory / 'repodata/repomd.xml').getroot(), 'primary'))
    with gzip.open(directory / rel) as stream:
        return ET.parse(stream).getroot()


def package_identity(pkg):
    version = pkg.find('{*}version')
    return f"{pkg.findtext('{*}name')}-{version.get('ver')}-{version.get('rel')}.{pkg.findtext('{*}arch')}"


def providers(work, capabilities, arch):
    output = {cap: {label: [] for label in SNAPS} for cap in capabilities}
    for label in SNAPS:
        for pkg in packages(work, label):
            if pkg.findtext('{*}arch') not in {arch, 'noarch'}:
                continue
            provides = {node.get('name'): node.attrib for node in
                        pkg.findall('{*}format/{*}provides/{*}entry')}
            name = pkg.findtext('{*}name')
            for cap in capabilities:
                if cap in provides or cap == name:
                    output[cap][label].append(dict(nvra=package_identity(pkg),
                                                   provide=provides.get(cap)))
    return output


def with_providers(work, result):
    if not result['exit']:
        return result
    caps = set()
    for line in result['errors']:
        for pattern in (r'nothing provides (.+?)(?: needed by .+)?$',
                        r'have choice for (.+?)(?: needed by .+)?: ',
                        r'package (.+) not found$'):
            match = re.search(pattern, line)
            if match:
                caps.add(re.split(r'\s*(?:[<>=]+)\s*', match[1], maxsplit=1)[0])
    return dict(result, providers=providers(work, sorted(caps), result['arch']))


def archive_closure(work, e1, output):
    requested = set(Path(line.split(' ', 1)[1]) for line in
                    (work / 'mixed-armv7l.stdout').read_text().splitlines() if line.endswith('.rpm'))
    picked = []
    for label in MIXED:
        for pkg in packages(work, label):
            href = pkg.find('{*}location').get('href')
            if work / 'metadata' / label / href not in requested:
                continue
            checksum = pkg.find('{*}checksum')
            if checksum.get('type') != 'sha256':
                raise ValueError(f'RPM lacks SHA-256: {href}')
            picked.append(dict(snapshot=label, nvra=package_identity(pkg), rpm=Path(href).name,
                               url=SNAPSHOT(label) + STANDARD + href, sha256=checksum.text))
    if len(picked) != len(requested):
        raise ValueError('not all solver paths matched RPM metadata')
    default_cache = e1 / 'repositories'
    caches = [directory for directory in (default_cache/'base', default_cache/'unified')
              if directory.is_dir()]
    cache_extra = work / 'cache-directories.txt'
    if cache_extra.is_file():
        caches.extend(Path(line) for line in cache_extra.read_text().splitlines() if line.strip())
    repos = work / 'repositories'
    for role in ('base', 'unified'):
        (repos / role).mkdir(parents=True, exist_ok=True)
    def acquire(row):
        role = 'base' if row['snapshot'] == 'b-base' else 'unified'
        dest = repos / role / row['rpm']
        for cache in caches:
            candidate = cache / row['rpm']
            if candidate.is_file() and SHA(candidate) == row['sha256']:
                if not dest.exists():
                    os.link(candidate, dest)
                if SHA(dest) != row['sha256']:
                    raise ValueError('frozen RPM in scratch has a different SHA')
                return dict(row, acquisition='SHA_REUSE')
        try:
            FETCH_RPM(row['url'], row['sha256'], dest)
        except (OSError, ValueError, subprocess.SubprocessError):
            return dict(row, acquisition='FAILED')
        return dict(row, acquisition='PUBLIC')
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(acquire, picked))
    with (output / 'e1b-armv7l-inputs.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    counts = Counter(row['acquisition'] for row in rows)
    print(dict(counts), flush=True)
    if counts['FAILED']:
        raise ValueError('some RPMs could not be frozen, see input CSV')
    for role in ('base', 'unified'):
        subprocess.run(['createrepo_c', '--quiet', repos / role], check=True)


def public_compare(work, e1):
    evidence = {}
    results = {}
    for label, url in [('partial-120505', PARTIAL),
                       ('official-unified', SNAPSHOT('official-unified')),
                       ('b-unified', SNAPSHOT('b-unified'))]:
        if label == 'partial-120505':
            xml = work / f'{label}-build.xml'
            index = work / f'{label}-repomd.xml'
            evidence[label] = [
                checked_download(xml, url + 'build.xml'),
                checked_download(index, url + STANDARD + 'repodata/repomd.xml'),
            ]
        else:
            xml = e1 / 'public' / f'{label}-build.xml'
            index = e1 / 'public' / f'{label}-repomd.xml'
        build = ET.parse(xml).getroot()
        meta = ET.parse(index).getroot()
        href, digest = item_source(md_config(meta))
        config = work / f'{label}-build.conf.gz'
        evidence.setdefault(label, []).append(checked_download(config, url + STANDARD + href, digest))
        target = build.find("buildtargets/buildtarget[@name='standard']")
        results[label] = dict(unified=build.findtext('id'), base=build.findtext('base_id'),
                              build_xml_sha256=SHA(xml),
                              repos={repo.get('type'): repo.text for repo in target.findall('repo')},
                              config_sha256=hashlib.sha256(gzip.decompress(config.read_bytes())).hexdigest(),
                              config_url=url + STANDARD + href)
    return dict(snapshots=results, downloads=evidence)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage', choices=('preflight', 'freeze', 'other-arches', 'public-compare'))
    for name in ('work', 'e1', 'output'):
        cli.add_argument(f'--{name}', type=Path, required=True)
    args = cli.parse_args()
    work, e1, output = (getattr(args, name).resolve() for name in ('work', 'e1', 'output'))
    if args.stage == 'preflight':
        inputs = configure(work, e1)
        result = with_providers(work, solve(work, 'mixed-armv7l', 'armv7l', MIXED))
        data = dict(inputs=inputs, result=result)
        json_out(output / 'e1b-preflight.json', data)
        print(json.dumps(result, ensure_ascii=False))
    elif args.stage == 'freeze':
        archive_closure(work, e1, output)
    elif args.stage == 'other-arches':
        data = [with_providers(work, solve(work, f'mixed-{arch}', arch, MIXED))
                for arch in ARCHES[1:]]
        for result in data:
            print(json.dumps(result, ensure_ascii=False))
        json_out(output / 'e1b-other-arches.json', data)
    else:
        json_out(output / 'e1b-partial-public.json', public_compare(work, e1))


if __name__ == '__main__':
    main()
