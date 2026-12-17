#!/usr/bin/env python3
"""Derive D-12 inputs from the saved Baseline and D-11 evidence."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import subprocess
import sys

from analyze import ENTRY, write_csv
from d11_verify import elf, sha
from pm_allowlist import demangle

HERE = Path(__file__).resolve().parent
SRC = Path('GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0/home/abuild/rpmbuild/BUILD/grpc-1.76.0')
EXTRA = 'libgrpc_plugin_support.so.1.76.0'


def symbols(path, option):
    raw = subprocess.check_output(['readelf', '-W', option, str(path)], text=True,
                                  errors='backslashreplace')
    return [match.groups() for line in raw.splitlines() if (match := ENTRY.match(line))]


def classify(name, kinds):
    if name.startswith('_ZGV'):
        return 'guard variable'
    if name.startswith(('_ZTV', '_ZTT', '_ZTC')):
        return 'vtable/VTT'
    if name.startswith(('_ZTI', '_ZTS')):
        return 'typeinfo/typeinfo name'
    if len(kinds) == 1:
        return {'FUNC': 'function', 'OBJECT': 'object', 'TLS': 'TLS',
                'IFUNC': 'IFUNC'}.get(next(iter(kinds)), next(iter(kinds)))
    return '/'.join(sorted(kinds))


def diagnostics(source, runtime, definitions, d11, out):
    log = runtime / 'candidate.qemu.log'
    names = re.findall(r"Metric with name '([^']+)' registered more than once", log.read_text())
    header = Path('src/core/lib/resource_quota/telemetry.h')
    contents = (source / header).read_text()
    loaded = {Path(match).name for match in re.findall(
        r'=> /candidate/usr/lib/(\S+)', (runtime / 'candidate.maps').read_text())}
    by_soname = {}
    for records in definitions.values():
        for path in records:
            by_soname[elf(path)['soname']] = path
    mapped = {soname: by_soname[soname] for soname in sorted(loaded & by_soname.keys())}
    d11_local = {}
    rows = []
    for name in names:
        registration = re.search(r'\b(k\w+)\s*=\s*(Register\w+)\(\s*"' +
                                 re.escape(name) + '"', contents)
        if not registration:
            raise ValueError('metric registration missing: ' + name)
        var, method = registration.groups()
        obj = f'_ZN9grpc_core19ResourceQuotaDomain{len(var)}{var}E'
        guard = f'_ZGV{obj[2:]}'
        providers = [soname for soname, path in mapped.items()
                     if path in definitions[obj] and path in definitions[guard]]
        for soname in providers:
            if soname not in d11_local:
                path = source / 'cmake/build' / mapped[soname].name
                d11_local[soname] = {raw for typ, bind, _, index, raw in symbols(path, '--syms')
                                    if bind == 'LOCAL' and typ == 'OBJECT' and index != 'UND'}
        if len(providers) < 2 or {obj, guard} & d11 or any(
                {obj, guard} - d11_local[soname] for soname in providers):
            raise ValueError('local object/guard evidence incomplete: ' + name)
        rows.append(dict(metric=name, source=f'{header}:{contents.count(chr(10), 0, registration.start()) + 1}',
                         register=method, actually_loaded_providers=';'.join(providers),
                         hidden_object=obj, hidden_guard=guard,
                         baseline_exporting_dsos=len(definitions[obj]),
                         d11_local_copies=len(providers), evidence='PASS'))
    if len(rows) != 5 or len(set(names)) != 5:
        raise ValueError('expected five distinct diagnostics')
    write_csv(out / 'd12-duplicate-metrics.csv', rows)
    return {'diagnostics': len(rows), 'diagnostic_log_sha256': sha(log),
            'loader_list_sha256': sha(runtime / 'candidate.maps')}


def main():
    p = argparse.ArgumentParser()
    for name in ('d10', 'd11', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--d11-source', type=Path,
                   help='Archived D-11 telemetry header and CMake output tree')
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=True)
    paths = [a.d10 / 'baseline-extract' / row['path'].lstrip('/')
             for row in csv.DictReader((HERE / 'grpc-elf-census.csv').open())]
    build = a.d10 / 'baseline' / SRC / 'cmake/build'
    providers = paths + [build / EXTRA]
    definitions = defaultdict(dict)
    tables = {}
    for path in providers:
        tables[path] = symbols(path, '--dyn-syms')
        for typ, bind, vis, index, full in tables[path]:
            if index != 'UND' and full and bind in ('GLOBAL', 'WEAK', 'UNIQUE') and vis in ('DEFAULT', 'PROTECTED'):
                definitions[full.split('@', 1)[0]].setdefault(path, set()).add(typ)

    duplicates = {name for name, defs in definitions.items() if len(defs) >= 2}
    d11 = set((HERE / 'd11-allowlist.txt').read_text().splitlines())
    source = a.d11_source or a.d11 / 'candidate' / SRC
    summary = diagnostics(source, a.d11 / 'analysis/helloworld-measured',
                          definitions, d11, out)
    added = duplicates - d11
    allow = d11 | duplicates
    if any(re.search(r'["\\\n]', x) for x in allow):
        raise ValueError('unsupported map quoting')
    (out / 'd12-allowlist.txt').write_text('\n'.join(sorted(allow)) + '\n')
    map_path = out / 'd12-allowlist.map'
    map_path.write_text('{\n  global:\n' + ''.join(f'    "{x}";\n' for x in sorted(allow))
                        + '  local: *;\n};\n')
    pretty = demangle(added)
    added_rows = []
    for name in sorted(added):
        defs = definitions[name]
        kinds = set().union(*defs.values())
        added_rows.append(dict(symbol=name, demangled=pretty[name],
                               kind=classify(name, kinds),
                               dsos=';'.join(sorted(p.name for p in defs))))
    write_csv(out / 'd12-added-names.csv', added_rows)

    estimates = []
    for path in paths:
        dropped = [full.split('@', 1)[0] for typ, bind, vis, index, full in tables[path]
                   if full and index != 'UND' and bind in ('GLOBAL', 'WEAK', 'UNIQUE')
                   and vis in ('DEFAULT', 'PROTECTED') and full.split('@', 1)[0] not in allow]
        # Approximate string savings with unique removed names that do not
        # remain as imports. ELF string suffix sharing and linker packing can
        # change the actual bytes. No code GC savings are included.
        imports = {full.split('@', 1)[0] for _, _, _, idx, full in tables[path] if idx == 'UND'}
        estimates.append(dict(dso=path.name, hidden_entries=len(dropped), dynsym=16 * len(dropped),
                              gnu_hash=4 * len(dropped),
                              dynstr=sum(len(x.encode()) + 1 for x in set(dropped) - imports)))
    write_csv(out / 'd12-estimate.csv', estimates)
    proxy = {k: sum(r[k] for r in estimates) for k in ('dynsym', 'gnu_hash', 'dynstr')}

    # Replay the 82 frozen D-11 checks, then show the tested map is a subset
    # of the D-12 map. The superset cannot invalidate a name-presence check.
    baseline = a.d10 / 'baseline'
    replay = out / 'd11-replay'
    subprocess.run([sys.executable, '-B', str(HERE / 'd11_allowlist_preflight.py'),
                    '--trace', str(baseline / 'logs/execve.log'),
                    '--build-dir', str(baseline / SRC / 'cmake/build'),
                    '--package-root', str(a.d10 / 'baseline-extract'),
                    '--consumer-root', str(a.d11 / 'consumers'),
                    '--preflight', str(HERE), '--output', str(replay)],
                   capture_output=True, check=True)
    tested = set((replay / 'd11-allowlist.txt').read_text().splitlines())
    if tested != d11:
        raise ValueError('regenerated D-11 map differs from frozen input')
    checks = list(csv.DictReader((replay / 'd11-preflight.csv').open()))
    on_disk = set(re.findall(r'^    "([^"]+)";$', map_path.read_text(), re.M))
    checks.append(dict(scope='duplicate_exports', id='', target='DSO duplicate definitions',
                       artifact_present=True, package_imports=len(duplicates),
                       missing=len(duplicates - on_disk),
                       status='PASS' if duplicates <= on_disk and tested <= on_disk else 'FAIL'))
    write_csv(out / 'd12-preflight.csv', checks, list(checks[0]))
    summary.update(added_names=len(added), duplicates=len(duplicates), allowlist=len(allow),
                   added_by_type=dict(Counter(r['kind'] for r in added_rows)), proxy_bytes=proxy,
                   total_proxy_bytes=sum(proxy.values()), map_sha256=sha(map_path),
                   pass_rows=sum(r['status'] == 'PASS' for r in checks), checks=len(checks))
    (out / 'd12-preflight-summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary['pass_rows'] == summary['checks'] == 83 and sum(proxy.values()) >= 200_000 else 1


if __name__ == '__main__':
    sys.exit(main())
