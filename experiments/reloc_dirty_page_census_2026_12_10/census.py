#!/usr/bin/env python3
"""Read-only ELF32 relocation target page census with saved G0 exposure.

Supply a frozen rootfs, its SHA-bearing ELF details JSON, the saved G0 file
aggregate and the saved device hash listing. No device or build is accessed.
"""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

PAGE = 4096
RELATIVE = 23  # R_ARM_RELATIVE
JUMP_SLOT = 22  # R_ARM_JUMP_SLOT


def page_set(start, size):
    return set(range(start // PAGE, (start + size - 1) // PAGE + 1)) if size else set()


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def decode_relr(raw, endian):
    if len(raw) % 4:
        raise ValueError('ELF32 RELR size is not word-aligned')
    addr = None
    seen = set()
    for i in range(0, len(raw), 4):
        word = int.from_bytes(raw[i:i + 4], endian)
        if not word & 1:
            if word % 4:
                raise ValueError('unaligned RELR address')
            offsets = (word,)
            addr = word + 4
        elif addr is None:
            raise ValueError('RELR bitmap before address')
        else:
            offsets = tuple(addr + 4 * bit for bit in range(31)
                            if word & (1 << (bit + 1)))
            addr += 31 * 4
        for off in offsets:
            if off in seen:
                raise ValueError('duplicate RELR target')
            seen.add(off)
            yield off


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def g0_rows(paths_csv, hashes_txt):
    observed = defaultdict(list)
    for row in csv.DictReader(paths_csv.open()):
        observed[row['path']].append(row)
    hashes = {}
    for line in hashes_txt.read_text(errors='replace').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})\s+(/\S+)', line.strip())
        if match:
            hashes[match[2]] = match[1]
    return observed, hashes


