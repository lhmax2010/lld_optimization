#!/usr/bin/env python3
"""Compare the new November outputs with the saved P0 and 12-03 rows."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

LWE = '/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so'


def rows(path):
    with path.open(newline='') as stream:
        yield from csv.DictReader(stream)


def compare(before, after):
    """List exact row keys and changed fields without copying symbol values."""
    fields = []
    for key in sorted(before.keys() | after.keys()):
        if key not in before:
            fields.append(dict(key=key, reason='unexpected row'))
        elif key not in after:
            fields.append(dict(key=key, reason='missing row'))
        else:
            changes = [field for field, val in before[key].items() if val != after[key][field]]
            if changes:
                fields.append(dict(key=key, fields=changes, reason='different fields'))
    return fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('actual', type=Path)
    parser.add_argument('comparison', type=Path)
    parser.add_argument('historical_audit', type=Path)
    parser.add_argument('summary', type=Path)
    parser.add_argument('local_differences', type=Path)
    args = parser.parse_args()
    summary = json.loads((args.actual / 'image-summary.json').read_text())
    pair_expected = dict(paired=2838, identical=1983, changed=855, smaller_text=561)
    pair_actual = {key: summary[key] for key in pair_expected}
    old_pairs = {r['path']: {side + metric: r[old_side + old_metric]
                             for side, old_side in (('a_', 'baseline_'), ('b_', 'candidate_'))
                             for metric, old_metric in (('sha256', 'sha256'),
                                 ('elf_bytes', 'elf_bytes'), ('text_bytes', 'text'),
                                 ('pt_load_bytes', 'pt_load_filesz_sum'))}
                 for r in rows(args.comparison / 'icf-elf-pairs.csv')}
    new_pairs = {r['path']: r for r in rows(args.actual / 'pairs.csv')}
    pair_deltas = compare(old_pairs, new_pairs)
    new_groups = {r['b_address']: r for r in rows(args.actual / 'folds.csv') if r['path'] == LWE}
    old_groups = {r['icf_address_hex']: dict(
        names=r['symbol_count'], a_addresses=r['baseline_addresses_hex'],
        b_symbol_sizes=r['candidate_symbol_sizes'], symbols=r['symbols'])
        for r in rows(args.comparison / 'icf-lwe-folded-symbol-groups.csv')}
    group_deltas = compare(old_groups, new_groups)
    new_audit = {r['b_address']: r for r in rows(args.actual / 'ehabi-audit.csv') if r['path'] == LWE}
    old_audit = {r['icf_address']: dict(baseline_addresses=r['members'], kinds=r['kinds'],
                 distinct_signatures=r['distinct_unwind_signatures'], status=r['status'])
                 for r in rows(args.historical_audit)}
    audit_deltas = compare(old_audit, new_audit)
    count = Counter(r['status'] for r in new_audit.values())
    lwe_actual = dict(groups=len(new_groups), names=sum(int(r['names']) for r in new_groups.values()),
                      **{name: count[name] for name in ('SAME', 'DIFFERENT', 'UNPARSEABLE')})
    lwe_actual['generic_different'] = sum(
        'EXTAB_GENERIC' in r['kinds'] and r['status'] == 'DIFFERENT' for r in new_audit.values())
    lwe_expected = dict(groups=994, names=6863, SAME=959, DIFFERENT=35, UNPARSEABLE=0,
                        generic_different=0)
    result = dict(
        image_pairing=dict(expected=pair_expected, actual=pair_actual,
                           row_differences=len(pair_deltas)),
        lwe=dict(expected=lwe_expected, actual=lwe_actual, group_row_differences=len(group_deltas),
                 audit_row_differences=len(audit_deltas)),
        debug_coverage=summary['audit']['coverage'],
        additional_debug_groups=summary['audit']['groups'] - len(new_groups),
        additional_debug_statuses=dict(Counter(r['status'] for r in
            rows(args.actual / 'ehabi-audit.csv') if r['path'] != LWE)),
        image_inputs={side: summary[side] for side in ('a', 'b')},
        used_debug_rpm_sha256=summary['audit']['inputs'],
        linker_identity=json.loads((args.actual / 'linker-identity.json').read_text()))
    result['pairing_and_lwe_status'] = 'PASS' if (
        pair_expected == pair_actual and lwe_expected == lwe_actual
        and not (pair_deltas or group_deltas or audit_deltas)) else 'PARTIAL'
    args.summary.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    args.local_differences.write_text(json.dumps(
        dict(pairs=pair_deltas, folds=group_deltas, ehabi=audit_deltas), indent=2) + '\n')
    print(result['pairing_and_lwe_status'], pair_actual, lwe_actual)


if __name__ == '__main__':
    main()
