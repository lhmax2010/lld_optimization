#!/usr/bin/env python3
"""Build the D-13 map from saved ELF identities and replay all preflight gates."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re
import subprocess
import sys

from analyze import ENTRY, write_csv
from d11_verify import sha
from d12_preflight import EXTRA, HERE, SRC, classify, symbols


DATA_KINDS = {'OBJECT', 'TLS', 'COMMON', 'NOTYPE'}
DATA_PREFIXES = ('_ZGV', '_ZZ', '_ZTI', '_ZTS', '_ZTV', '_ZTT', '_ZTC')


def exports(rows):
    return [(name.split('@', 1)[0], 'COMMON' if index == 'COM' else kind)
            for kind, binding, visibility, index, name in rows
            if index != 'UND' and name and binding in ('GLOBAL', 'WEAK', 'UNIQUE')
            and visibility in ('DEFAULT', 'PROTECTED')]


def inspect_image(item):
    row, path, keys = item
    if sha(path) != row['sha256']:
        raise ValueError('image ELF hash mismatch for ' + row['path'])
    text = subprocess.check_output(['readelf', '-W', '-d', '-l', '--dyn-syms', str(path)],
                                   text=True, errors='backslashreplace')
    # An ET_DYN program with PT_INTERP and no SONAME is an executable.
    # SONAME also admits DSOs that deliberately expose a program entry point.
    if re.search(r'^\s*INTERP\s', text, re.M) and '(SONAME)' not in text:
        return False, set()
    entries = (match.groups() for line in text.splitlines() if (match := ENTRY.match(line)))
    names = {name for name, _ in exports(entries)}
    return True, keys & names


def image_collisions(rows, images, keys, output):
    extracts = output / 'image-elf'
    extracts.mkdir(exist_ok=True)
    commands = defaultdict(list)
    jobs = []
    for i, row in enumerate(rows):
        image = row['image']
        name = row['path']
        if image == 'system-data.img':
            name = name.removeprefix('/opt')
        if not name.startswith('/') or any(x in name for x in ('"', '\n', '\\')):
            raise ValueError('unsupported image path: ' + name)
        dest = extracts / str(i)
        commands[image].append(f'dump "{name}" "{dest}"')
        jobs.append((row, dest, keys))
    for image, lines in sorted(commands.items()):
        command_file = output / (image + '.debugfs-cmds')
        command_file.write_text('\n'.join(lines) + '\n')
        result = subprocess.run(['debugfs', '-f', str(command_file), str(images[image])],
                                capture_output=True, check=True)
        (output / (image + '.debugfs.log')).write_bytes(result.stderr)
    hits = defaultdict(set)
    dsos = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for (row, _, _), (dso, names) in zip(jobs, pool.map(inspect_image, jobs)):
            dsos += dso
            for name in names:
                hits[name].add(Path(row['path']).name)
    return hits, dsos


def main():
    p = argparse.ArgumentParser()
    for name in ('d10', 'd11', 'rootfs', 'system-data', 'inventory', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    paths = {x['path'] for x in csv.DictReader((HERE / 'grpc-elf-census.csv').open())}
    inventory = list(csv.DictReader(a.inventory.open()))
    hashes = {x['path']: x['sha256'] for x in inventory}
    package = [a.d10 / 'baseline-extract' / name.lstrip('/') for name in sorted(paths)]
    if len(package) != 23 or any(sha(path) != hashes[name]
                                 for name, path in zip(sorted(paths), package)):
        raise ValueError('the 23 frozen Baseline ELF identities must match the image')
    baseline = a.d10 / 'baseline'
    build = baseline / SRC / 'cmake/build'
    providers = defaultdict(dict)
    tables = {}
    for path in package + [build / EXTRA]:
        tables[path] = symbols(path, '--dyn-syms')
        for name, kind in exports(tables[path]):
            providers[name].setdefault(path.name, set()).add(kind)

    types = {name: set().union(*libs.values()) for name, libs in providers.items()}
    data = {name for name, kinds in types.items()
            if kinds & DATA_KINDS or name.startswith(DATA_PREFIXES)}
    dup_data = {name for name in data if len(providers[name]) >= 2}
    outsider_rows = [r for r in inventory if r['type'] == '3' and r['path'] not in paths]
    external, dso_count = image_collisions(
        outsider_rows, {'rootfs.img': a.rootfs, 'system-data.img': a.system_data}, data, out)
    d11 = set((HERE / 'd11-allowlist.txt').read_text().splitlines())
    allow = d11 | dup_data | external.keys()
    duplicates_hidden = {x for x, libs in providers.items()
                         if len(libs) >= 2 and x not in allow and 'FUNC' in types[x]}

    if any(re.search(r'["\\\n]', x) for x in allow):
        raise ValueError('unsupported version map quoting')
    map_path = out / 'd13-allowlist.map'
    map_path.write_text('{\n  global:\n' + ''.join(f'    "{x}";\n' for x in sorted(allow))
                        + '  local: *;\n};\n')
    added = []
    for name in sorted(allow - d11):
        added.append(dict(symbol=name, kind='function-local static' if name.startswith('_ZZ') else
                          classify(name, types[name]), package_dsos=';'.join(sorted(providers[name])),
                          external_dsos=';'.join(sorted(external.get(name, ())))))
    write_csv(out / 'd13-added-names.csv', added)

    estimates = []
    for path in package:
        entries = [name for name, _ in exports(tables[path])]
        hidden = [name for name in entries if name not in allow]
        imports = {name.split('@', 1)[0] for _, _, _, idx, name in tables[path] if idx == 'UND'}
        estimates.append(dict(dso=path.name, hidden_entries=len(hidden), dynsym=16 * len(hidden),
                              gnu_hash=4 * len(hidden),
                              dynstr=sum(len(name.encode()) + 1 for name in set(hidden) - imports)))
    write_csv(out / 'd13-estimate.csv', estimates)
    totals = {key: sum(row[key] for row in estimates)
              for key in ('hidden_entries', 'dynsym', 'gnu_hash', 'dynstr')}

    replay = out / 'd11-replay'
    subprocess.run([sys.executable, '-B', str(HERE / 'd11_allowlist_preflight.py'),
                    '--trace', str(baseline / 'logs/execve.log'),
                    '--build-dir', str(build), '--package-root', str(a.d10 / 'baseline-extract'),
                    '--consumer-root', str(a.d11 / 'consumers'),
                    '--preflight', str(HERE), '--output', str(replay)],
                   capture_output=True, check=True)
    tested = set((replay / 'd11-allowlist.txt').read_text().splitlines())
    on_disk = set(re.findall(r'^    "([^"]+)";$', map_path.read_text(), re.M))
    if tested != d11 or not tested <= on_disk:
        raise ValueError('saved 82 checks do not cover a subset of the new map')
    checks = list(csv.DictReader((replay / 'd11-preflight.csv').open()))
    for scope, target, required in [
        ('duplicate_nonfunction_exports', 'Multiply defined non-function names', dup_data),
        ('external_nonfunction_exports', 'Non-function names also defined by image DSOs', set(external)),
    ]:
        missing = required - on_disk
        checks.append(dict(scope=scope, id=str(len(checks) + 1), target=target,
                           artifact_present=True, package_imports=len(required),
                           missing=len(missing), status='FAIL' if missing else 'PASS'))
    write_csv(out / 'd13-preflight.csv', checks, list(checks[0]))
    summary = dict(allowlist=len(allow), added_names=len(added),
                   added_by_type=dict(Counter(x['kind'] for x in added)),
                   package_duplicate_data_names=len(dup_data), external_collision_names=len(external),
                   new_package_duplicate_names=len(dup_data - d11),
                   new_external_collision_names=len(external.keys() - d11),
                   added_overlap=len((dup_data & external.keys()) - d11),
                   image_et_dyn_scanned=len(outsider_rows), image_external_dsos=dso_count,
                   hidden_multiply_defined_function_names=len(duplicates_hidden),
                   totals=totals, estimate_bytes=totals['dynsym'] + totals['gnu_hash'] + totals['dynstr'],
                   hidden_gate=23102, map_sha256=sha(map_path),
                   checks=len(checks), pass_rows=sum(row['status'] == 'PASS' for row in checks))
    (out / 'd13-preflight-summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary['pass_rows'] == summary['checks'] == 84 and totals['hidden_entries'] >= 23102 else 1


if __name__ == '__main__':
    sys.exit(main())
