#!/usr/bin/env python3
"""Plan or fetch exact debuginfo RPMs for changed ELF pairs from one Tizen snapshot."""

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path, PurePosixPath

from elf_image import sha256
from repository import Repo, package_nodes

ARCH = {3: 'i686', 40: 'armv7l', 62: 'x86_64', 183: 'aarch64', 243: 'riscv64'}


def debug_paths(row, arm):
    guest = PurePosixPath(row['path'])
    yield '/usr/lib/debug' + str(guest) + '.debug'
    name = row[f'{arm}_debug_name']
    if name and Path(name).name == name:
        yield '/usr/lib/debug' + str(guest.with_name(name))
    ident = row[f'{arm}_build_id']
    if len(ident) > 2:
        yield f'/usr/lib/debug/.build-id/{ident[:2]}/{ident[2:]}.debug'


def plan(rows, arm, repo):
    paths = defaultdict(set)
    for index, row in enumerate(rows):
        for path in set(debug_paths(row, arm)):
            paths[path].add(index)
    candidates = defaultdict(set)
    packages = {pkg['sha256']: pkg for pkg in repo.packages()
                if pkg['name'].endswith('-debuginfo')}
    for node in package_nodes(repo.metadata('filelists')):
        package = packages.get(node.get('pkgid'))
        if not package:
            continue
        for item in node.findall('{*}file'):
            for index in paths.get(item.text, ()):
                row = rows[index]
                owner = row[f'{arm}_package']
                arch = owner.rpartition('.')[2] if '.' in owner else ''
                arch = arch if arch and arch != 'noarch' else ARCH.get(int(row[f'{arm}_machine']))
                if package['arch'] != arch:
                    continue
                if row[f'{arm}_version'] and package['version'] != row[f'{arm}_version']:
                    continue
                if row[f'{arm}_source'] and package['vcs'] != row[f'{arm}_source']:
                    continue
                candidates[index].add(package['sha256'])
    selected, results = {}, []
    for index, row in enumerate(rows):
        hits = sorted(candidates[index])
        result = dict(path=row['path'], package=row[f'{arm}_package'],
                      status='SELECTED' if len(hits) == 1 else 'AMBIGUOUS' if hits else 'NOT_FOUND',
                      matches=[packages[digest]['url'] for digest in hits])
        results.append(result)
        if len(hits) == 1:
            selected[hits[0]] = packages[hits[0]]
    return results, sorted(selected.values(), key=lambda row: row['url'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pairs', type=Path, required=True)
    parser.add_argument('--arm', choices=('a', 'b'), required=True)
    parser.add_argument('--snapshot', required=True, help='debug repository URL ending in /debug/')
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--path', action='append', help='restrict to an exact guest ELF path, repeatable')
    args = parser.parse_args()
    with args.pairs.open(newline='') as stream:
        rows = [row for row in csv.DictReader(stream) if row['pair'] == 'PAIRED'
                and row['same_sha256'] == 'False'
                and (not args.path or row['path'] in args.path)]
    if args.path and {row['path'] for row in rows} != set(args.path):
        parser.error('some requested paths are not changed pairs')
    evidence = {}
    repo = Repo(args.snapshot, args.scratch / 'cache', evidence)
    results, packages = plan(rows, args.arm, repo)
    if not args.dry_run:
        repo_output = args.scratch / 'rpms'
        repo_output.mkdir(parents=True, exist_ok=True)
        for package in packages:
            # Reuse the repo object and its verified metadata already loaded for planning.
            local = repo.fetch(package['href'], package['sha256'])
            dest = repo_output / (package['sha256'][:16] + '-' + local.name)
            if not dest.exists():
                dest.hardlink_to(local)
            if sha256(dest) != package['sha256']:
                raise ValueError(f'output RPM checksum mismatch: {dest.name}')
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    summary = dict(arm=args.arm, dry_run=args.dry_run, snapshot=args.snapshot,
                   inputs=dict(pairs_sha256=sha256(args.pairs)), changed_elfs=len(rows),
                   selected_rpms=len(packages),
                   downloaded_rpms=sum(package['url'] in repo.downloaded for package in packages),
                   metadata_and_downloads=evidence, selected=packages, results=results)
    args.manifest.write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(f'{len(rows)} changed ELF, {len(packages)} RPM selected, '
          f'{sum(item["status"] != "SELECTED" for item in results)} unresolved')


if __name__ == '__main__':
    main()
