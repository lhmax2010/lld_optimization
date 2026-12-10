#!/usr/bin/env python3
"""Compare G2r3 RPM/ELF measurements with the saved D6b Candidate."""
import argparse
import csv
import json
from pathlib import Path


def rows(path, key):
    return {row[key]: row for row in csv.DictReader(path.open())}


def main():
    p = argparse.ArgumentParser()
    for name in ('g2r3-elf', 'g2r3-rpm', 'd6b-elf', 'd6b-rpm', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    cur_elf, old_elf = rows(a.g2r3_elf, 'path'), rows(a.d6b_elf, 'path')
    cur_rpm, old_rpm = rows(a.g2r3_rpm, 'rpm'), rows(a.d6b_rpm, 'rpm')
    if set(cur_elf) != set(old_elf) or len(cur_elf) != 157:
        raise SystemExit('157-ELF target set mismatch')
    if set(cur_rpm) != set(old_rpm) or len(cur_rpm) != 32:
        raise SystemExit('32-RPM target set mismatch')
    metrics = {'elf_bytes': 'elf_bytes_candidate',
               'text': 'text_candidate',
               'load_file_bytes': 'load_file_bytes_candidate',
               'helper_imports': 'helper_imports_candidate'}
    comparison = {
        'elf_count': len(cur_elf), 'rpm_count': len(cur_rpm),
        'full_elf_sha_match_count': sum(
            cur_elf[target]['sha256_candidate'] == old_elf[target]['sha256_candidate']
            for target in cur_elf),
    }
    for name, field in metrics.items():
        comparison[name] = {
            'matching_elf': sum(cur_elf[target][field] == old_elf[target][field] for target in cur_elf),
            'd6b_total': sum(int(old_elf[target][field]) for target in old_elf),
            'g2r3_total': sum(int(cur_elf[target][field]) for target in cur_elf)}
        comparison[name]['delta'] = comparison[name]['g2r3_total'] - comparison[name]['d6b_total']
    comparison['needed_order_matches_baseline'] = sum(cur_elf[target]['needed_order_equal'] == 'True' for target in cur_elf)
    comparison['needed_set_matches_baseline'] = sum(cur_elf[target]['needed_equal'] == 'True' for target in cur_elf)
    comparison['rpm_compressed'] = {}
    classes = {
        'main': lambda name: name == 'gstreamer-1.24.11-42.armv7l.rpm',
        'runtime': lambda name: not any(t in name for t in ('-debuginfo-', '-debugsource-', '-devel-')),
        'debuginfo': lambda name: '-debuginfo-' in name,
        'all': lambda name: True}
    for label, match in classes.items():
        names = [name for name in cur_rpm if match(name)]
        before = sum(int(old_rpm[name]['bytes_candidate']) for name in names)
        after = sum(int(cur_rpm[name]['bytes_candidate']) for name in names)
        comparison['rpm_compressed'][label] = {'rpm_count': len(names), 'd6b_bytes': before,
                                                'g2r3_bytes': after, 'delta': after - before,
                                                'exact_size_matches': sum(cur_rpm[name]['bytes_candidate'] == old_rpm[name]['bytes_candidate'] for name in names)}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(comparison, indent=2) + '\n')
    print(json.dumps(comparison, indent=2))


if __name__ == '__main__':
    main()
