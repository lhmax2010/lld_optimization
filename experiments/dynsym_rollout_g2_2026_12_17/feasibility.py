#!/usr/bin/env python3
"""Compare published RBS RPM metadata to the saved Baseline package identities."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

import rpm

from census import csv_rows, read_primary, write_csv

POLICY = {
    'openusd': ('SDK/plugin closure UNKNOWN', 'CMake', 'Shared-linker flags possible. Audit per-target scripts and SDK/plugin contracts.'),
    'org.tizen.vc-engine-default': ('Private app, external lookup evidence; HIGH', 'CMake', 'Shared-linker flags possible for rebuilt targets. Relink versus staged DSO UNKNOWN.'),
    'nnfw': ('Backend/plugins and SDK consumers; UNKNOWN', 'CMake', 'Shared-linker flags possible. Lock core/backend targets and external framework ABI.'),
    'org.tizen.stt-engine-default': ('Private app, 16 DSOs; runtime/prebuilt boundary UNKNOWN', 'CMake', 'Shared-linker flags possible for rebuilt targets. Relink versus staged DSO UNKNOWN.'),
    'webapi-plugins-profile_common': ('Two external loader candidates; HIGH', 'Ninja; frontend UNKNOWN', 'Inspect generator and target link flags before proposing a spec-only change.'),
    'nntrainer-core': ('Four external direct consumers plus SDK; UNKNOWN', 'Meson', 'Environment LDFLAGS possible at fresh setup. Inspect target link_args and existing scripts.'),
    'inference-engine-tflite': ('Single backend; configured name/entry points evade name census; HIGH', 'CMake', 'Target-scoped shared-linker input plausible. Verify final argv and existing export controls.'),
    'nnstreamer-tensorflow2-lite': ('Registered filter, broader sibling outputs; HIGH', 'Meson', 'Fresh setup reads LDFLAGS. Require filter-only scoping and constructor/registry verification.'),
    'libicu': ('Header-confirmed SDK; 20 external direct consumers; HIGH', 'Autotools-style configure; spec unverified', 'Inspect ICU export/version controls and prevent conflicting script use.'),
    'dali3-ui-foundation': ('Eight external direct consumers, multiple SDK siblings; UNKNOWN', 'CMake', 'Shared-linker flags possible. Limit to intended shared object and verify SDK exports.'),
}

def identity(item):
    return item['ver'], item['rel'], item['vcs']

def rpm_id(item):
    return f"{item['name']}-{item.get('epoch','0')}:{item['ver']}-{item['rel']}.{item['arch']}"

def providers(packages):
    result = defaultdict(list)
    for item in packages:
        result[item['name']].append(dict(ver=item['ver'], rel=item['rel'], epoch=item['epoch']))
        for provide in item['provides']:
            result[provide['name']].append(provide)
    return result

def satisfied(requirement, found):
    if 'flags' not in requirement:
        return bool(found)
    operations = dict(EQ=lambda n:n==0, GE=lambda n:n>=0, GT=lambda n:n>0,
                      LE=lambda n:n<=0, LT=lambda n:n<0)
    flags = requirement['flags']
    if flags not in operations:
        return False
    version = tuple(requirement.get(key, '0' if key=='epoch' else '') for key in ('epoch','ver','rel'))
    for provide in found:
        if 'ver' not in provide or provide.get('flags','EQ') != 'EQ':
            continue
        other = tuple(provide.get(key, '0' if key=='epoch' else '') for key in ('epoch','ver','rel'))
        if not version[2]:
            other = other[:2] + ('',)
        if operations[flags](rpm.labelCompare(other, version)):
            return True
    return False

def main():
    parser = argparse.ArgumentParser()
    for key in ('catalog','index','output'):
        parser.add_argument('--'+key, type=Path, required=True)
    parser.add_argument('--baseline-primary', type=Path, action='append', required=True)
    a = parser.parse_args()
    catalogs = json.load(gzip.open(a.catalog, 'rt'))
    elves = json.load(gzip.open(a.index, 'rt'))
    rollup = csv_rows(a.output / 'packages.csv')
    known = {(r['name'],r['arch'],r['ver']+'-'+r['rel'],r['vcs']):r
             for path in a.baseline_primary for r in read_primary(path)}
    sources = [r for r in catalogs if r['kind']=='source' and r['status']=='PASS']
    binaries = {r['snapshot']:r for r in catalogs if r['kind']=='packages' and r['status']=='PASS'}
    per_repo = {snapshot:providers(r['packages']) for snapshot,r in binaries.items()}
    matches, summary, requirements = [], [], []
    for rank, record in enumerate((r for r in rollup if r['package'].removesuffix('.armv7l') in POLICY),1):
        binary_name, arch = record['package'].rsplit('.',1)
        current = [elf for elf in elves.values() if elf['package']==record['package']]
        versions = {elf['version'] for elf in current}
        if len(versions) != 1:
            raise ValueError(f"mixed installed versions for {record['package']}")
        version = versions.pop()
        image = known[binary_name,arch,version,record['source_revision']]
        tail = f"-{image['ver']}-{image['rel']}.src.rpm"
        if not image['source'].endswith(tail):
            raise ValueError(f"source release differs for {record['package']}")
        source = image['source'].removesuffix(tail)
        count = source_exact = identical_binary = 0
        systems, missing, absent_everywhere = set(), set(), set()
        latest_match, latest_missing = "", []
        tool_records = Counter()
        for elf in current:
            tool_records.update({r['linker'] for r in elf['linkers']} or {'UNKNOWN'})
        for repo in sources:
            snapshot = repo['snapshot']
            hits = [r for r in repo['packages'] if r['name']==source and r['arch'] in ('src','nosrc')]
            counterparts = binaries.get(snapshot, {}).get('packages',[])
            for src in hits:
                count += 1
                same_src = identity(src) == identity(image)
                source_exact += same_src
                binary_hits = [r for r in counterparts if r['name']==binary_name and r['arch']==arch]
                same_rpm = any(r['checksum']==image['checksum'] for r in binary_hits)
                identical_binary += same_rpm
                missing_here = []
                for req in src['requires']:
                    key = req['name']
                    available_here = satisfied(req,per_repo.get(snapshot,{}).get(key, []))
                    elsewhere = [name for name,sets in per_repo.items() if name!=snapshot
                                 and satisfied(req,sets.get(key, []))]
                    if not available_here:
                        missing_here.append(key)
                        if same_src and not elsewhere:
                            absent_everywhere.add(key)
                    requirements.append(dict(package=record['package'],snapshot=snapshot,
                                             name=key,condition=json.dumps(req,sort_keys=True),
                                             found_same_snapshot=available_here,
                                             found_other_snapshots=';'.join(sorted(elsewhere))))
                if same_src:
                    missing.update(missing_here)
                    if snapshot > latest_match:
                        latest_match, latest_missing = snapshot, missing_here
                    systems.update(req['name'] for req in src['requires']
                                   if req['name'] in {'cmake','meson','ninja','autoconf','automake','libtool'})
                matches.append(dict(package=record['package'],snapshot=snapshot,source=rpm_id(src),
                                    vcs=src['vcs'],same_source_nevr_vcs=same_src,source_sha256=src['checksum'],
                                    baseline_binary_sha256=image['checksum'],
                                    snapshot_binary_nevra=';'.join(rpm_id(r) for r in binary_hits),
                                    snapshot_binary_sha256=';'.join(r['checksum'] for r in binary_hits),
                                    same_published_binary_rpm_sha=same_rpm,
                                    direct_require_count=len(src['requires']),
                                    missing_same_snapshot=';'.join(sorted(missing_here))))
        closure, build_system, proposal = POLICY[binary_name]
        summary.append(dict(rank=rank,package=record['package'],bytes=record['total_proxy'],
                            linker_gate='UNKNOWN',linker_evidence=json.dumps(tool_records,sort_keys=True),
                            source_package=source,source_snapshot_count=count,
                            nevr_vcs_matches=source_exact,published_binary_rpm_sha_matches=identical_binary,
                            rebuilt_elf_sha='UNKNOWN',latest_matching_snapshot=latest_match,
                            latest_matching_repo_gaps=';'.join(sorted(latest_missing)),
                            any_matching_repo_gaps=';'.join(sorted(missing)),
                            absent_in_all_examined_repos=';'.join(sorted(absent_everywhere)),
                            # Package metadata is not a build spec or a complete project solver.
                            build_system=build_system,build_tools_in_matching_srpm=';'.join(sorted(systems)),
                            spec_only='UNKNOWN',spec_scope_check=proposal,
                            direct_importers=record['direct_import_elf'],
                            external_direct_importers=record['external_direct_import_elf'],
                            lookup_literal_elf=record['dlopen_dlsym_literal_elf'],closure=closure,
                            build_admission='BLOCKED'))
    write_csv(a.output / 'feasibility.csv',summary)
    write_csv(a.output / 'snapshot-matches.csv',matches)
    write_csv(a.output / 'direct-build-requires.csv',requirements)

if __name__ == '__main__':
    main()
