#!/usr/bin/env python3
"""Attribute saved smaps VMAs to copied ELF32 ARM writable segments.

Raw proc snapshots and copied binaries remain local; only aggregate CSV is emitted.
The VMA is the measurement unit: mixed VMAs are deliberately not split.
"""
import argparse
import collections
import csv
import hashlib
import importlib.util
import statistics
import struct
import sys
from pathlib import Path

PAGE = 4096
SECTIONS = ('.data.rel.ro', '.dynamic', '.got', '.got.plt', '.data', '.bss')
METRICS = ('Private_Dirty', 'Shared_Dirty', 'Private_Clean')


def align_down(n):
    return n // PAGE * PAGE


def align_up(n):
    return (n + PAGE - 1) // PAGE * PAGE


def page_set(lo, hi):
    return set(range(lo // PAGE, (hi - 1) // PAGE + 1)) if hi > lo else set()


def elf_layout(path):
    data = path.read_bytes()
    if data[:6] != b'\x7fELF\x01\x01' or struct.unpack_from('<H', data, 18)[0] != 40:
        raise ValueError('expected little-endian ELF32 ARM')
    phoff, shoff = struct.unpack_from('<II', data, 28)
    phsize, phnum, shsize, shnum, shstrndx = struct.unpack_from('<HHHHH', data, 42)
    ph = [struct.unpack_from('<IIIIIIII', data, phoff + i * phsize) for i in range(phnum)]
    sh = [struct.unpack_from('<IIIIIIIIII', data, shoff + i * shsize) for i in range(shnum)]
    namesec = sh[shstrndx]
    names = data[namesec[4]:namesec[4] + namesec[5]]
    def name(row):
        begin = row[0]
        return names[begin:names.find(b'\0', begin)].decode(errors='replace')
    loads = [p for p in ph if p[0] == 1 and p[6] & 2]
    relro = [p for p in ph if p[0] == 0x6474e552]
    if not loads or len(relro) != 1:
        raise ValueError('expected writable LOAD and one GNU_RELRO')
    rr = relro[0]
    # file offset, virtual address and file/memory sizes follow ELF32 Phdr order.
    _, _, raddr, _, _, rmem, _, _ = rr
    relro_loads = [p for p in loads if p[2] <= raddr and raddr + rmem <= p[2] + p[5]]
    if len(relro_loads) != 1:
        raise ValueError('RELRO does not lie within one writable LOAD')
    load = relro_loads[0]
    _, loff, laddr, _, lfile, lmem, _, _ = load
    rfile_lo = loff + align_down(raddr) - laddr
    rfile_hi = loff + align_up(raddr + rmem) - laddr
    sections = {}
    for target in SECTIONS:
        rows = [row for row in sh if name(row) == target and row[5] and any(p[2] <= row[3] < p[2] + p[5] for p in loads)]
        bytes_ = sum(row[5] for row in rows)
        unique_pages = set().union(*(page_set(row[3], row[3] + row[5]) for row in rows))
        sections[target] = (bytes_, len(unique_pages))
    relro_pages = len(page_set(raddr, raddr + rmem))
    writable_pages = len(set().union(*(page_set(p[2], p[2] + p[5]) for p in loads)))
    # A strict capacity lower bound: every SHF_ALLOC|SHF_WRITE section byte
    # needs address space. Ignore all alignment and protection boundaries.
    # Rounding RELRO and non-RELRO groups separately is *not* a lower bound:
    # LLD can move a BSS tail into existing file-backed page slack.
    writable_section_bytes = sum(row[5] for row in sh if row[5] and (row[2] & 3) == 3)
    ideal = align_up(writable_section_bytes) // PAGE
    if ideal > writable_pages:
        raise ValueError('writable sections exceed writable PT_LOAD capacity')
    return dict(relro_file_lo=rfile_lo, relro_file_hi=rfile_hi,
                writable_pages=writable_pages, relro_pages=relro_pages,
                bss_extension_bytes=sum(max(0, align_up(p[2] + p[5]) - align_up(p[2] + p[4])) for p in loads),
                relro_end_padding_bytes=align_up(raddr + rmem) - (raddr + rmem),
                min_writable_pages_bytes_only=ideal,
                max_reducible_pages_bytes_only=writable_pages - ideal,
                **{f'{s}_bytes': sections[s][0] for s in SECTIONS},
                **{f'{s}_pages': sections[s][1] for s in SECTIONS})


def process_origin(pid, statuses):
    seen = set()
    current = pid
    for depth in range(32):
        if current in seen:
            break
        seen.add(current)
        name, ppid = statuses.get(current, ('', None))
        if 'launchpad' in name.lower():
            return 'launchpad_descendant' if depth else 'launchpad'
        if name == 'systemd':
            return 'systemd_parented' if depth else 'systemd'
        if ppid is None:
            break
        current = ppid
    return 'unknown_origin'


def main():
    ap = argparse.ArgumentParser()
    for flag in ('manifest', 'files-dir', 'snapshots-dir', 'g0-analyzer', 'output-dir'):
        ap.add_argument('--' + flag, type=Path, required=True)
    args = ap.parse_args()
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('g0_parser', args.g0_analyzer)
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    manifest = list(csv.DictReader(args.manifest.open()))
    by_identity = {}
    layout_rows = []
    for row in manifest:
        binary = args.files_dir / row['sha256']
        if hashlib.sha256(binary.read_bytes()).hexdigest() != row['sha256']:
            raise SystemExit('copied ELF SHA mismatch')
        layout = elf_layout(binary)
        by_identity[(row['dev'], row['inode'], row['path'])] = layout
        layout_rows.append(dict(path=row['path'], sha256=row['sha256'], **{k: v for k, v in layout.items() if not k.startswith('relro_file_')}))
    records = []
    exclusions = collections.Counter()
    ambiguous_bss = collections.Counter()
    for snapshot in range(1, 4):
        _, blocks = parser.read_blocks(args.snapshots_dir / f'snapshot-{snapshot}.txt.gz')
        _, valid_processes, _, excluded = parser.process_snapshot(blocks, snapshot)
        exclusions.update(excluded)
        valid = {p['pid'] for p in valid_processes}
        statuses = {}
        for pid in valid:
            body, code = blocks.get((str(pid), 'status'), ('', 1))
            fields = {}
            if not code:
                for line in body.splitlines():
                    if line.startswith(('Name:', 'PPid:')):
                        k, value = line.split(':', 1)
                        fields[k] = value.strip()
            statuses[pid] = (fields.get('Name', ''), int(fields['PPid']) if fields.get('PPid', '').isdigit() else None)
        for pid in valid:
            body = blocks[(str(pid), 'smaps')][0]
            vmas = parser.parse_smaps(body)
            for vma_index, vma in enumerate(vmas):
                a, b, perms, off, dev, inode, path = vma['header']
                key = (dev, inode, path)
                if key not in by_identity:
                    continue
                off_lo = int(off, 16)
                off_hi = off_lo + int(b, 16) - int(a, 16)
                layout = by_identity[key]
                if 'x' in perms or perms[1] != 'w' and (off_lo < layout['relro_file_lo'] or off_hi > layout['relro_file_hi']):
                    continue
                if perms[1] == 'w':
                    category = 'rw_file_data'
                elif off_lo >= layout['relro_file_lo'] and off_hi <= layout['relro_file_hi']:
                    category = 'relro'
                else:
                    category = 'other_or_mixed'
                records.append(dict(snapshot=snapshot, path=path, pid=pid,
                                    origin=process_origin(pid, statuses), category=category,
                                    **{k.lower() + '_kib': vma['metrics'][k] for k in METRICS}))
                if category != 'rw_file_data' or not layout['bss_extension_bytes'] or vma_index + 1 >= len(vmas):
                    continue
                next_vma = vmas[vma_index + 1]
                na, nb, np, _, _, ni, npath = next_vma['header']
                if int(na, 16) != int(b, 16) or np[1] != 'w' or ni != '0' or npath:
                    continue
                if int(nb, 16) - int(na, 16) != layout['bss_extension_bytes']:
                    ambiguous_bss[path] += 1
                    continue
                records.append(dict(snapshot=snapshot, path=path, pid=pid,
                                    origin=process_origin(pid, statuses), category='bss_anon_exact',
                                    **{k.lower() + '_kib': next_vma['metrics'][k] for k in METRICS}))
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    def write_csv(filename, rows):
        with (output / filename).open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else [], lineterminator='\n')
            if rows:
                writer.writeheader(); writer.writerows(rows)
    write_csv('elf-layout.csv', layout_rows)
    grouped = collections.defaultdict(list)
    for row in records:
        grouped[(row['snapshot'], row['path'], row['category'], row['origin'])].append(row)
    totals = []
    for (snapshot, path, category, origin), rows in sorted(grouped.items()):
        totals.append(dict(snapshot=snapshot, path=path, category=category, origin=origin,
                           processes=len({r['pid'] for r in rows}),
                           **{metric: sum(r[metric] for r in rows) for metric in ('private_dirty_kib', 'shared_dirty_kib', 'private_clean_kib')}))
    write_csv('vma-attribution.csv', totals)
    print(dict(elf_count=len(layout_rows), mapped_vmas=len(records), rows=len(totals), excluded_processes=dict(exclusions), ambiguous_bss_vmas=sum(ambiguous_bss.values()),
               category_private_dirty={c: sum(r['private_dirty_kib'] for r in records if r['category'] == c) for c in sorted({r['category'] for r in records})}))


if __name__ == '__main__':
    main()
