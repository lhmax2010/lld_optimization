#!/usr/bin/env python3
"""Bounded, read-only gRPC ELF census from an existing image inventory/rootfs.

This models DT_NEEDED breadth-first lookup. It does not claim to reproduce
dlopen scopes, preloads, symbol interposition, or a deployed dynamic loader.
"""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess


ENTRY = re.compile(r'^\s*\d+:\s+[0-9a-fA-F]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(\S*)')
SECTION = re.compile(r'^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+')
NEEDED = re.compile(r'\(NEEDED\).*\[([^]]+)\]')
SONAME = re.compile(r'\(SONAME\).*\[([^]]+)\]')


def tool(*argv):
    p = subprocess.run(argv, capture_output=True, text=True, errors='replace', timeout=90)
    return p.stdout if p.returncode == 0 else ''


def dynamic(path):
    output = tool('readelf', '-W', '-d', str(path))
    return [x for x in NEEDED.findall(output)], (SONAME.findall(output) or [None])[0]


def symbols(path):
    out = []
    for line in tool('readelf', '-W', '--dyn-syms', str(path)).splitlines():
        match = ENTRY.match(line)
        if not match:
            continue
        typ, binding, visibility, ndx, name = match.groups()
        if not name or binding not in ('GLOBAL', 'WEAK'):
            continue
        out.append((name.split('@', 1)[0], ndx == 'UND', typ, binding, visibility, name))
    return out


def section_ranges(path):
    result = {}
    for line in tool('readelf', '-W', '-S', str(path)).splitlines():
        match = SECTION.match(line)
        if match:
            result[match[1]] = (int(match[2], 16), int(match[3], 16))
    return result


def category(name):
    if name.startswith(('grpc_', 'gpr_')):
        return 'grpc_gpr_C'
    if name.startswith(('_ZN4grpc', '_ZNK4grpc', '_ZTVN4grpc', '_ZTIN4grpc', '_ZTSN4grpc')):
        return 'grpc_CXX'
    if name.startswith(('_ZN9grpc_core', '_ZNK9grpc_core', '_ZTVN9grpc_core', '_ZTIN9grpc_core')):
        return 'grpc_core_internal'
    if name.startswith(('_ZN4absl', '_ZNK4absl', '_ZTVN4absl', '_ZTIN4absl', '_ZTSN4absl')):
        return 'absl_CXX'
    if name.startswith(('upb_', '_ZN3upb')):
        return 'upb'
    if name.startswith(('_ZN6google8protobuf', '_ZNK6google8protobuf', 'google_protobuf_')):
        return 'protobuf_CXX'
    if name.startswith(('_ZNSt', '_ZNKSt', '_ZSt', '_ZTVSt')):
        return 'std_template'
    return 'other'


