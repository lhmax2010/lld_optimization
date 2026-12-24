#!/usr/bin/env python3
"""Produce K-1 per-ELF evidence and package/coverage/gap summaries."""
import argparse
from collections import Counter, defaultdict, deque
import csv
import gzip
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
inputs = runpy.run_path(str(HERE / 'k1-inputs.py'))
logs_code = runpy.run_path(str(HERE / 'k1-logs.py'))
save_csv, save_json = inputs['save_csv'], inputs['save_json']
CLASSES = ('LLD-22.1.8', 'LLD-other', 'GNU-ld', 'gold', 'other-writer', 'prebuilt', 'unknown')
REASONS = ('intentional-toolchain', 'pinned-other-linker', 'prebuilt', 'vendor-toolchain', 'unknown')
GAPS = ('p_align', 'no_direct_import', 'sysv_hash', 'no_relro', 'no_gc_sections',
        'no_function_sections', 'no_data_sections', 'ldflags_override')
GAP_AMOUNTS = ('alignment_bytes', 'sysv_hash_bytes', 'relr_potential_bytes')
ELF_BOOLS = ('relro', 'gnu_hash', 'has_relr')
ELF_NUMS = ('elf_bytes', 'arch', 'bits', 'max_align', 'sysv_hash_bytes', 'alignment_bytes',
            'relative_bytes', 'eligible_relative_bytes', 'relr_encoded_bytes',
            'relative_entries', 'relr_entries')
HISTORY_TYPES = {'LLD_22.1.8_PROVENANCE_UNVERIFIED': 'LLD-22.1.8', 'LLD_OTHER': 'LLD-other',
                 'GNU_LD_BFD': 'GNU-ld', 'GNU_GOLD': 'gold', 'GOLD': 'gold',
                 'OTHER': 'other-writer', 'GO_LINKER': 'other-writer'}


def read_rows(file, delimiter=','):
    with file.open(newline='') as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def historical(image_tools, sha_set):
    result = defaultdict(list)
    aliases = []
    for row in read_rows(image_tools/'TARGET-LINKER-EVIDENCE.tsv', '\t'):
        if row['arch'] != 'armv7l' or row['elf_sha256'] not in sha_set:
            continue
        if row['status'].startswith('CONFIRMED') and row['actual_linker'] in HISTORY_TYPES:
            result[row['elf_sha256']].append(dict(row, source='TARGET-LINKER-EVIDENCE.tsv'))
        elif row['status'] == 'PREBUILT_ORIGINAL_LINKER_UNKNOWN':
            result[row['elf_sha256']].append(dict(row, source='TARGET-LINKER-EVIDENCE.tsv',
                                                  actual_linker='PREBUILT'))
    for row in read_rows(image_tools/'TARGET-IMAGE-ALIASES.tsv', '\t'):
        if row['profile'] == 'tizen-headed-armv7l':
            aliases.append(row)
        if (row['arch'] == 'armv7l' and row['image_sha256'] in sha_set
                and row['status'] == 'IMAGE_ONLY_DIRECT_MARKER'
                and row['actual_linker'] in HISTORY_TYPES):
            result[row['image_sha256']].append(dict(row, source='TARGET-IMAGE-ALIASES.tsv',
                                                   linker_evidence_kind=row['status']))
    return result, aliases


def prior_identity(rows):
    picks = []
    for row in rows:
        tag = HISTORY_TYPES.get(row['actual_linker'])
        if row['actual_linker'] == 'PREBUILT':
            tag = 'prebuilt'
        if tag:
            version = row['linker_version']
            if version in ('UNKNOWN', '-'):
                version = ''
            picks.append((tag, version, row['source'] + ': ' + row['linker_evidence_ref'],
                          row['linker_evidence_kind']))
    if not picks or len({pick[0] for pick in picks}) != 1:
        return None
    return max(picks, key=lambda item: ('MARKER' in item[3], bool(item[1]), 'CRC' in item[3]))


def layout(row):
    if row['version_parent'] == 'yes':
        return 'vd_cnt > 1, excludes LLD 22.1.8'
    if row['load_flags'] in ('R,RX,RW,RW', 'R,RX,RW') and int(row['relro_delta'] or '0') > 0:
        return 'LLD-like PT_LOAD and PT_GNU_RELRO'
    if row['load_flags'] == 'RX,RW' and row['relro_delta'] == '0':
        return 'BFD-like PT_LOAD and PT_GNU_RELRO'
    return ''


