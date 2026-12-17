#!/usr/bin/env python3
"""Summarize D-11 saved builds and audit their frozen image dependency scope."""
import argparse
from collections import Counter, defaultdict, deque
import csv
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import posixpath
import re
import shlex
import subprocess

from analyze import ENTRY, NEEDED, SONAME, write_csv
from audit_d10_partial_argv import read
from pm_allowlist import demangle, public

HERE = Path(__file__).resolve().parent
BUILD = Path('home/abuild/rpmbuild/BUILD/grpc-1.76.0/cmake/build')


def run(*argv):
    return subprocess.check_output(argv, text=True, errors='backslashreplace')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@lru_cache(maxsize=None)
def elf(path):
    result = run('readelf', '-W', '-d', '-l', '--dyn-syms', '-V', str(path))
    imports, exports = set(), set()
    for line in result.splitlines():
        match = ENTRY.match(line)
        if match:
            typ, bind, visibility, index, name = match.groups()
            if not name or bind not in ('GLOBAL', 'WEAK', 'UNIQUE'):
                continue
            if index == 'UND':
                imports.add((name, bind))
            elif visibility in ('DEFAULT', 'PROTECTED'):
                exports.add((name, typ, bind, visibility))
    version_needs = set()
    current_file = None
    for line in result.splitlines():
        file_match = re.search(r'File: (\S+)\s+Cnt:', line)
        if file_match:
            current_file = file_match.group(1)
        need = re.search(r'Name: (\S+)\s+Flags: (\S+)\s+Version:', line)
        if need and current_file:
            version_needs.add((current_file, *need.groups()))
    version_defs = tuple(sorted(re.findall(r'Index: \d+\s+Cnt: \d+\s+Name: (\S+)', result)))
    protections = dict(
        load_flags=[re.sub(r'\s+', '', flags) for flags in re.findall(
            r'^\s*LOAD\s+(?:0x[0-9a-f]+\s+){5}([RWE ]+)\s+0x', result, re.M)],
        relro='GNU_RELRO' in result,
        stack=re.findall(r'^\s*GNU_STACK\s+(?:0x[0-9a-f]+\s+){5}([RWE ]+)\s+0x', result, re.M),
        bind_now=bool(re.search(r'\(BIND_NOW\)|\(FLAGS(?:_1)?\).*\b(?:BIND_NOW|NOW)\b', result)),
        textrel='(TEXTREL)' in result or bool(re.search(r'\(FLAGS\).*\bTEXTREL\b', result)),
    )
    return dict(imports=imports, exports=exports, needed=NEEDED.findall(result),
                soname=(SONAME.findall(result) or [''])[0],
                version=(tuple(sorted(version_needs)), version_defs),
                security=protections)


def normalize_probe(arg):
    arg = re.sub(r'\bcmTC_[0-9a-f]{5}\b', 'cmTC_TEMP', arg)
    arg = re.sub(r'(?<=CMakeScratch/TryCompile-)[A-Za-z0-9]{6}(?=/)', 'TEMP', arg)
    return re.sub(r'^(/tmp/CMakeC(?:XX)?CompilerId-)[0-9a-f]{6}(\.o)$', r'\1TEMP\2', arg)


def norm(argvs):
    result = Counter()
    for argv, count in argvs.items():
        result[tuple(map(normalize_probe, argv))] += count
    return result


def without_map(argv):
    return tuple(x for x in argv if not x.startswith('--version-script=') and x != '--undefined-version')


