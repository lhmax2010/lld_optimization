#!/usr/bin/env python3
"""Bounded read-only rootfs ELF section/symbol census; no build or execution."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct


def symbols(data, rec):
    sections = rec['sections']
    dyn = next((s for s in sections if s['type'] == 11 and s['entsize']), None)
    if dyn is None:
        return [], []
    strings = sections[dyn['link']]
    pool = data[strings['offset']:strings['offset'] + strings['size']]
    fmt = ('<' if rec['endian'] == 'little' else '>') + ('IIIBBH' if rec['elf_class'] == 32 else 'IBBHQQ')
    size = struct.calcsize(fmt)
    if dyn['entsize'] < size:
        raise ValueError('dynsym entsize invalid')
    exports, imports = [], []
    for pos in range(dyn['offset'], dyn['offset'] + dyn['size'], dyn['entsize']):
        row = struct.unpack_from(fmt, data, pos)
        if rec['elf_class'] == 32:
            nameoff, value, sz, info, other, ndx = row
        else:
            nameoff, info, other, ndx, value, sz = row
        if nameoff >= len(pool):
            continue
        name = pool[nameoff:].split(b'\0', 1)[0].decode(errors='replace')
        bind, typ = info >> 4, info & 15
        if not name or bind not in (1, 2, 10):
            continue
        if ndx == 0:
            imports.append(name)
        elif rec['type'] == 3 and typ in (1, 2) and other & 3 in (0, 3):
            exports.append({'name': name, 'type': typ, 'size': sz, 'value': value,
                            'dynsym_bytes': dyn['entsize'], 'dynstr_bytes': len(name.encode()) + 1})
    return exports, imports


def rows_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text('')
        return
    fields = list(rows[0])
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--rootfs', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    inv = [r for r in json.load(gzip.open(a.inventory, 'rt')) if r['image'] == 'rootfs.img']
    if len(inv) != 2837:
        raise SystemExit('unexpected rootfs inventory count')
    section_sum = Counter()
    nobits_sum = Counter()
    package = defaultdict(lambda: Counter())
    all_imports = set()
    by_dso = {}
    per_elf = []
    load_count = Counter()
    total_padding = small_padding = 0
    for n, rec in enumerate(inv, 1):
        file = a.rootfs / rec['path'].lstrip('/')
        data = file.read_bytes()
        if sha(data) != rec['sha256']:
            raise SystemExit(f'inventory hash mismatch at row {n}')
        sec = rec['sections']
        for s in sec:
            if s['name']:
                (nobits_sum if s['type'] == 8 else section_sum)[s['name']] += s['size']
        name = rec.get('package') or 'UNKNOWN'
        package[name]['elf_bytes'] += rec['size']
        package[name]['count'] += 1
        package[name]['text'] += rec['text']
        package[name]['dynsym_dynstr'] += rec['dynsym_bytes'] + rec['dynstr_bytes']
        package[name]['relocation'] += rec['dynamic_relocation_bytes']
        loads = rec['loads'] if not rec.get('program_headers_are_debug_copy') else []
        load_count[len(loads)] += 1
        rounding = sum((-s['filesz']) % 4096 for s in loads)
        total_padding += rounding
        if rec['size'] < 16384:
            small_padding += rounding
        file_gaps = sum(max(0, b['offset'] - a0['offset'] - a0['filesz']) for a0, b in zip(loads, loads[1:]))
        exports, imports = symbols(data, rec)
        all_imports.update(imports)
        if exports:
            by_dso[rec['path']] = exports
        per_elf.append({'path': rec['path'], 'package': name, 'sha256': rec['sha256'],
                        'elf_bytes': rec['size'], 'text': rec['text'],
                        'dynsym_dynstr': rec['dynsym_bytes'] + rec['dynstr_bytes'],
                        'load_rounding_bytes': rounding, 'inter_load_file_gap_bytes': file_gaps,
                        'load_count': len(loads), 'exported_func_object': len(exports)})
        if n % 500 == 0:
            print(f'scanned {n}/{len(inv)}', flush=True)
    unused = []
    symbol_index = defaultdict(list)
    arm = []
    for path, exp in by_dso.items():
        unreferenced = [s for s in exp if s['name'] not in all_imports]
        unused.append({'elf': Path(path).name, 'exported': len(exp),
                       'no_direct_image_consumer': len(unreferenced),
                       'dynsym_dynstr_bytes_upper': sum(s['dynsym_bytes'] + s['dynstr_bytes'] for s in unreferenced),
                       'symbol_st_size_sum': sum(s['size'] for s in unreferenced)})
        unique = {}
        for s in exp:
            key = (s['name'], s['type'])
            if key not in unique or s['size'] > unique[key]['size']:
                unique[key] = s
        for key, s in unique.items():
            symbol_index[key].append((path, s['size']))
        funcs = {(s['value'], s['size']) for s in exp if s['type'] == 2 and s['size']}
        arm_bytes = sum(sz for addr, sz in funcs if addr % 2 == 0)
        thumb_bytes = sum(sz for addr, sz in funcs if addr % 2)
        arm.append({'elf': Path(path).name, 'arm_exported_func_bytes': arm_bytes,
                    'thumb_exported_func_bytes': thumb_bytes,
                    'arm_fraction_of_exported_func_bytes': round(arm_bytes / (arm_bytes + thumb_bytes), 5)
                    if arm_bytes + thumb_bytes else 0})
    pair = defaultdict(lambda: [0, 0])
    for key, owners in symbol_index.items():
        for i, (a0, sa) in enumerate(owners):
            for b, sb in owners[i + 1:]:
                if a0 == b:
                    continue
                key2 = tuple(sorted((a0, b)))
                pair[key2][0] += 1
                pair[key2][1] += min(sa, sb)
    pairs = [{'elf_a': Path(a0).name, 'elf_b': Path(b).name,
              'overlap_exported_name_type': n, 'min_st_size_sum': sz}
             for (a0, b), (n, sz) in pair.items() if n >= 500]
    a.out.mkdir(parents=True, exist_ok=True)
    rows_csv(a.out / 'all-sections.csv', [{'section': k, 'file_bytes': section_sum[k],
                                          'nobits_virtual_bytes': nobits_sum[k]}
                                         for k in sorted(set(section_sum) | set(nobits_sum),
                                                         key=lambda name: -section_sum[name])])
    rows_csv(a.out / 'top-sections.csv', [{'section': k, 'bytes': v} for k, v in section_sum.most_common(20)])
    rows_csv(a.out / 'top-packages.csv', [dict(package=k, **v) for k, v in sorted(package.items(), key=lambda kv: -kv[1]['elf_bytes'])[:30]])
    rows_csv(a.out / 'no-direct-consumer-exports.csv', sorted(unused, key=lambda r: -r['dynsym_dynstr_bytes_upper'])[:30])
    rows_csv(a.out / 'overlap-dso-pairs.csv', sorted(pairs, key=lambda r: -r['overlap_exported_name_type']))
    rows_csv(a.out / 'arm-exported-functions.csv', sorted(arm, key=lambda r: -r['arm_exported_func_bytes'])[:20])
    rows_csv(a.out / 'per-elf-local.csv', per_elf)
    summary = {'rootfs_elf': len(inv), 'rootfs_elf_bytes': sum(r['size'] for r in inv),
               'section_bytes_top20': section_sum.most_common(20),
               'nobits_virtual_bytes': sum(nobits_sum.values()),
               'bss_virtual_bytes': nobits_sum['.bss'],
               'selected_sections': {k: v for k, v in section_sum.items()
                                     if k.startswith(('.ARM.exidx', '.ARM.extab', '.data.rel.ro', '.gnu.version', '.gnu.hash', '.plt', '.got'))},
               'load_rounding_upper_bytes': total_padding,
               'small_elf_load_rounding_upper_bytes': small_padding,
               'load_count_distribution': dict(load_count),
               'inter_load_file_gap_bytes': sum(r['inter_load_file_gap_bytes'] for r in per_elf),
               'dsos_with_exports': len(by_dso), 'pair_count_500': len(pairs),
               'no_direct_consumer_export_count': sum(r['no_direct_image_consumer'] for r in unused),
               'no_direct_consumer_dynsym_dynstr_upper_bytes': sum(r['dynsym_dynstr_bytes_upper'] for r in unused),
               'no_direct_consumer_st_size_sum': sum(r['symbol_st_size_sum'] for r in unused),
               'top_no_direct_consumer': sorted(unused, key=lambda r: -r['dynsym_dynstr_bytes_upper'])[:30],
               'top_overlap_pairs': sorted(pairs, key=lambda r: -r['overlap_exported_name_type'])[:30],
               'top_arm_exported_functions': sorted(arm, key=lambda r: -r['arm_exported_func_bytes'])[:20],
               'per_elf_csv_sha256': sha((a.out / 'per-elf-local.csv').read_bytes())}
    (a.out / 'summary-local.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('section_bytes_top20', 'selected_sections', 'top_no_direct_consumer', 'top_overlap_pairs', 'top_arm_exported_functions')}))


if __name__ == '__main__':
    main()