def main():
    p = argparse.ArgumentParser()
    for name in ('rootfs', 'details', 'g0-files', 'g0-hashes', 'pyelftools', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    sys.path.insert(0, str(a.pyelftools))
    from elftools.elf.elffile import ELFFile
    from elftools.elf.relocation import RelocationSection
    a.output.mkdir(parents=True, exist_ok=True)
    details = [r for r in json.load(gzip.open(a.details, 'rt')) if r['image'] == 'rootfs.img']
    if len(details) != 2837:
        raise SystemExit(f'expected 2837 primary rootfs ELF, got {len(details)}')
    observed, hashes = g0_rows(a.g0_files, a.g0_hashes)
    rows = []
    reloc_type_count = Counter()
    for rec in details:
        path = a.rootfs / rec['path'].lstrip('/')
        if sha(path) != rec['sha256']:
            raise SystemExit(f'frozen inventory SHA mismatch: {rec["path"]}')
        with path.open('rb') as stream:
            elf = ELFFile(stream)
            if elf.elfclass != 32 or elf['e_machine'] != 'EM_ARM':
                rows.append({'path': rec['path'], 'sha256': rec['sha256'],
                             'status': 'NON_ARM_ELF32', 'rpm': rec.get('package', '')})
                continue
            writable = set()
            relro = set()
            writable_ranges = []
            for seg in elf.iter_segments():
                if seg['p_type'] == 'PT_LOAD' and int(seg['p_flags']) & 2:
                    start, size = int(seg['p_vaddr']), int(seg['p_memsz'])
                    writable |= page_set(start, size)
                    writable_ranges.append((start, start + size))
                elif seg['p_type'] == 'PT_GNU_RELRO':
                    relro |= page_set(int(seg['p_vaddr']), int(seg['p_memsz']))
            relro &= writable
            bind_now = False
            dynamic = next((seg for seg in elf.iter_segments()
                            if seg['p_type'] == 'PT_DYNAMIC'), None)
            if dynamic is not None:
                # Read ELF32 dynamic entries directly: pyelftools resolves
                # DT_NEEDED strings while iterating and some stripped files
                # have no usable section string table.
                raw = dynamic.data()
                endian = 'little' if elf.little_endian else 'big'
                for at in range(0, len(raw) - 7, 8):
                    kind = int.from_bytes(raw[at:at + 4], endian)
                    value = int.from_bytes(raw[at + 4:at + 8], endian)
                    if kind == 0:
                        break
                    if kind == 24 or (kind == 30 and value & 8) or (
                            kind == 0x6ffffffb and value & 1):
                        bind_now = True
            categories = {name: set() for name in ('relative', 'symbol', 'jump', 'other')}
            target_counts = Counter()
            out_of_writable = 0
            duplicate_offsets = 0
            seen_offsets = set()

            def add_target(off, kind):
                nonlocal out_of_writable, duplicate_offsets
                if off in seen_offsets:
                    duplicate_offsets += 1
                seen_offsets.add(off)
                if not any(lo <= off and off + 4 <= hi for lo, hi in writable_ranges):
                    out_of_writable += 1
                    return
                categories[kind] |= page_set(off, 4)
                target_counts[kind] += 1

            for sec in elf.iter_sections():
                if sec.name == '.relr.dyn':
                    for off in decode_relr(sec.data(), 'little' if elf.little_endian else 'big'):
                        add_target(off, 'relative')
                        reloc_type_count['RELR'] += 1
                elif isinstance(sec, RelocationSection) and int(sec['sh_flags']) & 2:
                    for reloc in sec.iter_relocations():
                        typ = int(reloc['r_info_type'])
                        if typ == 0:
                            continue
                        kind = ('relative' if typ == RELATIVE else
                                'jump' if typ == JUMP_SLOT else
                                'symbol' if typ in (2, 20, 21) else 'other')
                        add_target(int(reloc['r_offset']), kind)
                        reloc_type_count[str(typ)] += 1
            data_pages = set()
            bss_pages = set()
            for sec in elf.iter_sections():
                if sec.name in ('.data', '.bss'):
                    pages = page_set(int(sec['sh_addr']), int(sec['sh_size'])) & writable
                    (data_pages if sec.name == '.data' else bss_pages).update(pages)
            eager = categories['relative'] | categories['symbol'] | categories['other']
            if bind_now:
                eager |= categories['jump']
            all_targets = set().union(*categories.values())
            g0 = observed.get(rec['path'], [])
            # One path can have several G0 inode identities. Do not sum their
            # process counts; ambiguous identities cannot validate a lower bound.
            processes = max((int(x['mapped_processes_max']) for x in g0), default=0)
            dirty = sum(int(x['private_dirty_kib_median']) for x in g0)
            identity = ('MATCH' if hashes.get(rec['path']) == rec['sha256'] and len(g0) == 1
                        else 'MISMATCH' if rec['path'] in hashes else 'UNKNOWN')
            exclusive_symbol = categories['symbol'] - (categories['relative'] | categories['jump'] | categories['other'])
            exclusive_relative = categories['relative'] - (categories['symbol'] | categories['jump'] | categories['other'])
            rows.append({
                'path': rec['path'], 'rpm': rec.get('package', ''), 'sha256': rec['sha256'],
                'status': 'OK', 'g0_identity': identity, 'g0_inode_identities': len(g0),
                'g0_mapped_processes': processes, 'g0_private_dirty_kib': dirty,
                'writable_load_pages': len(writable), 'relro_writable_pages': len(relro),
                'reloc_target_pages_all': len(all_targets), 'eager_reloc_target_pages': len(eager),
                'eager_relro_target_pages': len(eager & relro),
                'relative_pages': len(categories['relative']), 'symbol_pages': len(categories['symbol']),
                'jump_pages': len(categories['jump']), 'other_pages': len(categories['other']),
                'exclusive_relative_pages': len(exclusive_relative),
                'exclusive_symbol_pages': len(exclusive_symbol),
                'relative_targets': target_counts['relative'], 'symbol_targets': target_counts['symbol'],
                'jump_targets': target_counts['jump'], 'other_targets': target_counts['other'],
                'bind_now': bind_now, 'unwritable_targets': out_of_writable,
                'duplicate_relocation_offsets': duplicate_offsets,
                'data_pages': len(data_pages), 'bss_pages': len(bss_pages),
                'data_bss_overlap_pages': len(data_pages & bss_pages),
                'weighted_eager_page_exposure': len(eager) * processes,
                'weighted_symbol_only_page_ceiling': len(exclusive_symbol) * processes,
                'weighted_relative_only_page_ceiling': len(exclusive_relative) * processes,
            })
    write_csv(a.output / 'census-all.local.csv', rows)
    mapped = [r for r in rows if r.get('g0_mapped_processes', 0)]
    matched = [r for r in mapped if r['g0_identity'] == 'MATCH']
    unmatched = [r for r in mapped if r['g0_identity'] != 'MATCH']
    summary = {
        'rootfs_elf': len(rows), 'exact_rootfs_hashes': len(rows),
        'g0_mapped_inventory_paths': len(mapped), 'g0_exact_sha_paths': len(matched),
        'g0_unmatched_paths': len(unmatched),
        'g0_matched_weighted_eager_pages': sum(r['weighted_eager_page_exposure'] for r in matched),
        'g0_unmatched_path_only_weighted_eager_pages': sum(r['weighted_eager_page_exposure'] for r in unmatched),
        'g0_matched_private_dirty_kib': sum(r['g0_private_dirty_kib'] for r in matched),
        'relocation_type_counts': dict(sorted(reloc_type_count.items())),
        'unwritable_target_count': sum(r.get('unwritable_targets', 0) for r in rows),
        'duplicate_offset_count': sum(r.get('duplicate_relocation_offsets', 0) for r in rows),
    }
    (a.output / 'summary.local.json').write_text(json.dumps(summary, indent=2) + '\n')
    write_csv(a.output / 'g0-unmatched.local.csv', [
        {'path': r['path'], 'g0_identity': r['g0_identity'],
         'g0_mapped_processes': r['g0_mapped_processes']}
        for r in unmatched])
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