def argv_report(baseline, candidate, roots, output):
    bc, bl, bbad = read(baseline / 'logs/execve.log')
    cc, cl, cbad = read(candidate / 'logs/execve.log')
    response = lambda argv: any(re.fullmatch(r'@/tmp/response-[a-f0-9]+\.txt', x) for x in argv)
    normalized = Counter()
    for argv, count in cl.items():
        if not response(argv):
            normalized[without_map(argv)] += count
    direct_baseline = Counter({argv: count for argv, count in bl.items() if not response(argv)})
    rows = []
    links = []
    for root in roots:
        files = {}
        for path in (root / BUILD / 'CMakeFiles').glob('*.dir/link.txt'):
            lines = [shlex.split(x) for x in path.read_text().splitlines() if x.strip()]
            files[path.parent.name] = lines
        links.append(files)
    for name in sorted(set(links[0]) | set(links[1])):
        before = links[0].get(name, [])
        after = links[1].get(name, [])
        flags = [arg for line in after for arg in line if arg.startswith('-Wl,--version-script=')
                 or arg == '-Wl,--undefined-version']
        cleaned = [[arg for arg in line if arg not in flags] for line in after]
        rows.append(dict(target=name.removesuffix('.dir'), flags=len(flags), only_map_change=before == cleaned))
    write_csv(output / 'd11-argv-targets.csv', rows)
    affected = []
    for argv, count in cl.items():
        if argv != without_map(argv):
            affected.extend([dict(target=Path(argv[argv.index('-o') + 1]).name,
                                  shared='-shared' in argv)] * count)
    write_csv(output / 'd11-argv-direct-effects.csv', affected)
    tools = []
    for row in rows:
        name = row['target']
        if not re.fullmatch(r'grpc_\w+_plugin', name):
            continue
        left, right = [elf(root / BUILD / name) for root in roots]
        tools.append(dict(target=name, baseline_exports=len(left['exports']),
                          candidate_exports=len(right['exports']),
                          exports_equal=left['exports'] == right['exports'],
                          needed_equal=left['needed'] == right['needed']))
    write_csv(output / 'd11-plugin-executables.csv', tools)
    return dict(compile_baseline=bc.total(), compile_candidate=cc.total(),
                compile_exact=bc == cc, compile_after_probe_normalization=norm(bc) == norm(cc),
                links_baseline=bl.total(), links_candidate=cl.total(), directly_affected=len(affected),
                directly_affected_executables=sum(not x['shared'] for x in affected),
                direct_link_after_normalization=norm(direct_baseline) == norm(normalized),
                response_calls=[sum(n for a, n in records.items() if response(a)) for records in (bl, cl)],
                saved_cmake_links=len(rows), cmake_affected=sum(bool(x['flags']) for x in rows),
                plugin_executables_unchanged=sum(x['exports_equal'] and x['needed_equal'] for x in tools),
                saved_cmake_link_differences=sum(not x['only_map_change'] for x in rows),
                parse_failures=bbad + cbad)


def rpm_report(attempts, roots, output):
    fmt = '%{NAME}|%{EPOCH}|%{VERSION}|%{RELEASE}|%{ARCH}\n'
    installed = [set(run('rpm', '--root', str(root), '--dbpath', '/var/lib/rpm',
                         '-qa', '--qf', fmt).splitlines()) for root in roots]
    rpms = [{p.name: p for p in (attempt / 'GBS-ROOT/local/repos/tizen_unified_standard/armv7l/RPMS').glob('*.rpm')}
            for attempt in attempts]
    rows = []
    for name in sorted(rpms[0].keys() | rpms[1].keys()):
        left, right = (side[name] for side in rpms)
        kind = ('debuginfo' if '-debuginfo-' in name else 'debugsource' if '-debugsource-' in name
                else 'devel' if '-devel-' in name else 'runtime')
        rows.append(dict(rpm=name, kind=kind, baseline=left.stat().st_size, candidate=right.stat().st_size,
                         delta=right.stat().st_size - left.stat().st_size,
                         provides_equal=sorted(run('rpm', '-qp', '--provides', str(left)).splitlines())
                         == sorted(run('rpm', '-qp', '--provides', str(right)).splitlines()),
                         requires_equal=sorted(run('rpm', '-qp', '--requires', str(left)).splitlines())
                         == sorted(run('rpm', '-qp', '--requires', str(right)).splitlines())))
    write_csv(output / 'd11-rpm-ab.csv', rows)
    return dict(deps=[len(x) for x in installed], deps_equal=installed[0] == installed[1],
                rpm_rows=rows)


