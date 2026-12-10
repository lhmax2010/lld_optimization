#!/usr/bin/env python3
"""Summarize 157 exact R0/one-option R1 relinks and at-risk exports."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import sys


def write(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--paired', type=Path, required=True)
    p.add_argument('--r0-output', type=Path, required=True)
    p.add_argument('--pyelftools', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    sys.path.insert(0, str(a.pyelftools))
    from elftools.elf.elffile import ELFFile
    rows = list(csv.DictReader(a.paired.open()))
    if len(rows) != 157:
        raise SystemExit('157 targets required')
    a.output.mkdir(parents=True, exist_ok=True)
    names = defaultdict(set)
    for row in rows:
        path = a.r0_output / hashlib.sha256(row['target'].encode()).hexdigest()[:12] / 'R0.elf'
        if not path.is_file():
            raise SystemExit('R0 ELF absent')
        with path.open('rb') as stream:
            elf = ELFFile(stream)
            dynsym = elf.get_section_by_name('.dynsym')
            if not dynsym:
                continue
            for symbol in dynsym.iter_symbols():
                if symbol.name and symbol['st_shndx'] != 'SHN_UNDEF' and symbol['st_info']['type'] == 'STT_FUNC':
                    names[symbol.name].add(row['target'])
    risk = []
    for row in rows:
        for name in filter(None, row['removed_own_symbolic_refs'].split(';')):
            risk.append({'target': row['target'], 'symbol': name,
                         'other_gstreamer_elf_definitions': len(names[name] - {row['target']}),
                         'class': 'CUDA wrapper' if name.startswith('Cu') else 'other function'})
    write(a.output / 'interposition-affected.csv', risk)
    fields = ['elf_bytes', '.text', 'load_bytes', '.rel.dyn', '.rel.plt', '.got', '.got.plt',
              'jump_slot', 'glob_dat', 'writable_reloc_pages', 'eager_reloc_pages']
    metrics = {}
    for field in fields:
        x, y = sum(int(r[field + '_r0']) for r in rows), sum(int(r[field + '_r1']) for r in rows)
        metrics[field] = {'baseline': x, 'candidate': y, 'delta': y - x}
    summary = {
        'target_count': len(rows), 'status_counts': dict(Counter(r['status'] for r in rows)),
        'r0_exact_count': sum(r['r0_sha256'] == r['original_sha256'] for r in rows),
        'candidate_link_success_count': sum(r['status'] == 'AUDITED' for r in rows),
        'exported_symbols_equal_count': sum(r['exported_symbols_equal'] == 'True' for r in rows),
        'needed_equal_count': sum(r['needed_equal'] == 'True' for r in rows),
        'soname_equal_count': sum(r['soname_equal'] == 'True' for r in rows),
        'security_equal_count': sum(r['security_equal'] == 'True' for r in rows),
        'candidate_changed_elf_count': sum(r['r0_sha256'] != r['candidate_sha256'] for r in rows),
        'affected_exported_functions': len(risk),
        'affected_functions_with_other_gstreamer_definition': sum(
            int(r['other_gstreamer_elf_definitions']) > 0 for r in risk),
        'metrics': metrics,
    }
    (a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
