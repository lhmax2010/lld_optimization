#!/usr/bin/env python3
"""Join U-1 evidence, reconcile K-1 buckets and calculate coverage."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEBUG = runpy.run_path(str(HERE / 'u1-debug.py'))
LOGS = runpy.run_path(str(HERE / 'u1-logs.py'))
INPUT = DEBUG['INPUT']
ELF = DEBUG['Elf']
OWN = 'ours-LLD-22.1.8'
UNKNOWN = 'still-unknown'
CLASSES = (OWN, 'GNU-ld', 'prebuilt-blob', 'other-LLD', UNKNOWN)
RULES = json.loads((HERE / 'u1-log-rules.json').read_text())
G4 = ROOT / 'experiments/dynsym_rollout_g4_2026_12_17'


def sums(rows):
    return dict(elfs=len(rows), elf_bytes=sum(int(r['elf_bytes']) for r in rows),
                relr_bytes=sum(int(r['relr_potential_bytes']) for r in rows))


def pack_totals(rows, limit=None):
    groups = defaultdict(list)
    for row in rows:
        groups[row['source_package']].append(row)
    ranked = sorted((dict(source_package=pkg, **sums(items)) for pkg, items in groups.items()),
                    key=lambda x: (-x['relr_bytes'], x['source_package']))
    return ranked if limit is None else ranked[:limit]


def result(tag, version='', method='', lines=(), reason='', source=''):
    return dict(u1_class=tag, u1_version=version, method=method, evidence_lines=','.join(map(str, lines)),
                reason_u1=reason, prebuilt_source=source)


def guard_properties(partitions, rows):
    wanted = defaultdict(dict)
    for row in rows:
        wanted[row['partition']][row['path']] = row
    found = {}
    for partition, paths in wanted.items():
        image = DEBUG['Ext4'](partitions / f'{partition}.img')
        for path, inode in image.walk():
            if path not in paths:
                continue
            data = image.read(inode)
            assert hashlib.sha256(data).hexdigest() == paths[path]['sha256']
            elf = ELF(data)
            flags = defaultdict(list)
            if elf.sections.get('.dynamic', (0, 8))[1] != 8:
                for tag, val in struct.iter_unpack(elf.order + ('iI' if elf.bits == 32 else 'qQ'),
                                                   elf.section_data('.dynamic')):
                    flags[tag].append(val)
            found[path] = dict(little=elf.endian == 'little', build_id=elf.build_id(),
                               textrel=(22 in flags or any(v & 4 for v in flags[30])))
    assert sum(map(len, wanted.values())) == len(found)
    return found


def guard_status(row, facts, private, log):
    if row['u1_class'] != OWN:
        return 'OUTSIDE_CONFIRMED_LLD'
    path = row['path']
    if (row['type'] != 'DSO' or row['arch'] != '40' or row['bits'] != '32' or
            not private[path]['little'] or facts[path]['pie']):
        return 'EXCLUDED_NOT_ARM32LE_SHARED'
    if 'libc.so.6' not in facts[path]['needed'] or facts[path]['special'] or private[path]['textrel']:
        return 'EXCLUDED_LIBC_OR_DYNAMIC_MODE'
    overrides = re.compile(r'nopack-relative-relocs|(?:^|[,\s])--(?:no-dynamic-linker|dynamic-linker|'
                           r'pack-dyn-relocs|script|default-script|emit-relocs|section-start)\b|'
                           r'(?:^|\s)-(?:T\S+|r|n|N)(?:\s|$)')
    by_name = log.get('highlights', {}).get(row['source_package'], {}).get('final', {})
    possible = {PurePosixPath(path).name, LOGS['LOGS']['normalize_dso'](PurePosixPath(path).name)}
    if any(overrides.search(x['command']) for name in possible for x in by_name.get(name, ())):
        return 'EXCLUDED_LOGGED_OPTION'
    return 'STATIC_CANDIDATE'


def assign(row, dbg, rec, highlights, logfile, scoped_g4, private):
    path, pkg = row['path'], row['source_package']
    tag, ver = LOGS['marker'](dbg.get('linker_string', ''))
    if tag:
        return result(tag, ver, 'debuginfo-' + dbg['debug_match_method'])
    tag, ver = rec.get('tag'), rec.get('version')
    if tag == 'LLD' and ver:
        return result(OWN if ver == '22.1.8' else 'other-LLD', ver, rec['method'], rec['references'])
    if tag in ('GNU-ld', 'gold'):
        return result('GNU-ld', ver, rec['method'], rec['references'])
    if path in RULES['targets']:
        tag, ver, nums, note = RULES['targets'][path]
        if tag == 'prebuilt-blob':
            return result(tag, ver, 'source-tree-copy', nums, source=note)
        return result(tag, ver, 'target-link+toolchain-selection', nums, note)
    if pkg == 'nnfw' and row['sha256'] in scoped_g4:
        basename = PurePosixPath(path).name
        numbers = [n for n, target, _ in highlights.get('quiet', []) if target == basename]
        if len(numbers) == 1 and scoped_g4[row['sha256']] == basename:
            return result(OWN, '22.1.8', 'public-target-log+exact-SHA-G4-execve', [311, *numbers],
                          'Same SHA as published RPM and G-4 baseline target confirmed by ld.lld execve')
    if pkg in RULES['install_only']:
        archive, refs = RULES['install_only'][pkg]
        target = re.compile(r'-- Installing: \S*/BUILDROOT/[^/ ]+' +
                            re.escape(path).replace('/', '/+') + r'\s*$')
        numbers = [n for n, line in logfile if target.search(line)]
        if len(numbers) == 1:
            return result('prebuilt-blob', method='source-archive+install-only-build',
                          lines=[*refs, *numbers], reason='Archive member subdirectory not logged',
                          source=archive + ' (member basename ' + PurePosixPath(path).name + ')')
    if pkg == 'tizen-debug':
        original = '/usr/lib/' + PurePosixPath(path).name.removesuffix('.debug')
        if private[path]['build_id'] and private[path]['build_id'] == private[original]['build_id']:
            number = 205 if path.endswith('libc.so.6.debug') else 207
            return result('GNU-ld', method='glibc-build-id+debug-repack-log', lines=[number],
                          reason='eu-elfcompress copy of GNU-linked glibc debuginfo, no new link')
    refs = rec.get('final_lines', []) + rec.get('config_lines', [])
    if pkg in ('tts', 'stt', 'voice-control'):
        refs += [{'tts': 980, 'stt': 866, 'voice-control': 919}[pkg]]
        reason = 'Install line and spec file list only, source member and final linker unproven'
    elif pkg == 'e2fsprogs':
        reason = 'No matching debug identity; configure probes /usr/bin/ld but Clang final driver does not prove backend'
    elif pkg in ('yaca', 'openblas'):
        reason = 'GCC final driver visible, no target-specific linker identity'
        if pkg == 'openblas':
            refs += [30470 if 'openmp' in path else 45928]
    elif pkg in ('toybox', 'pkg-config', 'libjpeg-turbo'):
        reason = 'Build or target line visible, no proven final linker'
        if pkg in ('toybox', 'pkg-config'):
            refs += [412, 484] if pkg == 'toybox' else [1102, 1634]
    else:
        reason = 'No verified linker marker or target-level linker evidence'
    return result(UNKNOWN, lines=sorted(set(refs)), reason=reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('k1_local', 'k1_scratch', 'debug', 'logs', 'specs', 'local', 'publish'):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    rows = LOGS['read_rows'](a.k1_local / 'elf-evidence.csv')
    todo = [x for x in rows if x['linker_class'] == 'unknown']
    reason_unknown = [x for x in rows if x['reason'] == 'unknown']
    dbg = json.loads(a.debug.read_text())
    log = json.loads(a.logs.read_text())
    specs = json.loads(a.specs.read_text())
    with gzip.open(a.k1_scratch / 'elf-facts.json.gz', 'rt') as stream:
        facts = json.load(stream)
    libc = facts['/usr/lib/libc.so.6']
    assert libc['soname'] == 'libc.so.6' and 'ld-linux.so.3' in libc['needed']
    assert ['GLIBC_ABI_DT_RELR', 'GLIBC_ABI_DT_RELR'] in libc['exports']
    glibc = [x for x in rows if x['path'] in ('/usr/lib/libc.so.6', '/usr/lib/ld-linux.so.3')]
    assert len(glibc) == 2 and all(x['linker_class'] == 'GNU-ld' for x in glibc)
    private = guard_properties(a.k1_scratch / 'partitions', todo + glibc)
    g4 = json.loads((G4 / 'baseline-summary.json').read_text())
    g4_inputs = {r['published_sha256']: PurePosixPath(r['elf']).name
                 for r in LOGS['read_rows'](G4 / 'baseline-elf-admission.csv')
                 if r['identical'] == 'True' and r['published_sha256'] == r['baseline_sha256']
                 and g4['final_lld_targets'].get(PurePosixPath(r['elf']).name) == 1}
    sha_by_url = {r['url']: r.get('sha256', r.get('metadata_sha256', '')) for r in dbg['rpm_receipts']}
    log_index = {(r['repository'], r['source_package']): r
                 for r in LOGS['read_rows'](a.k1_local / 'log-inputs.csv')}
    trace = runpy.run_path(str(a.k1_local.parent.parent / 'scripts/trace-linkers.py'))
    local_logs = {}
    classified = []
    specs_by_name = {r['name']: r for r in specs['specs'] if r['status'] == 'CHECKED'}
    for row in todo:
        pkg, path = row['source_package'], row['path']
        if pkg in RULES['install_only'] and pkg not in local_logs:
            entry = log_index[row['repository'], pkg]
            lp = a.k1_scratch / 'logs' / row['repository'] / 'armv7l' / (entry['log_name'] + '.txt.gz')
            local_logs[pkg] = list(trace['read_log'](lp))
        ident = dbg['elfs'][path]
        rec = log['evidence'].get(path, {})
        evidence = assign(row, ident, rec, log['highlights'].get(pkg, {}),
                          local_logs.get(pkg, ()), g4_inputs, private)
        spec = specs_by_name.get(pkg, {})
        evidence.update(spec_url=spec.get('url', ''), spec_sha256=spec.get('sha256', ''),
                        spec_ref='; '.join(f'{x["member"]}:{x["line"]}' for x in spec.get('lines', ())
                                           if any(t in x['text'] for t in
                                                  ('Source0:', '%make_install', PurePosixPath(path).name))))
        merged = row | ident | evidence
        merged.update(log_sha256=rec.get('log_sha256', ''),
                      debug_candidates=';'.join(ident['debug_candidates']),
                      debug_candidate_sha256=';'.join(sha_by_url.get(u, '') for u in ident['debug_candidates']))
        merged['guarded_relr'] = guard_status(merged, facts, private, log)
        classified.append(merged)
    assert len(todo) == len(classified) == 339 and len(rows) == 2838
    assert set(dbg['elfs']) == {r['path'] for r in classified}
    a.local.mkdir(parents=True, exist_ok=True)
    a.publish.mkdir(parents=True, exist_ok=True)
    fields = sorted({name for r in classified for name in r})
    INPUT['save_csv'](a.local / 'elf-evidence.csv', classified, fields)
    classification = [dict(linker_class=c, **sums([r for r in classified if r['u1_class'] == c]))
                      for c in CLASSES]
    assert sum(g['elfs'] for g in classification) == 339
    own_old = [r for r in rows if r['linker_class'] == 'LLD-22.1.8']
    own_new = own_old + [r for r in classified if r['u1_class'] == OWN]
    image_bytes = sum(int(row['elf_bytes']) for row in rows)
    def coverage(group):
        total = sum(int(row['elf_bytes']) for row in group)
        return dict(elfs=len(group), elf_bytes=total, count_pct=100 * len(group) / len(rows),
                    byte_pct=100 * total / image_bytes)
    repl = {r['path']: r['u1_class'] for r in classified}
    translation = {OWN: 'LLD-22.1.8', 'GNU-ld': 'GNU-ld', 'prebuilt-blob': 'prebuilt',
                   'other-LLD': 'LLD-other', UNKNOWN: 'unknown'}
    matrix = []
    for category in ('LLD-22.1.8', 'LLD-other', 'GNU-ld', 'gold', 'other-writer', 'prebuilt', 'unknown'):
        old = [r for r in rows if r['linker_class'] == category]
        new = [r for r in rows
               if translation.get(repl.get(r['path']), r['linker_class']) == category]
        for phase, cohort in (('K-1', old), ('U-1', new)):
            matrix.append(dict(phase=phase, linker_class=category, **coverage(cohort)))
    assert sum(r['elfs'] for r in matrix if r['phase'] == 'U-1') == len(rows)
    groups = {}
    buckets = {
        'own_linker': [r for r in classified if r['u1_class'] == OWN],
        'guard_static_candidate': [r for r in classified if r['guarded_relr'] == 'STATIC_CANDIDATE'],
        'own_linker_guard_excluded': [r for r in classified if r['u1_class'] == OWN
                                     and r['guarded_relr'] != 'STATIC_CANDIDATE'],
        'proven_other_owner': [r for r in classified if r['u1_class'] not in (OWN, UNKNOWN)],
        'still_unknown': [r for r in classified if r['u1_class'] == UNKNOWN],
        'outside_guard_upper_bound': [r for r in classified if r['guarded_relr'] != 'STATIC_CANDIDATE'],
    }
    for name, cohort in buckets.items():
        groups[name] = dict(**sums(cohort), packages=pack_totals(cohort))
    staged_total = sums(classified)
    assert staged_total['relr_bytes'] == sum(int(r['eligible_relative_bytes']) - int(r['relr_encoded_bytes'])
                                             for r in todo)
    assert staged_total['relr_bytes'] == groups['guard_static_candidate']['relr_bytes'] + groups['outside_guard_upper_bound']['relr_bytes']
    link_paths, reason_paths = ({r['path'] for r in group} for group in (todo, reason_unknown))
    reconciliation = dict(
        linker_unknown=sums(todo), reason_unknown=sums(reason_unknown),
        linker_only=pack_totals([r for r in todo if r['path'] not in reason_paths]),
        reason_only=pack_totals([r for r in reason_unknown if r['path'] not in link_paths]))
    summary = dict(status='PARTIAL' if buckets['still_unknown'] else 'PASS', total=dict(elfs=len(rows), elf_bytes=image_bytes),
                   coverage=dict(k1=coverage(own_old), u1=coverage(own_new)),
                   unknown_scope=staged_total | {'source_packages': len({r['source_package'] for r in todo})},
                   classification=classification,
                   reconciliation=reconciliation, relr=groups,
                   unknown_reasons=dict(Counter(r['reason_u1'] for r in buckets['still_unknown'])),
                   unknown_packages=pack_totals(buckets['still_unknown']),
                   methods=Counter(r['method'] or UNKNOWN for r in classified),
                   debug_status=Counter(r['debug_status'] for r in classified),
                   debug_match_methods=Counter(r.get('debug_match_method', 'UNMATCHED') for r in classified),
                   guards=Counter(r['guarded_relr'] for r in classified))
    INPUT['save_csv'](a.publish / 'u1-coverage.csv', matrix)
    INPUT['save_csv'](a.publish / 'u1-classes.csv', classification)
    INPUT['save_json'](a.publish / 'u1-summary.json', summary)
    INPUT['save_json'](a.publish / 'u1-inputs.json', dict(k1_elf_evidence_sha256=dbg['k1_sha256'],
                       metadata=dbg['metadata'] | specs['metadata'] | log['fetched_metadata'],
                       debuginfo=dbg['rpm_receipts'], source_logs=log['log_receipts'],
                       source_rpms=[{k: r[k] for k in ('name', 'url', 'sha256', 'bytes', 'status')}
                                    for r in specs['specs']]))
    print(json.dumps({k: summary[k] for k in
                      ('status', 'classification', 'coverage', 'methods', 'guards', 'reconciliation')}, indent=2))


if __name__ == '__main__':
    main()