def abi_report(paths, trees, output, allow=None):
    rows = []
    diff = []
    if allow is None:
        allow = set((HERE / 'd11-allowlist.txt').read_text().splitlines())
    exports = {name: [elf(root / name.lstrip('/')) for root in trees] for name in paths}
    pretty = demangle({x[0].split('@', 1)[0] for pair in exports.values() for x in pair[0]['exports']})
    for name, (left, right) in exports.items():
        required = {x for x in left['exports'] if x[0].split('@', 1)[0] in allow}
        missing_public = sum(public(x[0].split('@', 1)[0], pretty[x[0].split('@', 1)[0]])
                             for x in required - right['exports'])
        for kind, entries in [('removed', left['exports'] - right['exports']),
                              ('added', right['exports'] - left['exports'])]:
            diff.extend(dict(path=name, action=kind, symbol=x[0], type=x[1], bind=x[2], visibility=x[3])
                        for x in sorted(entries))
        rows.append(dict(path=name, retained_allowlisted=len(required & right['exports']),
                         missing_allowlisted=len(required - right['exports']), missing_public=missing_public,
                         soname_equal=left['soname'] == right['soname'], needed_order_equal=left['needed'] == right['needed'],
                         needed_set_equal=set(left['needed']) == set(right['needed']),
                         needed_removed=';'.join(sorted(set(left['needed']) - set(right['needed']))),
                         needed_added=';'.join(sorted(set(right['needed']) - set(left['needed']))),
                         version_records_equal=left['version'][:3] == right['version'][:3],
                         security_equal=left['security'] == right['security']))
        if left['needed'] != right['needed']:
            (output / 'd11-needed-difference.json').write_text(json.dumps(
                {'path': name, 'baseline': left['needed'], 'candidate': right['needed']}, indent=2) + '\n')
    write_csv(output / 'd11-abi-checks.csv', rows)
    write_csv(output / 'd11-export-differences.csv', diff)
    return {key: sum(r[key] for r in rows) for key in rows[0]
            if key.endswith('_equal') or key.startswith(('missing_', 'retained_'))}


def resolution(paths, trees, image, inventory, cache, output, consumers=None, removed_edges=None):
    records = {r['path']: r['sha256'] for r in csv.DictReader(inventory.open())}
    aliases = defaultdict(list)
    for name in records:
        if name.startswith(('/usr/lib/', '/lib/')):
            aliases[Path(name).name].append(name)
    for name in paths:
        if sha(trees[0] / name.lstrip('/')) != records[name]:
            raise ValueError('baseline identity changed: ' + name)
    package = {elf(trees[0] / p.lstrip('/'))['soname']: p for p in paths}

    @lru_cache(maxsize=None)
    def get_image(name):
        dest = cache / name.lstrip('/')
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(['debugfs', '-R', f'dump {name} {dest}', str(image)],
                           capture_output=True, check=True)
        if sha(dest) != records[name]:
            raise ValueError('image ELF identity changed: ' + name)
        return dest

    @lru_cache(maxsize=None)
    def provider(soname):
        if soname in package:
            return package[soname]
        options = [p for base, rows in aliases.items()
                   if base == soname or base.startswith(soname + '.') for p in rows]
        matches = [p for p in options if elf(get_image(p))['soname'] == soname]
        if not matches:
            for directory in ('/usr/lib', '/lib'):
                link = f'{directory}/{soname}'
                stat = run('debugfs', '-R', f'stat {link}', str(image))
                symlink = re.search(r'Fast link dest: "([^"]+)"', stat)
                if symlink:
                    dest = posixpath.normpath(posixpath.join(directory, symlink.group(1)))
                    if dest in records:
                        return dest
        return matches[0] if len(matches) == 1 else None

    def lookup(name, side):
        return elf(trees[side] / name.lstrip('/')) if name in paths else elf(get_image(name))

    def check(name, side):
        needed, providers = deque([name]), {}
        unresolved_deps = set()
        while needed:
            path = needed.popleft()
            if path in providers:
                continue
            info = lookup(path, side)
            providers[path] = info
            for soname in info['needed']:
                target = provider(soname)
                if target is None:
                    unresolved_deps.add(soname)
                else:
                    needed.append(target)
        best = {}
        for path, info in providers.items():
            for spelling, *_ in info['exports']:
                best.setdefault(spelling.replace('@@', '@'), path)
                if '@' not in spelling or '@@' in spelling:
                    best.setdefault(spelling.split('@', 1)[0], path)
        imports = lookup(name, side)['imports']
        found = {s: best[s] for s, _ in imports if s in best}
        weak = {s for s, bind in imports if s not in best and bind == 'WEAK'}
        strong = {s for s, bind in imports if s not in best and bind != 'WEAK'}
        return found, weak, strong, unresolved_deps

    if consumers is None:
        consumers = sorted({x['consumer'] for x in csv.DictReader((HERE / 'consumer-bindings.csv').open())} - set(paths))
    rows, anomalies = [], []
    for name in paths + consumers:
        left, right = (check(name, side) for side in (0, 1))
        if removed_edges is not None and name in paths:
            left_elf, right_elf = (lookup(name, side) for side in (0, 1))
            for removed in sorted(set(left_elf['needed']) - set(right_elf['needed'])):
                old_provider = provider(removed)
                version_refs = sorted({version for soname, version, _ in right_elf['version'][0]
                                       if soname == removed})
                exports = lookup(old_provider, 0)['exports'] if old_provider else set()
                compatible = {symbol.replace('@@', '@') for symbol, *_ in exports}
                compatible.update(symbol.split('@@', 1)[0] for symbol, *_ in exports if '@@' in symbol)
                common = sorted({symbol for symbol, _ in right_elf['imports']} & compatible)
                modeled = sorted(symbol for symbol, target in right[0].items() if target == old_provider)
                removed_edges.append(dict(path=name, removed_soname=removed,
                                          baseline_provider=old_provider or 'UNKNOWN',
                                          candidate_version_needs=version_refs, candidate_symbols_matching_exports=common,
                                          candidate_modeled_imports=modeled, candidate_unresolved_strong=sorted(right[2]),
                                          no_imports_proven=bool(old_provider) and not
                                          (version_refs or common or modeled or right[2] or right[3])))
        rows.append(dict(path=name, baseline_resolved=len(left[0]), candidate_resolved=len(right[0]),
                         baseline_weak_unresolved=len(left[1]), candidate_weak_unresolved=len(right[1]),
                         baseline_strong_unresolved=len(left[2]), candidate_strong_unresolved=len(right[2]),
                         candidate_needed_unresolved=';'.join(sorted(right[3])),
                         changed_provider=sum(left[0][s] != right[0][s] for s in left[0].keys() & right[0].keys())))
        for category, names in [('candidate_strong_unresolved', right[2]), ('candidate_weak_unresolved', right[1])]:
            anomalies.extend(dict(path=name, category=category, symbol=s, baseline_provider=left[0].get(s, ''))
                             for s in sorted(names))
    write_csv(output / 'd11-resolution.csv', rows)
    if anomalies:
        write_csv(output / 'd11-resolution-unresolved.csv', anomalies)
    return dict(targets=len(rows), passing_strong=sum(not x['candidate_strong_unresolved']
                                                      and not x['candidate_needed_unresolved'] for x in rows),
                resolved=sum(x['candidate_resolved'] for x in rows),
                unresolved_weak=sum(x['candidate_weak_unresolved'] for x in rows),
                unresolved_strong=sum(x['candidate_strong_unresolved'] for x in rows),
                changed_provider=sum(x['changed_provider'] for x in rows))


