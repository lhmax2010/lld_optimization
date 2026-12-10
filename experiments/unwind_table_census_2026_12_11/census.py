#!/usr/bin/env python3
"""Read-only ARM EHABI census from a saved, SHA-verified rootfs inventory."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import struct


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_symbols(path):
    spec = importlib.util.spec_from_file_location('saved_d7_symbols', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.symbols


def extab_reloc_symbols(data, rec):
    sections = rec['sections']
    extab = next((s for s in sections if s['name'] == '.ARM.extab'), None)
    dyn = next((s for s in sections if s['type'] == 11), None)
    if not extab or not dyn or not extab['size']:
        return set(), 0
    namesec = sections[dyn['link']]
    pool = data[namesec['offset']:namesec['offset'] + namesec['size']]
    names = []
    for pos in range(dyn['offset'], dyn['offset'] + dyn['size'], dyn['entsize']):
        if rec['elf_class'] != 32:
            return set(), 0
        off = struct.unpack_from('<I', data, pos)[0]
        names.append(pool[off:].split(b'\0', 1)[0].decode(errors='replace') if off < len(pool) else '')
    found, unnamed = set(), 0
    for sec in sections:
        if sec['type'] != 9 or sec['entsize'] < 8:
            continue
        for pos in range(sec['offset'], sec['offset'] + sec['size'], sec['entsize']):
            addr, info = struct.unpack_from('<II', data, pos)
            if extab['addr'] <= addr < extab['addr'] + extab['size']:
                index = info >> 8
                if index < len(names) and names[index]:
                    found.add(names[index])
                else:
                    unnamed += 1
    return found, unnamed


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--rootfs', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--symbol-module', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    symbols = load_symbols(a.symbol_module)
    inventory = [r for r in json.load(gzip.open(a.inventory, 'rt')) if r['image'] == 'rootfs.img']
    if len(inventory) != 2837:
        raise SystemExit('saved D7 rootfs inventory count changed')
    rows = []
    for n, rec in enumerate(inventory, 1):
        data = (a.rootfs / rec['path'].lstrip('/')).read_bytes()
        if sha(data) != rec['sha256']:
            raise SystemExit('ELF SHA mismatch at inventory index ' + str(n))
        _, imports = symbols(data, rec)
        imports = set(imports)
        needed = set(rec['needed'])
        markers = sorted(name for name in imports if name == '__gxx_personality_v0'
                         or name.startswith('__cxa_') or name == '_Unwind_RaiseException')
        strong_markers = [name for name in markers
                          if name not in ('__cxa_finalize', '__cxa_atexit')]
        weak_markers = [name for name in markers if name not in strong_markers]
        extab_symbols, extab_unknown_relocs = extab_reloc_symbols(data, rec)
        personality = sorted(name for name in extab_symbols if 'personality' in name or 'unwind_cpp_pr' in name)
        cxx = bool(strong_markers or any('libstdc++' in name for name in needed)
                   or '__gxx_personality_v0' in personality)
        strict_cxx = bool(markers or any('libstdc++' in name for name in needed)
                          or '__gxx_personality_v0' in personality)
        label = 'C++/exception evidence' if cxx else 'no direct C++/exception marker'
        sections = rec['section_sizes']
        rows.append({'elf': rec['path'].lstrip('/'), 'package': rec.get('package') or 'UNKNOWN',
                     'sha256': rec['sha256'], 'class': label,
                     'strict_class': 'C++/exception evidence' if strict_cxx else 'no direct C++/exception marker',
                     'exidx_bytes': sections.get('.ARM.exidx', 0),
                     'extab_bytes': sections.get('.ARM.extab', 0),
                     'needed_libstdcxx': any('libstdc++' in name for name in needed),
                     'exception_import_markers': ';'.join(markers),
                     'weak_runtime_markers': ';'.join(weak_markers),
                     'extab_dynamic_personality_symbols': ';'.join(personality),
                     'extab_unnamed_dynamic_relocs': extab_unknown_relocs})
        if n % 500 == 0:
            print(f'{n}/{len(inventory)}', flush=True)
    with (a.out / 'elf-unwind-classification.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    summary = {'rootfs_elf': len(rows), 'inventory_sha256': sha(a.inventory.read_bytes()),
               'classes': {label: {'elf': sum(r['class'] == label for r in rows),
                                   'exidx_bytes': sum(r['exidx_bytes'] for r in rows if r['class'] == label),
                                   'extab_bytes': sum(r['extab_bytes'] for r in rows if r['class'] == label)}
                           for label in sorted({r['class'] for r in rows})},
               'strict_classes': {label: {'elf': sum(r['strict_class'] == label for r in rows),
                                          'exidx_bytes': sum(r['exidx_bytes'] for r in rows if r['strict_class'] == label),
                                          'extab_bytes': sum(r['extab_bytes'] for r in rows if r['strict_class'] == label)}
                                  for label in sorted({r['strict_class'] for r in rows})},
               'extab_dynamic_personality_elf': sum(bool(r['extab_dynamic_personality_symbols']) for r in rows),
               'extab_unnamed_dynamic_relocs': sum(r['extab_unnamed_dynamic_relocs'] for r in rows)}
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