def label(row, facts, log, url, prior, trace):
    marker = row['marker']
    marker_ref = row['marker_evidence']
    physical = logs_code['kind_of'](marker) if marker not in {'unknown', 'conflicting'} else ''
    if physical:
        version = logs_code['version_of'](marker_ref)
        if physical == 'LLD':
            physical = ('LLD-22.1.8' if version == '22.1.8' and 'chromium.googlesource' not in marker_ref
                        else 'LLD-other' if version else 'unknown')
        return physical, version, marker_ref, 'shipped-marker'
    elif marker == 'conflicting':
        return 'unknown', '', marker_ref, 'conflicting-markers'
    if '.note.go.buildid' in marker_ref:
        # A Go build ID is insufficient to distinguish internal vs external linking.
        row['go_buildid'] = True
    known = prior_identity(prior)
    if known and known[3] in ('DIRECT_DEBUG_OR_SHIPPED_LLD_MARKER', 'DIRECT_GO_NOTE',
                               'IMAGE_ONLY_DIRECT_MARKER', 'CANARY_debuglink_path_crc'):
        if known[0] != 'other-writer' or not row.get('go_buildid'):
            return known[0], known[1], known[2], 'retained-exact-SHA:' + known[3]
    if log:
        tag, version, location, method = logs_code['identify'](row, log, trace, url)
        if tag == 'LLD':
            if known and known[0].startswith('LLD'):
                version = version or known[1]
                location += '; ' + known[2]
            if version == '22.1.8':
                return 'LLD-22.1.8', version, location, method
            if version:
                return 'LLD-other', version, location, method
            return 'unknown', '', location, method + ':LLD-version-unproven'
        if tag:
            return tag, version, location, method
    if known and (known[0] != 'other-writer' or not row.get('go_buildid')):
        return known[0], known[1], known[2], 'retained-exact-SHA:' + known[3]
    if ('homescreen' in row['source_package'] and '/usr/apps/org.tizen.homescreen/' in row['path']
            and 'overlay member' in row['owner_basis'] and log and log['prebuilt']):
        return 'prebuilt', '', logs_code['ref'](url, log['prebuilt'][0][0]), 'published-TPK+build-log'
    return 'unknown', '', '', 'unresolved'


def reason(row, log, url):
    form, pkg = row['linker_class'], row['source_package']
    reference = row['linker_ref']
    if form == 'LLD-22.1.8':
        return '', ''
    # Source package name alone does not establish the different toolchain.
    if pkg in {'glibc', 'gcc', 'binutils'} and reference and form in {'GNU-ld', 'gold', 'other-writer'}:
        selector = logs_code['ref'](url, log['setup'][0][0]) if log and log['setup'] else ''
        return 'intentional-toolchain', '; '.join(x for x in (selector, reference) if x)
    if form == 'LLD-other' and ('chromium' in pkg.lower() or log and log['vendor']):
        selector = logs_code['ref'](url, log['vendor'][0][0]) if log and log['vendor'] else ''
        if not selector and log and log['gn_lld']:
            selector = logs_code['ref'](url, log['gn_lld'])
        return 'vendor-toolchain', '; '.join(x for x in (selector, reference) if x)
    if form == 'prebuilt':
        return 'prebuilt', reference
    if pkg in {'glibc', 'gcc', 'binutils'} and log and log['setup']:
        # Package configuration is documented even if its file writer is unresolved.
        return 'intentional-toolchain', logs_code['ref'](url, log['setup'][0][0])
    if form in {'GNU-ld', 'gold', 'other-writer'} and log:
        if any(entry['linker'] == form for entry in logs_code['final_for'](row, log)):
            return 'pinned-other-linker', reference
        if 'final-command+configure' == row['linker_method']:
            return 'pinned-other-linker', reference
    if log:
        finals = logs_code['final_for'](row, log)
        if finals:
            reference = reference or logs_code['ref'](url, finals[-1]['line'])
        elif PurePosixPath(row['path']).name in log['gn_links'] and log['gn_lld']:
            reference = '; '.join(logs_code['ref'](url, number) for number in
                                  (log['gn_lld'], log['gn_links'][PurePosixPath(row['path']).name]))
        elif log['setup']:
            reference = reference or logs_code['ref'](url, log['setup'][0][0])
    return 'unknown', reference or url