def main():
    parser = argparse.ArgumentParser()
    for name in ('baseline', 'candidate', 'baseline_extract', 'candidate_extract',
                 'image', 'inventory', 'cache', 'output'):
        parser.add_argument('--' + name.replace('_', '-'), type=Path, required=True)
    a = parser.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    build_roots = [attempt / 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
                   for attempt in (a.baseline, a.candidate)]
    paths = [x['path'] for x in csv.DictReader((HERE / 'grpc-elf-census.csv').open())]
    trees = [a.baseline_extract, a.candidate_extract]
    elf_rows = list(csv.DictReader((HERE / 'd11-elf-ab.csv').open()))
    totals = {}
    for field in elf_rows[0]:
        if field.startswith('left_') and field not in ('left_sha256', 'left_soname'):
            key = field.removeprefix('left_')
            totals[key] = [sum(int(x[f'{side}_{key}']) for x in elf_rows) for side in ('left', 'right')]
    results = dict(argv=argv_report(a.baseline, a.candidate, build_roots, a.output),
                   rpm=rpm_report((a.baseline, a.candidate), build_roots, a.output),
                   abi=abi_report(paths, trees, a.output), elf_bytes=totals)
    results['resolution'] = resolution(paths, trees, a.image, a.inventory, a.cache, a.output)
    (a.output / 'd11-verification.json').write_text(json.dumps(results, indent=2, sort_keys=True) + '\n')
    print(json.dumps(results, sort_keys=True))


if __name__ == '__main__':
    main()