def write_csv(path, rows, fields=None):
    fields = fields or sorted({key for row in rows for key in row})
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--rootfs', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    records = list(csv.DictReader(a.inventory.open()))
    rows = {r['path']: r for r in records if (a.rootfs / r['path'].lstrip('/')).is_file()}
    grpc_paths = sorted(path for path, r in rows.items()
                        if r['package'] == 'libgrpc.armv7l' and path.startswith('/usr/lib/'))
    for name in grpc_paths:
        digest = hashlib.sha256((a.rootfs / name.lstrip('/')).read_bytes()).hexdigest()
        if digest != rows[name]['sha256']:
            raise SystemExit('gRPC baseline identity mismatch: ' + name)
    with ThreadPoolExecutor(max_workers=4) as pool:
        dynamic_data = dict(zip(rows, pool.map(lambda x: dynamic(a.rootfs / x.lstrip('/')), rows)))
    aliases = defaultdict(set)
    for name, (_, soname) in dynamic_data.items():
        aliases[Path(name).name].add(name)
        if soname:
            aliases[soname].add(name)
    needed_names = {dynamic_data[x][1] for x in grpc_paths} | {Path(x).name for x in grpc_paths}
    needed_names.discard(None)
    direct = sorted(path for path, (deps, _) in dynamic_data.items()
                    if path not in grpc_paths and set(deps) & needed_names)
    symbol_paths = sorted(set(grpc_paths) | set(direct))
    with ThreadPoolExecutor(max_workers=4) as pool:
        sym = dict(zip(symbol_paths, pool.map(lambda x: symbols(a.rootfs / x.lstrip('/')), symbol_paths)))
    exports = {name: {s[0] for s in sym[name] if not s[1] and s[4] in ('DEFAULT', 'PROTECTED')}
               for name in grpc_paths}
    export_to_libraries = defaultdict(set)
    for name in grpc_paths:
        for symbol in exports[name]:
            export_to_libraries[symbol].add(name)
    census = []
    for name in grpc_paths:
        sec = {k: size for k, (_, size) in section_ranges(a.rootfs / name.lstrip('/')).items()}
        cats = Counter(category(x) for x in exports[name])
        census.append(dict(path=name, package=rows[name]['package'],
                           package_version=rows[name]['package_version'],
                           soname=dynamic_data[name][1],
                           needed=';'.join(dynamic_data[name][0]),
                           elf_bytes=rows[name]['size'],
                           dynsym_bytes=sec.get('.dynsym', 0),
                           dynstr_bytes=sec.get('.dynstr', 0),
                           gnu_hash_bytes=sec.get('.gnu.hash', 0),
                           gnu_version_bytes=sec.get('.gnu.version', 0),
                           gnu_version_d_bytes=sec.get('.gnu.version_d', 0),
                           gnu_version_r_bytes=sec.get('.gnu.version_r', 0),
                           exports=len(exports[name]),
                           **{'export_'+k: cats[k] for k in ('grpc_gpr_C','grpc_CXX','grpc_core_internal','absl_CXX','upb','protobuf_CXX','std_template','other')}))
    write_csv(a.output / 'grpc-elf-census.csv', census)

    # Model breadth-first DT_NEEDED scope for each direct consumer, retaining
    # ambiguity instead of inventing one loader binding when names collide.
    bindings = []
    for consumer in sorted(set(direct) | set(grpc_paths)):
        queue = deque([consumer])
        scope, ambiguous = [], set()
        while queue:
            name = queue.popleft()
            if name in scope:
                continue
            scope.append(name)
            for dep in dynamic_data.get(name, ([], None))[0]:
                candidates = aliases.get(dep, set())
                if len(candidates) == 1:
                    queue.append(next(iter(candidates)))
                elif len(candidates) > 1:
                    ambiguous.add(dep)
        undefined = {x[0] for x in sym.get(consumer, ()) if x[1]}
        for symbol in sorted(undefined & export_to_libraries.keys()):
            providers = export_to_libraries[symbol]
            in_scope = [x for x in scope if x in providers]
            if not in_scope:
                continue
            bindings.append(dict(consumer=consumer, symbol=symbol,
                                 modeled_provider=in_scope[0],
                                 grpc_providers=';'.join(sorted(providers)),
                                 gprc_scope_duplicate=len(in_scope) > 1,
                                 unresolved_needed=';'.join(sorted(ambiguous)),
                                 binding_status='MODEL_ONLY' if not ambiguous else 'UNKNOWN_SCOPE'))
    write_csv(a.output / 'consumer-bindings.csv', bindings)
    used_by_provider = defaultdict(set)
    external_by_provider = defaultdict(set)
    for item in bindings:
        used_by_provider[item['modeled_provider']].add(item['symbol'])
        if item['consumer'] not in grpc_paths:
            external_by_provider[item['modeled_provider']].add(item['symbol'])
    write_csv(a.output / 'library-usage.csv', [
        dict(path=name, exports=len(exports[name]),
             modeled_used_exports=len(used_by_provider[name]),
             modeled_external_used_exports=len(external_by_provider[name]))
        for name in grpc_paths])

    # This is a deliberately conservative *provisional* public-interface
    # proxy. Header-to-mangled-C++ completeness is not established.
    used = {x['symbol'] for x in bindings}
    whitelist = sorted(set(used) | {s for values in exports.values() for s in values
                                   if category(s) in ('grpc_gpr_C','grpc_CXX','upb')})
    (a.output / 'provisional-whitelist.txt').write_text('\n'.join(whitelist) + '\n')
    hidden = sorted({s for values in exports.values() for s in values} - set(whitelist))
    (a.output / 'provisional-hidden.txt').write_text('\n'.join(hidden) + '\n')
    risk = []
    for name in symbol_paths:
        undefined = {s[0] for s in sym[name] if s[1]}
        lookups = sorted(undefined & {'dlopen', 'dlsym', 'dlvsym'})
        if lookups:
            risk.append(dict(path=name, kind='dynamic_lookup_import', count=len(lookups),
                             examples=';'.join(lookups), status='REVIEW'))
        image_path = a.rootfs / name.lstrip('/')
        offset, size = section_ranges(image_path).get('.rodata', (0, 0))
        raw = image_path.read_bytes()[offset:offset + size] if size else b''
        literals = {s.decode('ascii', 'ignore') for s in re.findall(rb'[\x20-\x7e]{4,}', raw)}
        overlap = sorted(literals & set(hidden))
        if overlap:
            risk.append(dict(path=name, kind='hidden_export_name_string',
                             count=len(overlap), examples=';'.join(overlap[:8]), status='GATE_BLOCK'))
    write_csv(a.output / 'dynamic-lookup-risks.csv', risk,
              ['path', 'kind', 'count', 'examples', 'status'])
    hidden_per_lib = {name: len(exports[name] - set(whitelist)) for name in grpc_paths}
    estimates = []
    for row in census:
        name = row['path']
        hidden_here = exports[name] - set(whitelist)
        estimates.append(dict(path=name, hidden_exports=len(hidden_here),
                              dynsym_candidate_bytes=16 * len(hidden_here),
                              hash_chain_proxy_bytes=4 * len(hidden_here),
                              dynstr_naive_ceiling_bytes=min(int(row['dynstr_bytes']),
                                                            sum(len(x) + 1 for x in hidden_here))))
    write_csv(a.output / 'static-estimate.csv', estimates)
    estimate = sum(int(x['dynsym_candidate_bytes']) + int(x['hash_chain_proxy_bytes'])
                   for x in estimates)
    summary = dict(inventory_elf=len(rows), grpc_elf=len(grpc_paths), direct_consumers=len(direct),
                   modeled_bindings=len(bindings), whitelist_symbols=len(whitelist),
                   provisional_hidden_symbols=len(hidden),
                   naive_dynsym_plus_hash_upper_bytes=estimate,
                   dynsym_candidate_bytes=sum(16 * count for count in hidden_per_lib.values()),
                   dynstr_naive_ceiling_bytes=sum(int(x['dynstr_naive_ceiling_bytes']) for x in estimates),
                   grpc_sha_verified=len(grpc_paths),
                   all_public_interface_covered='UNKNOWN',
                   exact_loader_binding_proven='UNKNOWN',
                   risk_rows=len(risk))
    (a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