def dependency_probe(rows, facts):
    by_name = defaultdict(list)
    index = {row['path']: row for row in rows}
    exports = {}
    for path, fact in facts.items():
        row = index[path]
        if row['type'] != 'DSO' and not fact['soname']:
            continue
        by_sym = defaultdict(set)
        for name, version in fact['exports']:
            by_sym[name].add(version)
        exports[path] = by_sym
        names = {PurePosixPath(a).name for a in fact['aliases']}
        if fact['soname']:
            names.add(fact['soname'])
        for name in names:
            by_name[row['arch'], row['bits'], name].append(path)

    def provider(row, needed):
        paths = by_name[row['arch'], row['bits'], PurePosixPath(needed).name]
        if '/' in needed:
            paths = [p for p in paths if needed in facts[p]['aliases']]
        unique = {index[p]['sha256']: p for p in paths}
        if len(unique) == 1:
            return next(iter(unique.values())), ''
        return '', 'AMBIGUOUS' if unique else 'NOT_FOUND'

    closures = {}

    def closure(path):
        if path not in closures:
            todo = deque(facts[path]['needed'])
            seen, result, open_edges = set(), set(), False
            while todo:
                name = todo.popleft()
                if name in seen:
                    continue
                seen.add(name)
                p, err = provider(index[path], name)
                if err:
                    open_edges = True
                elif p not in result:
                    result.add(p)
                    todo.extend(facts[p]['needed'])
            closures[path] = result, open_edges
        return closures[path]

    def count(path, imports):
        table = exports[path]
        return sum(bool(table.get(name)) and (not ver or ver in table[name])
                   for name, ver, _ in imports)

    for row in rows:
        if row['linker_class'] != 'LLD-22.1.8' or row['type'] not in {'DSO', 'executable'}:
            continue
        path = row['path']
        fact = facts[path]
        for name in fact['needed']:
            p, err = provider(row, name)
            record = dict(path=path, needed=name, provider=p, status=err, direct_symbol_matches=0,
                          matching_version_needs=0, closure_symbol_matches=0,
                          provider_initializers='', closure_open='')
            if p:
                direct = count(p, fact['imports'])
                version_requires = sum(verfile == name for _, _, verfile in fact['imports'])
                closure_paths, open_edges = closure(p)
                closure_uses = sum(count(other, fact['imports']) for other in closure_paths if other != p)
                record.update(status='DIRECT_IMPORT' if direct or version_requires else 'NO_DIRECT_IMPORT',
                              direct_symbol_matches=direct, matching_version_needs=version_requires,
                              closure_symbol_matches=closure_uses, provider_initializers=facts[p]['init'],
                              closure_open=open_edges or facts[p]['special'])
            yield record


def log_index(work, local, trace, rows):
    wanted = defaultdict(set)
    for row in rows:
        name = PurePosixPath(row['path']).name
        wanted[row['repository'], row['source_package']].update((name, logs_code['normalize_dso'](name)))
    found = {}
    receipts = read_rows(local/'log-inputs.csv')
    for record in receipts:
        repository, package = record['repository'], record['source_package']
        if record['status'] != 'PASS':
            continue
        path = work/'logs'/repository/'armv7l'/(record['log_name']+'.txt.gz')
        result = logs_code['parse'](path, trace, wanted[repository, package])
        found[repository, package] = result, record['url']
    return found, receipts


def flags_for(row, log, url):
    proof = {}
    if not log:
        return proof
    finals = logs_code['final_for'](row, log)
    checked = [entry for entry in finals if entry['complete']]
    row['logged_final_commands'] = len(checked)
    missing_gc = False
    if checked:
        if all(not entry['gc_sections'] for entry in checked):
            missing_gc = True
            proof['no_gc_sections'] = logs_code['ref'](url, checked[-1]['line'])
    override = next((event for event in log['override'] if '+ export LDFLAGS=' in event[1]), None)
    if override and (not checked or missing_gc):
        proof['ldflags_override'] = logs_code['ref'](url, override[0])
    elif missing_gc and log['override']:
        # An assignment in a configure subprocess does not prove an override.
        # Require an observed full default assignment followed by a dropped one.
        previous = log['initial_ldflags']
        later = next((event for event in log['override'] if previous and event[0] > previous), None)
        if later:
            proof['ldflags_override'] = logs_code['ref'](url, later[0])
    compiles = log['compiles']
    for section in ('function_sections', 'data_sections'):
        if compiles.missing[section]:
            proof['no_' + section] = logs_code['ref'](url, compiles.refs[section][0])
    return proof


