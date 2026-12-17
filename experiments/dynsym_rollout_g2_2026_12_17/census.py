#!/usr/bin/env python3
"""SHA-check D7 ELF and summarize export, consumer, and package contracts."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import xml.etree.ElementTree as ET


SO = re.compile(rb'(?<![A-Za-z0-9_.+-])[A-Za-z0-9_+.-]+\.so(?:\.[A-Za-z0-9_-]+)*')
PLUGIN = re.compile(r'/(gstreamer-1\.0|nnstreamer|plugins?|backendlib|backend|modules(?:-Q\d+)?|'
                    r'pkgmgr-parser|tizen-extensions-crosswalk|engine|engines)(?:/|$)')
LOOKUP = {'dlopen', 'dlmopen', 'dlsym', 'dlvsym'}
HEADERS = re.compile(r'^/usr/include/.+\.(?:h|hh|hpp|hxx|inc)$')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def csv_rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows, fields=None):
    fields = fields or list(rows[0])
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def load_symbols(data, rec):
    sections = rec['sections']
    table = next((item for item in sections if item['type'] == 11 and item['entsize']), None)
    if table is None:
        return [], set()
    pool = sections[table['link']]
    names = data[pool['offset']:pool['offset']+pool['size']]
    fmt = ('<' if rec['endian'] == 'little' else '>') + ('IIIBBH' if rec['elf_class'] == 32 else 'IBBHQQ')
    if struct.calcsize(fmt) > table['entsize']:
        raise ValueError('invalid .dynsym entry size')
    exports, imports = [], set()
    for offset in range(table['offset'], table['offset'] + table['size'], table['entsize']):
        entry = struct.unpack_from(fmt, data, offset)
        if rec['elf_class'] == 32:
            loc, _, _, info, visibility, index = entry
        else:
            loc, info, visibility, index, _, _ = entry
        binding, kind = info >> 4, info & 15
        if not loc or loc >= len(names) or binding not in (1, 2, 10):
            continue
        name = names[loc:names.index(0, loc)].decode('utf-8', errors='backslashreplace')
        if index == 0:
            imports.add(name)
        elif visibility & 3 in (0, 3):
            exports.append((name, 5 if index == 0xfff2 else kind, table['entsize'], loc))
    return exports, imports


def lookup_literals(data, sections):
    names = set()
    for item in sections:
        if item['type'] != 1 or not item['flags'] & 2 or item['flags'] & 4:
            continue
        offset = item['offset']
        for match in SO.finditer(data, offset, offset+item['size']):
            names.add(match[0].decode('ascii'))
    return names


def read_primary(path):
    with gzip.open(path, 'rb') as stream:
        for _, node in ET.iterparse(stream, events=('end',)):
            if not node.tag.endswith('}package'):
                continue
            version = node.find('{*}version')
            name = node.findtext('{*}name')
            yield dict(name=name, arch=node.findtext('{*}arch'), ver=version.get('ver'),
                       rel=version.get('rel'), vcs=version.get('vcs', ''),
                       checksum=node.findtext('{*}checksum'),
                       source=node.findtext('{*}format/{*}sourcerpm'),
                       files=[n.text for n in node.findall('{*}format/{*}file')],
                       location=node.find('{*}location').get('href'))
            node.clear()


def sdk_catalogue(primary, cache_dirs):
    devel = defaultdict(list)
    owners = {}
    rpm_by_name = defaultdict(list)
    for cache in cache_dirs:
        for rpm in cache.glob('*/*-devel-*.rpm'):
            rpm_by_name[rpm.name].append(rpm)
    for path in primary:
        for item in read_primary(path):
            if item['arch'] not in ('armv7l', 'noarch'):
                continue
            owners[item['name']+'.'+item['arch'], item['ver']+'-'+item['rel']] = item['source']
            if not item['name'].endswith('-devel'):
                continue
            headers = [name for name in item['files'] if HEADERS.search(name)]
            source = 'retained primary <file>'
            for rpm in rpm_by_name[Path(item['location']).name]:
                if headers:
                    break
                if sha(rpm.read_bytes()) == item['checksum']:
                    p = subprocess.check_output(['rpm', '-qpl', str(rpm)], text=True)
                    headers = [name for name in p.splitlines() if HEADERS.search(name)]
                    source = 'SHA-matched cached RPM file list'
            devel[item['source']].append((item['name'], len(headers), headers[:2], source))
    return owners, devel


def main():
    p = argparse.ArgumentParser()
    for name in ('rootfs','details','d7','o4','linkers','output','private'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--primary', type=Path, action='append', required=True)
    p.add_argument('--rpm-cache', action='append', type=Path, default=[])
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    a.private.mkdir(parents=True, exist_ok=True)
    d7_bytes = a.d7.read_bytes()
    if sha(d7_bytes) != 'b0796a261370d7ba22625efacebf5815f58ae505ed4b6ba187eafa0ec5c636b5':
        raise SystemExit('D7 per-ELF evidence hash mismatch')
    d7 = {r['path']: r for r in csv_rows(a.d7)}
    with gzip.open(a.details, 'rt') as stream:
        image = {r['path']:r for r in json.load(stream) if r['image']=='rootfs.img'}
    if image.keys() != d7.keys() or len(image) != 2837:
        raise ValueError('image scope mismatch')
    o4 = {('/'+r['elf'].lstrip('/')): r for r in csv_rows(a.o4)}
    with a.linkers.open(newline='') as stream:
        by_sha = defaultdict(list)
        known = {row['sha256'] for row in d7.values()}
        for row in csv.DictReader(stream, delimiter='\t'):
            if row['arch'] == 'armv7l' and row['elf_sha256'] in known:
                by_sha[row['elf_sha256']].append(row)
    owners, devel = sdk_catalogue(a.primary, a.rpm_cache)

    index, by_package, by_soname = {}, defaultdict(list), defaultdict(set)
    for path, rec in image.items():
        data = (a.rootfs / path.lstrip('/')).read_bytes()
        if sha(data) != d7[path]['sha256'] or d7[path]['sha256'] != rec['sha256']:
            raise ValueError('D7/image/file mismatch: '+path)
        if rec.get('package') != (d7[path]['package'] if d7[path]['package'] != 'UNKNOWN' else rec.get('package')):
            raise ValueError('package identity mismatch: '+path)
        exports, imports = load_symbols(data, rec)
        scope = 'executable' if (rec['type'] == 2 or rec.get('interpreter') and not rec.get('soname')) else 'dso'
        if rec.get('program_headers_are_debug_copy') or not rec['loads']:
            scope = 'non-runtime'
        dirname = rec.get('package') or 'UNKNOWN'
        o4_row = o4.get(path, {})
        o4_hit = int(o4_row.get('namespace_suspect_count', 0))
        if o4_row and o4_row['sha256'] != rec['sha256']:
            raise ValueError('O4 identity mismatch: '+path)
        matches = [{"linker":r['actual_linker'], "version":r['linker_version'],
                    "evidence":r['linker_evidence_kind'], "snapshot":r['snapshot'],
                    "provenance":r['provenance'], "status":r['status'],
                    "rpm":r['rpm_nevra']} for r in by_sha[rec['sha256']]
                   if r['path'] == path or Path(r['path']).name == Path(path).name]
        row = dict(package=dirname, scope=scope, sha256=rec['sha256'], exports=exports,
                   imports=sorted(imports), needed=rec['needed'], soname=rec['soname'] or '',
                   lookup_apis=sorted(LOOKUP & imports),
                   literals=sorted(lookup_literals(data, rec['sections'])) if LOOKUP & imports else [],
                   gnu_hash=rec['section_sizes'].get('.gnu.hash',0),
                   source=rec.get('source') or '', version=rec.get('package_version') or '',
                   o4_count=o4_hit, o4_breakdown=o4_row.get('namespace_breakdown',''),
                   linker_markers=list(rec.get('comment') or []) if isinstance(rec.get('comment'),list) else rec.get('comment',''),
                   linkers=matches)
        index[path] = row
        by_package[dirname].append(path)
        if scope == 'dso':
            for name in {row['soname'], Path(path).name,
                         *(Path(x).name for x in rec.get('hardlink_paths', []))} - {''}:
                by_soname[name].add(path)

    imports_all = set().union(*(set(item['imports']) for item in index.values()))
    consumers = defaultdict(set)
    dynamic = defaultdict(set)
    needed_rows, lookup_rows = [], []
    names_by_elf = {p:{x[0] for x in r['exports']} for p,r in index.items() if r['scope']=='dso'}
    for path,row in index.items():
        names = set(row['imports'])
        for soname in sorted(set(row['needed'])):
            providers = sorted(by_soname.get(soname, ()))
            for target in providers:
                pkg = index[target]['package']
                count = len(names & names_by_elf[target])
                if count:
                    consumers[pkg].add(path)
                needed_rows.append(dict(package=pkg, dso=target, consumer=path, needed=soname,
                                        same_name_imports=count, provider_candidates=len(providers)))
        for literal in row['literals']:
            providers = sorted(by_soname.get(literal, ()))
            for target in providers:
                pkg = index[target]['package']
                dynamic[pkg].add(path)
                lookup_rows.append(dict(package=pkg, dso=target, consumer=path,
                                        imported_api=';'.join(row['lookup_apis']), literal=literal,
                                        provider_candidates=len(providers), status='CO_OCCURRENCE'))
    sums = []
    per_elf = []
    for pkg, paths in sorted(by_package.items()):
        counts = Counter()
        basis = defaultdict(list)
        sdk_seen = set()
        for path in paths:
            row = index[path]
            counts[row['scope']] += 1
            kinds = row['exports'] if row['scope']=='dso' else []
            screen = [x for x in kinds if x[1] in (1,2) and x[0] not in imports_all]
            # Count each removed string-table offset once, excluding names of
            # other definitions that still use the same offset.
            retained = {x[3] for x in kinds if x[1] not in (1,2) or x[0] in imports_all}
            strings = {x[3]:x[0] for x in screen if x[3] not in retained}
            sym = sum(x[2] for x in screen)
            st = sum(len(name.encode())+1 for name in strings.values())
            h = min(4*len(screen),row['gnu_hash'])
            counts.update(dict(unused=len(screen), dynsym=sym, dynstr=st, gnu_hash=h, total=sym+st+h))
            per_elf.append(dict(package=pkg,path=path,sha256=row['sha256'],scope=row['scope'],
                                no_direct_exports=len(screen),dynsym_proxy=sym,dynstr_proxy=st,gnu_hash_proxy=h))
            if row['scope']=='dso' and re.match(r'^/usr/apps/[^/]+/lib/',path):
                basis['private'].append(path)
            match = PLUGIN.search(path)
            if row['scope']=='dso' and match:
                basis['plugin path'].append(path)
            if row['o4_count']:
                basis['O4 namespace hit'].append(path+' '+row['o4_breakdown'])
            for ln in row['linkers']:
                if ln['linker']=='LLD_OTHER' or 'VENDOR' in (ln['provenance']+' '+ln['evidence']).upper():
                    basis['vendor toolchain'].append(path+' '+ln['linker']+' '+ln['version'])
            key = owners.get((pkg,row['version']))
            for devel_name,n,examples,source in devel.get(key,[]):
                if devel_name in sdk_seen:
                    continue
                sdk_seen.add(devel_name)
                label = 'SDK confirmed' if n else 'devel headers unverified'
                basis[label].append(devel_name+(' '+source+' '+', '.join(examples) if n else ''))
        sums.append(dict(package=pkg,source_revision=';'.join(sorted({index[x]['source'] for x in paths if index[x]['source']})),
                         no_direct_exports=counts['unused'],dynsym_proxy=counts['dynsym'],dynstr_proxy=counts['dynstr'],
                         gnu_hash_proxy=counts['gnu_hash'],total_proxy=counts['total'],dsos=counts['dso'],
                         executables=counts['executable'],non_runtime=counts['non-runtime'],
                         direct_import_elf=len(consumers[pkg]),
                         external_direct_import_elf=sum(index[x]['package'] != pkg for x in consumers[pkg]),
                         dlopen_dlsym_literal_elf=len(dynamic[pkg]),
                         categories=';'.join(sorted(basis)),basis=json.dumps(basis,sort_keys=True)))
    sums.sort(key=lambda row:(-row['total_proxy'],row['package']))
    write_csv(a.output/'packages.csv',sums)
    write_csv(a.output/'elf-proxies.csv',per_elf)
    write_csv(a.output/'needed-consumers.csv',needed_rows)
    write_csv(a.output/'dynamic-lookup-literals.csv',lookup_rows)
    with gzip.open(a.private/'elf-index.json.gz','wt') as stream:
        json.dump(index,stream,separators=(',',':'))
    summary=dict(sha_checked=len(index),d7_csv_sha256=sha(d7_bytes),
                 image_inventory_sha256=sha(a.details.read_bytes()),
                 o4_csv_sha256=sha(a.o4.read_bytes()),linker_evidence_sha256=sha(a.linkers.read_bytes()),
                 packages=len(sums),unknown_ownership_elf=len(by_package.get('UNKNOWN',[])),
                 top=sums[:14])
    (a.output/'census-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:summary[k] for k in ('sha_checked','packages','unknown_ownership_elf')}))
    for row in sums[:15]:
        print(*(row[k] for k in ('package','total_proxy','dsos','executables','direct_import_elf',
                                  'dlopen_dlsym_literal_elf','categories')),sep=' | ')


if __name__ == '__main__':
    main()
