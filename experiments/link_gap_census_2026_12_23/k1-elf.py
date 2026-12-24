#!/usr/bin/env python3
"""Read two ext4 partitions and extract the ELF facts needed by the K-1 census."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import gzip
import io
import json
from pathlib import Path
import runpy
import struct
import sys
from tempfile import mkdtemp

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
inputs = runpy.run_path(str(HERE / 'k1-inputs.py'))
from elf_image import Elf, manifests, scan

PAGE = 4096
RELATIVE = 23


def headers(elf, bits):
    is32 = bits == 32
    h = elf.unpack('HHIIIIIHHHHHH' if is32 else 'HHIQQQIHHHHHH', 16)
    kind, _, _, _, phoff, shoff, _, _, phent, phnum, shent, _, _ = h
    phfmt = 'IIIIIIII' if is32 else 'IIQQQQQQ'
    if phnum == 0xffff:
        phnum = elf.unpack('IIIIIIIIII' if is32 else 'IIQQQQIIQQ', shoff)[7]
    objects = []
    for i in range(phnum):
        ph = elf.unpack(phfmt, phoff + i * phent)
        if is32:
            typ, off, vaddr, _, filesz, memsz, flags, align = ph
        else:
            typ, flags, off, vaddr, _, filesz, memsz, align = ph
        objects.append(dict(type=typ, offset=off, vaddr=vaddr, filesz=filesz,
                            memsz=memsz, flags=flags, align=align))
    return kind, objects, shoff, shent


def align_gaps(data, loads, elf, shoff, shent):
    """Bound the zero-filled on-disk change at fixed VA residues and section alignments."""
    gaps = []
    shfmt = 'IIIIIIIIII' if elf.bits == 32 else 'IIQQQQIIQQ'
    sections = [elf.unpack(shfmt, shoff + item[0] * shent) for item in elf.sections.values()]
    end = 0
    for segment in sorted(loads, key=lambda item: (item['offset'], item['vaddr'])):
        off, vaddr, align = (segment[key] for key in ('offset', 'vaddr', 'align'))
        if end and off > end and align > PAGE:
            gap = off - end
            # File-backed non-LOAD contents and alignment-sensitive segments
            # cannot be attributed solely to this segment's p_align.
            has_data = any(s[1] != 8 and s[5] and s[4] < off and s[4] + s[5] > end for s in sections)
            section_alignment = max((s[8] for s in sections if s[1] != 8 and s[5]
                                    and s[2] & 2 and off <= s[4] < off + segment['filesz']), default=1)
            mandatory = (vaddr - end) % align
            reduced = (vaddr - end) % max(PAGE, section_alignment)
            zero = not any(data[end:off])
            if zero and not has_data and section_alignment < align and mandatory <= gap:
                recoverable = max(0, mandatory - reduced)
            else:
                recoverable = 0
            gaps.append(dict(start=end, end=off, zero_filled=zero, section_overlap=has_data,
                             max_section_alignment=section_alignment, recoverable=recoverable))
        end = max(end, off + segment['filesz'])
    return gaps


def dynamic(elf):
    def section(name):
        # objcopy --only-keep-debug retains allocated headers as NOBITS.
        entry = elf.sections.get(name)
        return elf.section_data(name) if entry and entry[1] != 8 else b''

    tags = defaultdict(list)
    for tag, val in struct.iter_unpack(elf.order + ('iI' if elf.bits == 32 else 'qQ'), section('.dynamic')):
        if tag == 0:
            break
        tags[tag].append(val)
    strings = section('.dynstr')

    def name(offset):
        return strings[offset:strings.index(0, offset)].decode(errors='replace')

    need, defs = {}, {}
    for sec in ('.gnu.version_r', '.gnu.version_d'):
        raw = section(sec)
        at = 0
        while at < len(raw):
            if sec.endswith('_r'):
                _, count, filename, aux, nxt = struct.unpack_from(elf.order + 'HHIII', raw, at)
                sub = at + aux
                for _ in range(count):
                    _, _, index, version, step = struct.unpack_from(elf.order + 'IHHII', raw, sub)
                    need[index & 0x7fff] = (name(filename), name(version))
                    sub += step
            else:
                _, _, index, _, _, aux, nxt = struct.unpack_from(elf.order + 'HHHHIII', raw, at)
                version, _ = struct.unpack_from(elf.order + 'II', raw, at + aux)
                defs[index & 0x7fff] = name(version)
            if not nxt:
                break
            at += nxt
    imports, exports = set(), set()
    versions = section('.gnu.version')
    fmt = elf.order + ('IIIBBH' if elf.bits == 32 else 'IBBHQQ')
    for i, item in enumerate(struct.iter_unpack(fmt, section('.dynsym'))):
        if elf.bits == 32:
            n, _, _, info, visibility, shndx = item
        else:
            n, info, visibility, shndx, _, _ = item
        if n == 0 or info >> 4 not in (1, 2, 10):
            continue
        index = struct.unpack_from(elf.order + 'H', versions, 2*i)[0] & 0x7fff if versions else 1
        if shndx == 0:
            provider, version = need.get(index, ('', ''))
            imports.add((name(n), version, provider))
        elif visibility & 3 in (0, 3):
            exports.add((name(n), defs.get(index, '')))
    return dict(needed=[name(n) for n in tags[1]], soname=name(tags[14][0]) if tags[14] else '',
                imports=sorted(imports), exports=sorted(exports), dynamic=bool(tags),
                init=bool(tags[12] or any(tags[27])), pie=any(v & 0x08000000 for v in tags[0x6ffffffb]),
                special=bool(tags[0x7fffffff] or tags[0x7ffffffd]))


def relr_encode(addresses, endian):
    """Canonical LLD-style address/31-bit bitmap packing for an ARM32 target set."""
    words = []
    todo = sorted(addresses)
    i = 0
    while i < len(todo):
        words.append(todo[i])
        base = todo[i] + 4
        i += 1
        while i < len(todo) and base <= todo[i] < base + 124:
            bitmap = 1
            while i < len(todo) and base <= todo[i] < base + 124:
                bitmap |= 1 << (1 + (todo[i] - base) // 4)
                i += 1
            words.append(bitmap)
            base += 124
    return b''.join(word.to_bytes(4, endian) for word in words)


def relative(elf, kind, writable, decoder):
    total = Counter()
    candidates = {}
    seen, duplicates = set(), set()
    if elf.machine != 40 or elf.bits != 32 or kind not in (2, 3):
        return dict(relative_bytes=0, eligible_relative_bytes=0, relr_encoded_bytes=0,
                    relative_entries=0, relr_entries=0)
    for index, typ, _, offset, size in elf.sections.values():
        if typ not in (4, 9):
            continue
        header = elf.unpack('HHIIIIIHHHHHH', 16)
        _, _, flags, _, _, _, _, _, _, entsize = elf.unpack(
            'IIIIIIIIII', header[5] + index * header[10])
        if not flags & 2 or not size:
            continue
        fmt = elf.order + ('IIi' if typ == 4 else 'II')
        if entsize != struct.calcsize(fmt):
            raise ValueError('invalid ARM dynamic relocation entry width')
        for address, info, *_ in struct.iter_unpack(fmt, elf.bytes_at(offset, size)):
            if info & 255 != RELATIVE:
                continue
            total['bytes'] += entsize
            total['entries'] += 1
            # ARM REL provides an implicit stored addend. Keep RELA, repeated,
            # unaligned and non-writable records outside the packable subtotal.
            if address in seen:
                duplicates.add(address)
            seen.add(address)
            if typ == 9 and info >> 8 == 0 and address % 4 == 0 and any(
                    p['vaddr'] <= address <= p['vaddr'] + p['memsz'] - 4 for p in writable):
                candidates[address] = entsize
    for address in duplicates:
        candidates.pop(address, None)
    packed = relr_encode(candidates, elf.endian)
    if set(decoder(packed, elf.endian)) != candidates.keys():
        raise ValueError('RELR round-trip mismatch')
    return dict(relative_bytes=total['bytes'], eligible_relative_bytes=sum(candidates.values()),
                relr_encoded_bytes=len(packed), relative_entries=total['entries'],
                relr_entries=len(candidates))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('work', 'local', 'image-tools'):
        parser.add_argument(f'--{key}', type=Path, required=True)
    args = parser.parse_args()
    work, local = args.work.resolve(), args.local.resolve()
    image_dir = work / 'images'
    name = inputs['IMAGE_NAME']
    receipts = inputs['image_receipt'](work)
    where = Path(mkdtemp(prefix='partitions-', dir=work))
    sys.path.insert(0, str(args.image_tools.resolve() / 'share/tizen-lld-verify'))
    from scan_images import scan_elf
    decoder = runpy.run_path(str(ROOT / 'experiments/reloc_dirty_page_census_2026_12_10/census.py'))['decode_relr']
    files, packages = (image_dir / (name + suffix) for suffix in ('.files', '.packages'))
    fs_owner, package_manifest = manifests(files, packages)
    with ExitStack() as stack:
        entries, metadata = scan(image_dir/(name+'.tar.gz'), image_dir/'SHA256SUMS',
                                 files, packages, where, stack)
        missing = {alias for path, entry in entries.items() if not entry.owner
                   for alias in (*entry.aliases, *('/usr'+path, path.removeprefix('/usr')))}
        rpm_info, fallback = inputs['ownership'](work, missing, package_manifest)
        rows, facts = [], {}
        for path, entry in sorted(entries.items()):
            data = entry.read()
            elf = Elf(data)
            kind, segments, shoff, shent = headers(elf, elf.bits)
            loads = [p for p in segments if p['type'] == 1]
            dyn = dynamic(elf)
            match = entry.owner
            origin = 'image.files'
            if not match:
                names = set(entry.aliases) | {'/usr'+path, path.removeprefix('/usr')}
                matches = (set().union(*(fallback[n] for n in names)) |
                           {fs_owner[n] for n in names if n in fs_owner})
                if len(matches) == 1:
                    match, = matches
                    origin = 'installed filelists or usr alias'
                else:
                    origin = 'AMBIGUOUS' if matches else 'UNKNOWN'
            choices = rpm_info.get(match, [])
            # If both repositories publish byte-identical RPMs, retain the
            # repository whose VCS namespace actually owns the package.
            pkg = choices[0] if len(choices) == 1 or (choices and len(
                {r['rpm_sha256'] for r in choices}) == 1) else {}
            if match and not pkg:
                source = package_manifest.get(match, ('', ''))[1]
                pkg = dict(rpm=match, version=package_manifest.get(match, ('', ''))[0],
                           vcs=source, source_package=source.split('#')[0].rsplit('/', 1)[-1])
            original = scan_elf(io.BytesIO(data))
            if original[6] != entry.sha256:
                raise ValueError('inventory SHA disagreement')
            relro = any(p['type'] == 0x6474e552 for p in segments)
            gaps = align_gaps(data, loads, elf, shoff, shent)
            debug_copy = elf.sections.get('.text', (0, 0))[1] == 8 and '/lib/debug/' in path
            category = ('debug-copy' if debug_copy else
                        'kernel-module' if kind == 1 and path.endswith('.ko') else
                        'executable' if kind == 2 or dyn['pie'] or any(p['type'] == 3 for p in segments) else
                        'DSO' if kind == 3 else 'relocatable' if kind == 1 else 'other')
            row = dict(path=path, partition=Path(entry.fs.file.name).stem,
                       sha256=entry.sha256, elf_bytes=len(data), arch=elf.machine, bits=elf.bits,
                       type=category, image_rpm=match, owner_basis=origin,
                       repository=pkg.get('repository', ''), rpm=pkg.get('rpm', ''),
                       version=pkg.get('version', ''), vcs=pkg.get('vcs', ''),
                       source_package=pkg.get('source_package', ''), rpm_url=pkg.get('rpm_url', ''),
                       rpm_sha256=pkg.get('rpm_sha256', ''), marker=original[2], marker_evidence=original[3],
                       load_flags=original[9], relro_delta=original[10], version_parent=original[11],
                       max_align=max((p['align'] for p in loads), default=0), relro=relro,
                       sysv_hash_bytes=elf.sections.get('.hash', (0, 0, 0, 0, 0))[4],
                       gnu_hash=('.gnu.hash' in elf.sections), has_relr='.relr.dyn' in elf.sections,
                       alignment_bytes=0 if debug_copy else sum(x['recoverable'] for x in gaps),
                       **relative(elf, kind, [p for p in loads if p['flags'] & 2], decoder))
            rows.append(row)
            facts[path] = dict(dyn, aliases=entry.aliases, gaps=gaps)
        modules = []
        for fs in {entry.fs for entry in entries.values()}:
            modules.extend(path for path, inode in fs.walk()
                           if inode['mode'] & 0xf000 == 0x8000
                           and path.endswith(('.ko.xz', '.ko.gz', '.ko.zst')))
    for part in where.glob('*.img'):
        receipts[part.name] = dict(sha256=inputs['sha256'](part), bytes=part.stat().st_size)
    inputs['save_json'](local/'image-inputs.json', dict(receipts=receipts, metadata=metadata,
                                                       compressed_modules=modules))
    inputs['save_csv'](local / 'elf-index.csv', rows)
    with gzip.open(work / 'elf-facts.json.gz', 'wt', compresslevel=3) as stream:
        json.dump(facts, stream)
    print('ELF inventory:', len(rows), dict(Counter(r['type'] for r in rows)),
          'unmapped RPMs:', sum(not r['image_rpm'] for r in rows),
          'compressed modules:', len(modules), flush=True)


if __name__ == '__main__':
    main()