def compared_scope(aliases, rows):
    root = [r for r in aliases if r['partition'] in ('rootfs','system-data')
            and '!/' not in r['image_path']]
    canonical = {(r['partition'], r['canonical_image_path']): r for r in root}
    old_shas = {r['image_sha256'] for r in root}
    return dict(img1209_counts=dict(total=3200, lld_22_1_8=2637, bfd=304, unknown=243,
                                     residual_other=16),
                saved_partitions=dict(Counter(r['partition'] for r in aliases)),
                saved_root_system_canonical=len(canonical),
                saved_root_system_by_linker=dict(Counter(r['actual_linker'] for r in canonical.values())),
                same_elf_sha_in_old_root_system=sum(row['sha256'] in old_shas for row in rows))


def one_line(row):
    gaps = row['gaps'].split('|')
    if row['intentional_non_lld_count']:
        return 'toolchain owner review'
    if row['vendor_non_lld_count'] or row['prebuilt_non_lld_count']:
        return 'producer toolchain or payload owner review'
    if 'ldflags_override' in gaps:
        return 'append package LDFLAGS to distro LDFLAGS in spec'
    if 'p_align' in gaps:
        return 'append -Wl,-z,max-page-size=4096 to the affected link in spec'
    if 'sysv_hash' in gaps:
        return 'select -Wl,--hash-style=gnu for the affected link in spec'
    if 'no_gc_sections' in gaps:
        return 'restore -Wl,--gc-sections on the affected final links (retain rules audit)'
    if 'no_direct_import' in gaps:
        return 'test targeted --as-needed after constructor and closure review'
    if row['relr_potential_bytes']:
        return 'identify final linker, then review opt-in RELR for the affected package'
    if 'no_function_sections' in gaps or 'no_data_sections' in gaps:
        return 'restore -ffunction-sections/-fdata-sections on target C/C++ compilation'
    if 'no_relro' in gaps:
        return 'owner to verify -Wl,-z,relro on the affected final links'
    return 'recover final-link evidence'


def group_reports(rows, edges):
    totals = []
    reason_rows = []
    gap_rows = []
    for value in CLASSES:
        cohort = [r for r in rows if r['linker_class'] == value]
        totals.append(dict(linker_class=value, elfs=len(cohort),
                           elf_bytes=sum(r['elf_bytes'] for r in cohort),
                           share_pct=round(100*len(cohort)/len(rows), 4),
                           versions=';'.join(f'{k or "UNKNOWN"}:{v}' for k, v in sorted(
                               Counter(r['linker_version'] for r in cohort).items()))))
    for value in REASONS:
        cohort = [r for r in rows if r['reason'] == value]
        reason_rows.append(dict(reason=value, elfs=len(cohort),
                                packages=len({r['source_package'] for r in cohort if r['source_package']}),
                                elf_bytes=sum(r['elf_bytes'] for r in cohort),
                                relative_bytes=sum(r['relative_bytes'] for r in cohort),
                                eligible_relative_bytes=sum(r['eligible_relative_bytes'] for r in cohort),
                                relr_encoded_bytes=sum(r['relr_encoded_bytes'] for r in cohort),
                                relr_potential_bytes=sum(r['relr_potential_bytes'] for r in cohort),
                                icf_potential='NOT_TESTED'))
    for value in GAPS:
        cohort = [r for r in rows if value in r['gaps']]
        gap_rows.append(dict(gap=value, elfs=len(cohort),
                             packages=len({r['source_package'] for r in cohort if r['source_package']}),
                             affected_elf_bytes=sum(r['elf_bytes'] for r in cohort),
                             static_bytes=sum(r['alignment_bytes'] for r in cohort) if value == 'p_align'
                             else sum(r['sysv_hash_bytes'] for r in cohort) if value == 'sysv_hash' else '',
                             static_qualifier=('zero-gap geometry' if value == 'p_align'
                                               else 'gross table bytes' if value == 'sysv_hash' else 'NOT_TESTED'),
                             direct_edges=sum(r['no_direct_import_edges'] for r in cohort) if value == 'no_direct_import' else ''))
    return totals, reason_rows, gap_rows


