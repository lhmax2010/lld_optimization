#!/usr/bin/env python3
"""Split saved G0 stable-cohort smaps; all inputs are offline and read-only."""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import statistics
import sys


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_csv(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def hash_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--g0-raw-dir', type=Path, required=True)
    p.add_argument('--g0-parser', type=Path, required=True)
    p.add_argument('--g0-elf-top', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--d1-cost', type=Path, required=True)
    p.add_argument('--sample-dir', type=Path, required=True)
    p.add_argument('--elf-reader', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    g0 = load(a.g0_parser, 'saved_g0_parser')
    elf_reader = load(a.elf_reader, 'saved_elf_reader')
    blocks_by_round, valid = {}, {}
    evidence = {}
    for n in (1, 2, 3):
        raw_file = a.g0_raw_dir / f'snapshot-{n}.txt.gz'
        _, blocks = g0.read_blocks(raw_file)
        _, processes, _, excluded = g0.process_snapshot(blocks, n)
        blocks_by_round[n] = blocks
        valid[n] = {(v['pid'], v['starttime']): v for v in processes}
        evidence[str(n)] = {'snapshot_sha256': hash_file(raw_file), 'valid_processes': len(processes),
                            'exclusions': excluded}
    stable = set.intersection(*(set(v) for v in valid.values()))
    # A path is treated as an ELF when it has an executable VMA or a DSO name.
    # This path-level heuristic is disclosed in the report; it does not prove the
    # exact file hash or make every executable-looking path a linked ELF.
    elf_paths = set()
    for n in (1, 2, 3):
        for pid, start in stable:
            blocks = blocks_by_round[n]
            smaps = g0.parse_smaps(blocks[(str(pid), 'smaps')][0])
            for m in smaps:
                path = m['header'][6]
                if path.startswith('/') and not path.startswith(('/dev/', '/proc/', '/sys/')):
                    if 'x' in m['header'][2] or re.search(r'\.so(?:\.[0-9]+)*$', path):
                        elf_paths.add(path)
    rows = []
    for n in (1, 2, 3):
        values = {'elf_private_dirty_pss_kib': 0, 'elf_other_pss_kib': 0,
                  'anonymous_pss_kib': 0, 'other_file_device_pss_kib': 0,
                  'elf_shared_clean_observed_kib': 0, 'elf_code_rss_observed_kib': 0,
                  'elf_total_pss_kib': 0, 'elf_private_dirty_observed_kib': 0}
        for pid, start in stable:
            smaps = g0.parse_smaps(blocks_by_round[n][(str(pid), 'smaps')][0])
            for m in smaps:
                path = m['header'][6]
                v = m['metrics']
                if path in elf_paths:
                    dirty = min(v['Private_Dirty'], v['Pss'])
                    values['elf_private_dirty_pss_kib'] += dirty
                    values['elf_other_pss_kib'] += v['Pss'] - dirty
                    values['elf_total_pss_kib'] += v['Pss']
                    values['elf_private_dirty_observed_kib'] += v['Private_Dirty']
                    values['elf_shared_clean_observed_kib'] += v['Shared_Clean']
                    if 'x' in m['header'][2]:
                        values['elf_code_rss_observed_kib'] += v['Rss']
                elif path.startswith('/') or path.startswith(('anon_inode:', '[anon_shmem:')):
                    values['other_file_device_pss_kib'] += v['Pss']
                else:
                    values['anonymous_pss_kib'] += v['Pss']
        rollup = sum(valid[n][identity]['pss_kib'] for identity in stable)
        categorized = sum(values[k] for k in ('elf_private_dirty_pss_kib', 'elf_other_pss_kib',
                         'anonymous_pss_kib', 'other_file_device_pss_kib'))
        values['rounding_or_nonatomic_residual_kib'] = rollup - categorized
        values['snapshot'] = n
        values['stable_processes'] = len(stable)
        values['rollup_pss_kib'] = rollup
        rows.append(values)
    write_csv(a.output / 'cohort-pss-split.csv', rows)
    inv = {r['sha256']: r for r in read_csv(a.inventory)}
    d1 = {r['device_sha256']: r for r in read_csv(a.d1_cost)}
    samples = {}
    for path in a.sample_dir.iterdir():
        if path.is_file():
            samples[hash_file(path)] = path
    top = sorted(read_csv(a.g0_elf_top), key=lambda r: -float(r['private_dirty_kib_median']))[:20]
    top_rows = []
    for rank, r in enumerate(top, 1):
        h = r['device_sha256']
        exact = inv.get(h)
        cost = d1.get(h)
        sections = {}
        if h in samples:
            with samples[h].open('rb') as f:
                elf = elf_reader.ELFFile(f)
                for name in ('.data.rel.ro', '.got', '.data', '.bss'):
                    section = elf.get_section_by_name(name)
                    sections[name] = section['sh_size'] if section else 0
        elif exact:
            sections = {'.data': int(exact['.data']), '.bss': int(exact['.bss'])}
        classification = 'UNKNOWN'
        basis = 'Device ELF SHA lacks matching static layout'
        if cost and int(cost['g0_relro_vma_private_dirty_kib_median']) > 0:
            classification = 'relocation-associated RELRO VMA'
            basis = 'Exact SHA; measured RELRO-overlap VMA dirty and relocated RELRO pages; causal source of each dirty page unproven'
        top_rows.append({'rank_by_private_dirty': rank, 'elf': r['path'].lstrip('/'),
                         'g0_device_sha256': h, 'g0_pss_kib': r['pss_kib_median'],
                         'g0_private_dirty_kib': r['private_dirty_kib_median'],
                         'g0_shared_clean_observed_kib': r['shared_clean_kib_median'],
                         'g0_mapped_processes': r['mapped_processes_max'],
                         'exact_static_sha_match': bool(exact),
                         'relative_relocations': exact['relative_relocations'] if exact else 'UNKNOWN',
                         'relro_relocated_pages': cost['relocated_relro_pages'] if cost else 'UNKNOWN',
                         'g0_relro_overlap_dirty_kib': cost['g0_relro_vma_private_dirty_kib_median'] if cost else 'UNKNOWN',
                         'data_rel_ro_bytes': sections.get('.data.rel.ro', 'UNKNOWN'),
                         'got_bytes': sections.get('.got', 'UNKNOWN'),
                         'data_bytes': sections.get('.data', 'UNKNOWN'),
                         'bss_bytes': sections.get('.bss', 'UNKNOWN'),
                         'classification': classification, 'basis': basis})
    write_csv(a.output / 'private-dirty-top20.csv', top_rows)
    summary = {'stable_processes': len(stable), 'snapshot_evidence': evidence,
               'category_medians_kib': {k: statistics.median(r[k] for r in rows)
                   for k in rows[0] if k not in ('snapshot', 'stable_processes')},
               'top20_exact_static_sha_matches': sum(r['exact_static_sha_match'] for r in top_rows),
               'classification_counts': {key: sum(r['classification'] == key for r in top_rows)
                                         for key in sorted({r['classification'] for r in top_rows})},
               'notes': 'Shared Clean and code RSS are mapping observations, not additive PSS categories.'}
    (a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
