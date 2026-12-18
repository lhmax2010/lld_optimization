#!/usr/bin/env python3
"""Screen the saved G-2 inventory, without traversing the root filesystem."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'dynsym_rollout_g2_2026_12_17'))
from census import read_primary
from whitelist_preflight import ABI_PREFIXES, indexed_rootfs, str_delta


EXCLUDED = {'grpc', 'inference-engine-tflite', 'nnfw', 'webapi-plugins'}
SECTIONS = ('.dynsym', '.dynstr', '.gnu.hash')
ARCHES = {'armv7l', 'noarch'}
ROOT_URL = 'https://download.tizen.org/RBS/TIZEN/Tizen/'
SNAPSHOTS = {
    'base': 'Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108',
    'unified': 'Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307',
}
# The top-five bounded source check identified these directory-based loaders.
# A directory/prefix match is a lead rather than proof that a DSO was loaded.
DIRECTORY_LOADERS = {
    '/usr/lib/libnnstreamer-single.so': ('/usr/lib/nnstreamer/filters', 'libnnstreamer_filter_'),
    '/usr/share/united-service/esd/mod/libevent-system-daemon.so': ('/usr/share/esd/mod', 'ESD_GET_MODULE'),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def csv_rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows, fields):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def join(values):
    return ';'.join(sorted(set(values)))


def source_name(filename):
    match = re.fullmatch(r'(.+)-[^-]+-[^-]+\.(?:no)?src\.rpm', filename or '')
    return match[1] if match else ''


def sdk_key(filename):
    name = Path(filename).name
    stem = name.split('.so', 1)[0] if '.so' in name else name.removesuffix('.pc')
    return stem.removeprefix('lib').replace('-', '_')


def repo_metadata(args):
    owners = defaultdict(set)
    sdk = defaultdict(set)
    same_source_sdk = defaultdict(set)
    audit, input_rows = [], []
    for kind, snapshot in SNAPSHOTS.items():
        repomd = args.primary / f'{kind}-repomd.xml'
        prefix = f'{ROOT_URL}{snapshot}/repos/standard/packages/'
        input_rows.append(dict(name=repomd.name, url=prefix+'repodata/repomd.xml', sha256=digest(repomd)))
        xml = ET.parse(repomd).getroot()
        paths = {}
        for item, directory in (('primary', args.primary), ('filelists', args.filelists)):
            record = xml.find(f'{{*}}data[@type="{item}"]')
            checksum = record.find('{*}checksum')
            filename = directory / f'{kind}-{item}.gz'
            expected = checksum.text
            if checksum.attrib['type'] != 'sha256' or digest(filename) != expected:
                raise ValueError(f'{kind} {item} checksum mismatch')
            paths[item] = filename
            input_rows.append(dict(name=filename.name, url=prefix+record.find('{*}location').get('href'),
                                   sha256=expected))
        devel = {}
        for entry in read_primary(paths['primary']):
            if entry['arch'] not in ARCHES:
                continue
            owner = (entry['name']+'.'+entry['arch'], entry['ver']+'-'+entry['rel'])
            if src := source_name(entry['source']):
                owners[owner].add(src)
            if entry['name'].endswith('-devel'):
                devel[entry['checksum']] = (*owner, source_name(entry['source']))

        seen = set()
        paths_idx = Counter()
        with gzip.open(paths['filelists'], 'rb') as stream:
            for _, node in ET.iterparse(stream, events=('end',)):
                if not node.tag.endswith('}package'):
                    continue
                rpm = devel.get(node.get('pkgid'))
                if rpm:
                    if node.get('name')+'.'+node.get('arch') != rpm[0]:
                        raise ValueError(f'{kind}: filelists package identity mismatch')
                    ver = node.find('{*}version')
                    if ver.get('ver')+'-'+ver.get('rel') != rpm[1]:
                        raise ValueError(f'{kind}: filelists package version mismatch')
                    seen.add(node.get('pkgid'))
                    for f in node.findall('{*}file'):
                        name = f.text or ''
                        if f.get('type') == 'dir' or not name.endswith(('.so', '.pc', '.cmake')):
                            continue
                        hit = f'{kind}:{rpm[0]}:{name}'
                        same_source_sdk[rpm[2]].add(hit)
                        if name.endswith('.cmake'):
                            continue
                        paths_idx[Path(name).suffix] += 1
                        sdk[sdk_key(name)].add(hit)
                node.clear()
        if seen != devel.keys():
            raise ValueError(f'{kind}: {len(devel.keys()-seen)} development RPMs missing from filelists')
        audit.append(dict(repository=kind, devel_rpms=len(seen), so_filenames=paths_idx['.so'],
                          pc_filenames=paths_idx['.pc']))
    for path in args.image_primary:
        for entry in read_primary(path):
            if entry['arch'] in ARCHES and (src := source_name(entry['source'])):
                owners[(entry['name']+'.'+entry['arch'], entry['ver']+'-'+entry['rel'])].add(src)
    return owners, sdk, same_source_sdk, audit, input_rows


def aliases(path, row, listed):
    return {Path(name).name for name in [path, row['soname'], *listed] if name}


def image_link_aliases(root, path):
    target = root / path.lstrip('/')
    names = target.name.split('.so.', 1)
    if len(names) == 1:
        return set()
    stem, version = names
    aliases = [f'{stem}.so', f'{stem}.so.{version.split(".", 1)[0]}']
    return {name for name in aliases if (target.parent / name).is_symlink()
            and (target.parent / name).resolve() == target.resolve()}


def directory_evidence(root, elves):
    evidence = defaultdict(set)
    for loader, (directory, entry) in DIRECTORY_LOADERS.items():
        data = indexed_rootfs(root, loader, elves[loader]['sha256'])
        if not all(literal.encode() in data for literal in (directory, entry)):
            raise ValueError(f'{loader}: saved loader strings disagree')
        evidence[directory].add(loader)
    return evidence


def evidence_by_sha(path):
    result = defaultdict(list)
    with path.open(newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            if row['arch'] == 'armv7l' and row['elf_sha256']:
                result[row['elf_sha256']].append(row)
    return result


def linker_gate(elf, direct):
    labels = {row['linker'] for row in elf['linkers']}
    labels.update(row['actual_linker'] for row in direct)
    external = {'GNU_LD_BFD', 'GNU_GOLD', 'OTHER', 'LLD_OTHER'}
    if labels & external or any(r['provenance'] == 'PREBUILT' for r in direct):
        return 'NON_TARGET_LINKER_OR_PREBUILT', join(labels)
    if labels & {'TIZEN_LLD', 'TIZEN_LLD_22.1.8'}:
        return 'TIZEN_LLD_CONFIRMED', join(labels)
    if 'LLD_22.1.8_PROVENANCE_UNVERIFIED' in labels:
        return 'LLD_MARKER_ORIGIN_UNKNOWN', join(labels)
    return 'LINKER_UNKNOWN', join(labels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for param in ('rootfs', 'details', 'index', 'primary', 'filelists', 'linkers', 'output'):
        parser.add_argument('--'+param, type=Path, required=True)
    parser.add_argument('--image-primary', type=Path, nargs=2, required=True)
    args = parser.parse_args()
    g2 = Path(__file__).resolve().parents[1] / 'dynsym_rollout_g2_2026_12_17'
    owners, sdk, same_source_sdk, coverage, inputs = repo_metadata(args)
    linkers = evidence_by_sha(args.linkers)
    with gzip.open(args.index, 'rt') as stream:
        elves = json.load(stream)
    with gzip.open(args.details, 'rt') as stream:
        details = {r['path']: r for r in json.load(stream) if r['image'] == 'rootfs.img'}
    directory_loaders = directory_evidence(args.rootfs, elves)

    proxies = {r['path']: r for r in csv_rows(g2/'elf-proxies.csv')}
    needed = defaultdict(set)
    reverse_needed = defaultdict(set)
    listed_aliases = defaultdict(set)
    literals = defaultdict(list)
    literal_users = defaultdict(set)
    for edge in csv_rows(g2/'needed-consumers.csv'):
        needed[edge['dso']].add(edge['consumer'])
        listed_aliases[edge['dso']].add(edge['needed'])
    for edge in csv_rows(g2/'dynamic-lookup-literals.csv'):
        literals[edge['dso']].append(edge)
        listed_aliases[edge['dso']].add(edge['literal'])
    imported = set()
    image_defs = defaultdict(set)
    sources = {}
    nonfunctions = defaultdict(set)
    for path, elf in elves.items():
        if elf['sha256'] != details[path]['sha256'] or elf['sha256'] != proxies[path]['sha256']:
            raise ValueError(f'{path}: inconsistent saved ELF SHA')
        for name in elf['needed']:
            reverse_needed[name].add(path)
        if 'dlopen' in elf['lookup_apis']:
            for literal in elf['literals']:
                literal_users[literal].add(path)
        imported.update(elf['imports'])
        if elf['scope'] != 'dso':
            continue
        repo_src = elf['source'].split('#', 1)[0].rsplit('/', 1)[-1]
        choices = owners[(elf['package'], elf['version'])]
        if len(choices) == 1:
            sources[path] = (next(iter(choices)), 'RPM_SOURCERPM')
        elif repo_src and repo_src in choices:
            sources[path] = (repo_src, 'RPM_SOURCERPM_AND_VCS_REPO')
        else:
            sources[path] = (repo_src or 'UNKNOWN', 'VCS_ONLY' if not choices else 'RPM_AMBIGUOUS')
        for name, kind, _, _ in elf['exports']:
            image_defs[name].add(path)
            if kind in (0, 1, 5, 6) or name.startswith(ABI_PREFIXES):
                nonfunctions[sources[path][0]].add(name)

    protected_names = {
        source: {name for name in names if len(image_defs[name]) >= 2}
        for source, names in nonfunctions.items()
    }

    ledger, estimates = [], []
    for path, elf in elves.items():
        if elf['scope'] != 'dso':
            continue
        source, ownership = sources[path]
        names = aliases(path, elf, listed_aliases[path]) | image_link_aliases(args.rootfs, path)
        devel_matches = sorted({hit for n in names for hit in sdk.get(sdk_key(n), ())})
        users = needed[path] | set().union(*(reverse_needed[n] for n in names))
        link_status, markers = linker_gate(elf, linkers[elf['sha256']])
        if source in EXCLUDED or elf['source'].split('#', 1)[0].rsplit('/', 1)[-1] in EXCLUDED:
            decision = 'ALREADY_DONE'
        elif users:
            decision = 'HAS_DT_NEEDED'
        elif devel_matches:
            decision = 'SDK_FILENAME_HIT'
        elif ownership in ('VCS_ONLY', 'RPM_AMBIGUOUS'):
            decision = 'SOURCE_RPM_UNKNOWN'
        elif re.match(r'^(chromium|v8)(?:$|[-_])', source, re.I):
            decision = 'BUNDLED_TOOLCHAIN_EXCLUDED'
        else:
            decision = link_status
        alias_literals = {name for name in names if literal_users[name] - {path}}
        candidate_loaders = set().union(*(literal_users[n] for n in alias_literals)) - {path}
        directory = str(Path(path).parent)
        loader_dirs = directory_loaders[directory]
        row = dict(path=path, binary_rpm=elf['package'], source_rpm=source, ownership=ownership,
                   source_vcs=elf['source'], sha256=elf['sha256'], dt_needed_users=len(users),
                   sdk_filename_matches=join(devel_matches), linker=markers, decision=decision,
                   loader_paths=join(candidate_loaders | loader_dirs | {edge['consumer'] for edge in literals[path]}),
                   lookup_literals=join(alias_literals | ({directory} if loader_dirs else set())
                                        | {edge['literal'] for edge in literals[path]}))
        ledger.append(row)
        if decision not in ('TIZEN_LLD_CONFIRMED', 'LLD_MARKER_ORIGIN_UNKNOWN'):
            continue
        # The package-wide rule preserves the same name in every DSO if any
        # occurrence in the package makes it a D-13 non-function name.
        protected = protected_names.get(source, set())
        entries = [x for x in elf['exports'] if x[0] not in imported and x[0] not in protected]
        hidden = {x[0] for x in entries}
        record = details[path]
        data = indexed_rootfs(args.rootfs, path, elf['sha256'])
        sizes = {s['name']: s['size'] for s in record['sections']}
        if hidden:
            str_bytes = str_delta(data, record, hidden)
        else:
            str_bytes = 0
        estimates.append(dict(**row, directory=directory,
                              dynsym=sizes.get(SECTIONS[0], 0), dynstr=sizes.get(SECTIONS[1], 0),
                              gnu_hash=sizes.get(SECTIONS[2], 0), hidden_entries=len(entries),
                              dynsym_proxy=sum(x[2] for x in entries), dynstr_proxy=str_bytes,
                              gnu_hash_proxy=min(4*len(entries), sizes.get(SECTIONS[2], 0))))
        estimates[-1]['total_proxy'] = sum(estimates[-1][k] for k in
                                           ('dynsym_proxy', 'dynstr_proxy', 'gnu_hash_proxy'))

    totals = ('dynsym', 'dynstr', 'gnu_hash', 'hidden_entries', 'dynsym_proxy', 'dynstr_proxy',
              'gnu_hash_proxy', 'total_proxy')
    groups = defaultdict(list)
    for r in estimates:
        groups[r['decision'], r['source_rpm']].append(r)
    packages = []
    for (gate, source), rows in groups.items():
        counts = {k: sum(r[k] for r in rows) for k in totals}
        packages.append(dict(decision=gate, source_rpm=source, dso_count=len(rows),
                             **counts, loader_paths=join(p for r in rows for p in r['loader_paths'].split(';') if p),
                             plugin_directories=join(r['directory'] for r in rows),
                             same_source_sdk_files=join(same_source_sdk[source])))
    packages.sort(key=lambda r: (r['decision'] != 'TIZEN_LLD_CONFIRMED', -r['total_proxy'], r['source_rpm']))
    eligible = [r for r in packages if r['decision'] == 'TIZEN_LLD_CONFIRMED']
    held = [r for r in packages if r['decision'] == 'LLD_MARKER_ORIGIN_UNKNOWN']
    args.output.mkdir(parents=True, exist_ok=True)
    targets = [r for r in packages if r['total_proxy'] >= 50000]
    write_csv(args.output/'candidates.csv', targets, list(packages[0]))
    write_csv(args.output/'elf-screen.csv', ledger, list(ledger[0]))
    write_csv(args.output/'elf-estimates.csv', estimates, list(estimates[0]))
    write_csv(args.output/'metadata-inputs.csv', inputs, ('name', 'url', 'sha256'))
    summary = dict(image_elf=len(elves), image_dso=len(ledger), devel=coverage,
                   decision_counts=dict(Counter(r['decision'] for r in ledger)),
                   eligible=rollup(eligible, totals), held=rollup(held, totals),
                   eligible_above_50000=rollup([r for r in eligible if r['total_proxy'] >= 50000], totals),
                   held_above_50000=rollup([r for r in held if r['total_proxy'] >= 50000], totals))
    (args.output/'screen-summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


def rollup(rows, totals):
    return dict(source_packages=len(rows), **{k: sum(r[k] for r in rows) for k in ('dso_count', *totals)})


if __name__ == '__main__':
    main()