def package_reports(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row['source_package'] or 'UNKNOWN_OWNER'].append(row)
    result = []
    for package, cohort in sorted(groups.items()):
        affected = [r for r in cohort if r['gaps'] or r['linker_class'] != 'LLD-22.1.8']
        counts = Counter(r['reason'] for r in affected)
        if not affected:
            continue
        row = dict(source_package=package, affected_elfs=len(affected),
                   elf_bytes=sum(r['elf_bytes'] for r in affected),
                   gaps='|'.join(gap for gap in GAPS if any(gap in r['gaps'] for r in affected)),
                   non_our_lld=sum(bool(r['reason']) for r in affected),
                   intentional_non_lld_count=counts['intentional-toolchain'],
                   vendor_non_lld_count=counts['vendor-toolchain'],
                   prebuilt_non_lld_count=counts['prebuilt'],
                   pinned_non_lld_count=counts['pinned-other-linker'],
                   unknown_non_lld_count=counts['unknown'],
                   alignment_bytes=sum(r['alignment_bytes'] for r in affected if 'p_align' in r['gaps']),
                   sysv_hash_bytes=sum(r['sysv_hash_bytes'] for r in affected if 'sysv_hash' in r['gaps']),
                   dual_hash_bytes=sum(r['sysv_hash_bytes'] for r in affected if 'sysv_hash' in r['gaps'] and r['gnu_hash']),
                   relr_potential_bytes=sum(r['relr_potential_bytes'] for r in affected),
                   no_direct_import_edges=sum(r['no_direct_import_edges'] for r in affected))
        row['static_bytes'] = sum(row[key] for key in GAP_AMOUNTS)
        row['possible_change'] = one_line(row)
        row['owner'] = '|'.join(sorted({r['vcs'].split('#')[0] for r in affected if r['vcs']})) or 'UNKNOWN'
        row['confidence'] = ('static-upper-bound' if row['static_bytes'] else
                             'observed-no-byte-estimate' if row['gaps'] else 'unresolved-action')
        result.append(row)
    return sorted(result, key=lambda r: (-r['static_bytes'], -r['elf_bytes'], r['source_package']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('work', 'local', 'output', 'image-tools'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    args = parser.parse_args()
    output, local, work = args.output, args.local, args.work.resolve()
    output.mkdir(parents=True, exist_ok=True)
    rows = read_rows(local/'elf-index.csv')
    for r in rows:
        for key in ELF_BOOLS:
            r[key] = r[key] == 'True'
        for key in ELF_NUMS:
            r[key] = int(r[key])
    with gzip.open(work/'elf-facts.json.gz', 'rt') as stream:
        facts = json.load(stream)
    trace = runpy.run_path(str(args.image_tools / 'scripts/trace-linkers.py'))
    prior, aliases = historical(args.image_tools, {r['sha256'] for r in rows})
    logs, receipts = log_index(work, local, trace, rows)
    package_log_details = []
    for (repo, package), (log, url) in logs.items():
        c = log['compiles']
        package_log_details.append(dict(repository=repo, package=package, url=url,
                                        target_compile_lines=c.total, unresolved=c.incomplete,
                                        compile_flags_missing=c.missing, compile_flag_refs=c.refs,
                                        possible_overrides=log['override']))
    for r in rows:
        path = r['path']
        if r['type'] == 'executable' and facts[path]['soname'] and not facts[path]['pie']:
            r['type'] = 'DSO'
        log, url = logs.get((r['repository'], r['source_package']), (None, ''))
        tag, version, evidence, method = label(r, facts[path], log, url, prior[r['sha256']], trace)
        r.update(linker_class=tag, linker_version=version, linker_ref=evidence,
                 linker_method=method, fingerprint=layout(r), log_url=url,
                 logged_final_commands=0, go_buildid=r.get('go_buildid', False))
        why, reason_ref = reason(r, log, url)
        potential = r['eligible_relative_bytes'] - r['relr_encoded_bytes'] if why else 0
        r.update(reason=why, reason_ref=reason_ref, relr_potential_bytes=potential,
                 no_direct_import_edges=0)
        r['gaps'] = {}
        if tag == 'LLD-22.1.8' and r['type'] in {'DSO', 'executable'}:
            if r['max_align'] > 4096:
                r['gaps']['p_align'] = 'PT_LOAD p_align > 4096'
            if r['sysv_hash_bytes']:
                r['gaps']['sysv_hash'] = '.hash'
            if not r['relro'] and facts[path]['dynamic']:
                r['gaps']['no_relro'] = 'dynamic ELF with no PT_GNU_RELRO'
            r['gaps'].update(flags_for(r, log, url))
        r['alignment_gaps'] = json.dumps(facts[path]['gaps'], separators=(',', ':'))
    edges = list(dependency_probe(rows, facts))
    edge_count = Counter(e['path'] for e in edges if e['status'] == 'NO_DIRECT_IMPORT')
    for r in rows:
        r['no_direct_import_edges'] = edge_count[r['path']]
        if r['no_direct_import_edges']:
            r['gaps']['no_direct_import'] = 'version-aware provider scan'
    classes, reasons, gaps = group_reports(rows, edges)
    packages = package_reports(rows)
    statuses = Counter(r['linker_method'].split(':')[0] for r in rows)
    gate = (sum(r['elfs'] for r in classes) == len(rows)
            and sum(r['elf_bytes'] for r in classes) == sum(r['elf_bytes'] for r in rows)
            and sum(r['elfs'] for r in reasons) == len(rows) - classes[0]['elfs']
            and len({r['path'] for r in rows}) == len(rows) == len(facts))
    save_csv(output/'k1-linker-coverage.csv', classes)
    save_csv(output/'k1-non-lld-reasons.csv', reasons)
    save_csv(output/'k1-flag-gaps.csv', gaps)
    save_csv(output/'k1-packages.csv', packages)
    save_json(local/'package-log-evidence.json', package_log_details)
    save_csv(local/'needed-edges.csv', edges)
    for r in rows:
        r['gap_refs'] = json.dumps(r['gaps'], sort_keys=True)
        r['gaps'] = '|'.join(r['gaps'])
    save_csv(local/'elf-evidence.csv', rows)
    own_runtime = [r for r in rows if r['linker_class'] == 'LLD-22.1.8' and r['type'] in {'DSO', 'executable'}]
    image = json.loads((local/'image-inputs.json').read_text())
    summary = dict(gate='PASS' if gate else 'FAIL', elf_total=len(rows),
                   elf_bytes=sum(r['elf_bytes'] for r in rows),
                   elf_kinds=dict(Counter(r['type'] for r in rows)),
                   partition_counts=dict(Counter(r['partition'] for r in rows)),
                   linker_evidence_methods=dict(statuses),
                   unowned_elfs=sum(not r['rpm'] for r in rows),
                   own_runtime_elfs=len(own_runtime),
                   final_argv_elfs=sum(bool(r['logged_final_commands']) for r in own_runtime),
                   overrides_with_final_argv=sum(bool(r['logged_final_commands'])
                       and 'ldflags_override' in r['gaps'] for r in own_runtime),
                   gnu_hash_with_sysv_bytes=sum(r['sysv_hash_bytes'] for r in own_runtime if r['gnu_hash']),
                   dependency_edges=dict(Counter(e['status'] for e in edges)),
                   no_direct_init_edges=sum(e['status'] == 'NO_DIRECT_IMPORT' and
                                            e['provider_initializers'] is True for e in edges),
                   no_direct_closure_edges=sum(e['status'] == 'NO_DIRECT_IMPORT' and
                                               e['closure_symbol_matches'] > 0 for e in edges),
                   compressed_modules=len(image['compressed_modules']),
                   source_logs=dict(Counter(r['status'] for r in receipts)),
                   reference=compared_scope(aliases, rows),
                   inputs=dict(images=image['receipts'],
                               metadata=json.loads((work/'metadata-sha.json').read_text()),
                               overlays=json.loads((local/'overlay-ownership.json').read_text())['downloads'],
                               log_manifest_sha256=inputs['sha256'](local/'log-inputs.csv'),
                               historical_aliases_sha256=inputs['sha256'](args.image_tools/'TARGET-IMAGE-ALIASES.tsv'),
                               historical_targets_sha256=inputs['sha256'](args.image_tools/'TARGET-LINKER-EVIDENCE.tsv')))
    save_json(output/'k1-summary.json', summary)
    print(summary['gate'], summary['elf_total'], summary['elf_kinds'], summary['linker_evidence_methods'])
    print('classes:', [(r['linker_class'],r['elfs']) for r in classes])
    print('flags:', [(r['gap'],r['elfs']) for r in gaps])
    if not gate:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
