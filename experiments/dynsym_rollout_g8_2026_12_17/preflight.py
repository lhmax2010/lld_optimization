#!/usr/bin/env python3
"""Derive the G-8 graph, snapshot matches and metadata estimates from saved inputs."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'dynsym_rollout_g2_2026_12_17'))
from whitelist_preflight import ABI_PREFIXES, indexed_rootfs, str_delta

PACKAGES = ('nnstreamer', 'eventsystem', 'dali3-extension')
SPECS = {'nnstreamer': 'nnstreamer', 'eventsystem': 'eventsystem',
         'dali3-extension': 'dali-extension'}
GST = {'libgstdatarepo.so': 'gst_plugin_datarepo_get_desc',
       'libgstedge.so': 'gst_plugin_edge_get_desc'}
GMODULE_OPTIONAL = {'g_module_check_init','g_module_unload'}
METADATA_PREFIX = 'PKGMGR_MDPARSER_PLUGIN_'
METADATA_LOOKUPS = {METADATA_PREFIX + s for s in (
    'INSTALL', 'UPGRADE', 'UNINSTALL', 'RECOVERINSTALL', 'RECOVERUPGRADE',
    'RECOVERUNINSTALL', 'CLEAN', 'UNDO', 'REMOVED',
)}
DALI = {
    'camera-player': {'CreateCameraPlayerPlugin', 'DestroyCameraPlayerPlugin'},
    'key-extension': {'CreateKeyExtensionPlugin', 'DestroyKeyExtensionPlugin'},
    'vector-animation-renderer': {'CreateVectorAnimationRendererPlugin'},
    'video-player': {'CreateVideoPlayerPlugin', 'CreateVideoPlayerPluginBySource',
                     'DestroyVideoPlayerPlugin'},
    'web-engine-chromium': {'CreateWebEnginePlugin', 'DestroyWebEnginePlugin',
                           'GetWebEngineContext', 'GetWebEngineCookieManager'},
}
LOOKUP_SOURCES = {
    'nnstreamer': ('nnstreamer-', 'gstreamer-'),
    'eventsystem': ('esd-', 'eventsystem-', 'pkgmgr-info-', 'pkgmgr-', 'pkgmgr-server-',
                    'app-installers-'),
    'dali3-extension': ('dali3-adaptor-', 'dali3-extension-'),
}
SUFFIXES = {'.c', '.cc', '.cpp', '.cxx', '.h', '.hh', '.hpp', '.hxx'}
CALL = re.compile(r'\b(dlsym|g_module_symbol)\s*\(')


def rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def write(path, records, fields=None):
    if fields is None:
        fields = list(records[0])
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def join(values):
    return ';'.join(sorted(set(values)))


def classify(package, path):
    name = Path(path).name
    if package == 'nnstreamer':
        if name in GST:
            return 'GSTREAMER_PLUGIN', {GST[name]}, 'PASS'
        if Path(path).parent.name in {'filters', 'decoders', 'converters'}:
            return 'CONSTRUCTOR_SUBPLUGIN', set(), 'PASS'
        return 'OTHER_SHARED_HELPER', set(), 'NOT_APPLICABLE'
    if package == 'eventsystem':
        if name == 'libesd-mod-group.so':
            return 'ESD_GROUP', {'ESD_GET_MODULE'}, 'PASS'
        return 'METADATA_PLUGIN', METADATA_LOOKUPS, 'PASS_WITH_OPTIONAL_ABSENCE'
    for key, names in DALI.items():
        if re.fullmatch(fr'libdali3-{key}(?:-plugin)?\.so(?:\.[\d.]+)?', name):
            return 'DALI_PLUGIN', names, 'PASS'
    raise ValueError(path)


def published_elfs(directory):
    for path in sorted(directory.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open('rb') as stream:
            if stream.read(4) != b'\x7fELF':
                continue
        dump = subprocess.check_output(['readelf', '-dW', '--dyn-syms', '-W', path], text=True)
        needed = set(re.findall(r'\(NEEDED\).*\[(.*?)\]', dump))
        imports = {m.split('@', 1)[0] for m in re.findall(r'\bUND\s+(\S+)', dump)}
        yield str(path.relative_to(directory)), needed, imports, sha(path)


def source_sites(scratch, package, output):
    calls = []
    for prefix in LOOKUP_SOURCES[package]:
        for source in sorted((scratch/'source').glob(prefix+'[0-9]*')):
            archive_root, = (source/'tree').iterdir()
            target_root = archive_root
            if prefix == 'gstreamer-':
                target_root /= 'subprojects/gstreamer/gst'
            for path in sorted(target_root.rglob('*')):
                if path.suffix not in SUFFIXES or not path.is_file() or path.is_symlink():
                    continue
                for number, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
                    if re.match(r'^\s*(?://|/\*|\*)', line):
                        continue
                    for match in CALL.finditer(line):
                        names = re.findall(r'"([^"]+)"', line[match.end():].split(';', 1)[0])
                        calls.append(dict(source=source.name,file=str(path.relative_to(archive_root)),
                                          line=number,api=match[1],literal=join(names)))
    write(output/'lookup-sites.csv', calls)


def snapshot_inputs(meta, scratch, package, scope, elves, output):
    package_index, provider_arch = defaultdict(list), set()
    for role in ('base', 'unified'):
        with gzip.open(meta/f'{role}-primary.gz', 'rb') as stream:
            for record in ET.parse(stream).getroot():
                name, arch = record.findtext('{*}name'),record.findtext('{*}arch')
                version = record.find('{*}version')
                package_index[name, arch].append((role, record, version))
                for entry in record.findall('{*}format/{*}provides/{*}entry'):
                    if entry.get('name') == 'pkgconfig(edgetpu)':
                        provider_arch.add(arch)
    published = []
    for path, row in scope.items():
        name, arch = row['binary_rpm'].rsplit('.', 1)
        matching = [(role, record, version) for role, record, version in package_index[name, arch]
                    if version.get('ver')+'-'+version.get('rel') == elves[path]['version']
                    and version.get('vcs') == row['source_vcs']]
        for role, record, version in matching:
            published.append(dict(path=path, rpm=row['binary_rpm'], repo=role,
                                  version=elves[path]['version'], vcs=row['source_vcs'],
                                  rpm_sha256=record.findtext('{*}checksum'),
                                  rpm_href=record.find('{*}location').get('href')))
        if not matching:
            published.append(dict(path=path, rpm=row['binary_rpm'], repo='UNKNOWN',
                                  version=elves[path]['version'], vcs=row['source_vcs'],
                                  rpm_sha256='', rpm_href=''))
    write(output/'snapshot-matches.csv',published)
    spec = SPECS[package]+'.spec'
    expanded = (scratch/'solve'/f'{spec}.txt').read_text().splitlines()
    problems = [line for line in expanded if re.search(r'nothing provides|unresolvable',line,re.I)]
    selected = [line.split(' ',1)[1] for line in expanded if line.endswith('.rpm')]
    return dict(nevr_vcs_dso_matches=len({r['path'] for r in published if r['repo']!='UNKNOWN'}),
                solver_selected=len(selected), missing=problems,
                edgetpu_provider_arches=sorted(provider_arch) if package=='nnstreamer' else [],
                spec_warnings=(scratch/'solve'/f'{spec}.err').read_text().splitlines())


def preflight(args):
    package = args.package
    output = HERE / package
    g7 = HERE.parent / 'dynsym_rollout_g7_2026_12_17'
    with gzip.open(args.index, 'rt') as stream:
        elves = json.load(stream)
    with gzip.open(args.details, 'rt') as stream:
        sections = {r['path']:r for r in json.load(stream) if r['image']=='rootfs.img'}
    scope = {r['path']:r for r in rows(g7/'elf-estimates.csv') if r['source_rpm']==package}
    context = {r['path']:r for r in rows(g7/'elf-screen.csv') if r['source_rpm']==package}
    assert len(scope) == {'nnstreamer':19,'eventsystem':2,'dali3-extension':5}[package]

    definitions = defaultdict(set)
    imports = set()
    for path,row in elves.items():
        imports.update(row['imports'])
        if row['scope']=='dso':
            for name,_,_,_ in row['exports']:
                definitions[name].add(path)
    package_nonfunctions = {
        n for path in context for n,k,_,_ in elves[path]['exports']
        if k in {0,1,5,6} or n.startswith(ABI_PREFIXES)
    }
    tests = []
    if package in ('nnstreamer','eventsystem'):
        tests_dir, = (args.scratch/'runtime').glob(f'{package}-unittests-*')
        tests = list(published_elfs(tests_dir))
        for _,_,needed_names,_ in tests:
            imports.update(needed_names)

    names_by_path = {}
    for path,row in context.items():
        names_by_path[path] = {n for n in (Path(path).name,elves[path]['soname']) if n}
    graph, estimate, edges = [], [], []
    for path,row in sorted(scope.items()):
        elf = elves[path]
        assert row['sha256'] == elf['sha256']
        data = indexed_rootfs(args.rootfs,path,elf['sha256'])
        kind, lookup, closure = classify(package,path)
        owned = {x[0] for x in elf['exports']}
        optional = set(GMODULE_OPTIONAL) if kind in {'GSTREAMER_PLUGIN','CONSTRUCTOR_SUBPLUGIN'} else set()
        if kind=='GSTREAMER_PLUGIN':
            optional |= {'gst_plugin_desc'}
        if kind=='METADATA_PLUGIN':
            optional.add(METADATA_PREFIX+'CLEANUP')
        if not lookup <= owned:
            raise ValueError(f'unresolved expected lookup in {path}: {lookup-owned}')
        rpm_users = [('/'+p,n & owned,h) for p,needed,n,h in tests if needed & names_by_path[path]]
        for target, imported, digest in rpm_users:
            edges.append(dict(dso=path,consumer=target,elf_sha256=digest,
                              import_name_matches=len(imported),names=join(imported)))
        globally_loaded = kind=='ESD_GROUP'
        control = kind=='OTHER_SHARED_HELPER' or (
            package=='dali3-extension' and 'web-engine-chromium' not in path)
        if globally_loaded:
            role = 'GLOBAL_AND_DT_NEEDED_PROVIDER' if rpm_users else 'GLOBAL_LOAD_PROTECTED'
        elif rpm_users:
            role = 'DT_NEEDED_PROVIDER'
        elif control:
            role = 'OUT_OF_SCOPE' if package=='dali3-extension' else 'HELPER_PROTECTED'
        else:
            role = 'LEAF'
        provider_deps = [p for p,names in names_by_path.items() if names & set(elf['needed'])]
        graph.append(dict(path=path,classification=kind,role=role,lookup_closure=closure,
                          lookup_names=join(lookup),optional_lookup_names=join(optional),
                          optional_names_exported=join(owned & optional),
                          needed_users_in_image=row['dt_needed_users'],
                          published_test_users=join(p for p,_,_ in rpm_users),
                          explicit_global_load=globally_loaded,protected_dependencies=join(provider_deps),
                          needed=join(elf['needed'])))
        # As in G-5, retain every exported C-linkage name in addition to the
        # user set. This protects untracked C hooks and avoids guessing SDK ABI.
        retained_c = {n for n in owned if not n.startswith('_Z')}
        d13 = {n for n in owned & package_nonfunctions if len(definitions[n]) > 1}
        whitelist = lookup | (owned & optional) | (owned & imports) | retained_c | d13
        hidden = owned - whitelist
        entries = [x for x in elf['exports'] if x[0] in hidden]
        sym = sum(e[2] for e in entries)
        strings = str_delta(data,sections[path],hidden) if hidden else 0
        ghash = min(4*len(entries),elf['gnu_hash'])
        estimate.append(dict(path=path,role=role,lookup_names=join(lookup),retained_names=len(whitelist),
                             c_names=len(retained_c),d13_names=len(d13),hidden_entries=len(entries),
                             dynsym_proxy=sym,dynstr_proxy=strings,gnu_hash_proxy=ghash,
                             hypothetical_proxy=sym+strings+ghash,
                             leaf_proxy=sym+strings+ghash if role=='LEAF' else 0))
    write(output/'graph.csv',graph)
    write(output/'estimate.csv',estimate)
    write(output/'package-test-edges.csv',edges,('dso','consumer','elf_sha256','import_name_matches','names'))
    protected = [dict(path=p, decision=r['decision'], image_dt_needed_users=r['dt_needed_users'])
                 for p,r in sorted(context.items()) if p not in scope]
    write(output/'extra-package-controls.csv',protected)
    source_sites(args.scratch,package,output)
    admission = snapshot_inputs(args.metadata,args.scratch,package,scope,elves,output)
    summary = dict(admission, graph=dict(Counter(r['role'] for r in graph)),
                   classification=dict(Counter(r['classification'] for r in graph)),
                   leaf_proxy_bytes=sum(r['leaf_proxy'] for r in estimate))
    (output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(package, json.dumps(summary,sort_keys=True))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', choices=PACKAGES)
    for name in ('index','details','scratch','rootfs','metadata'):
        parser.add_argument('--'+name,type=Path,required=True)
    preflight(parser.parse_args())
