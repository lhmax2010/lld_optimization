#!/usr/bin/env python3
"""Exact GStreamer R0 replay, then one LLD segment-layout option per DSO."""
import argparse
import csv
import hashlib
import importlib.util
from pathlib import Path
import struct
import sys


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def security(path):
    data = path.read_bytes()
    phoff = struct.unpack_from('<I', data, 28)[0]
    shoff = struct.unpack_from('<I', data, 32)[0]
    phsize, phnum, shsize, shnum, shstrndx = struct.unpack_from('<HHHHH', data, 42)
    phdrs = [struct.unpack_from('<IIIIIIII', data, phoff + i * phsize) for i in range(phnum)]
    loads = tuple(p[6] for p in phdrs if p[0] == 1)
    stack = tuple(p[6] for p in phdrs if p[0] == 0x6474e551)
    relro = tuple((p[2], p[5]) for p in phdrs if p[0] == 0x6474e552)
    sections = [struct.unpack_from('<IIIIIIIIII', data, shoff + i * shsize) for i in range(shnum)]
    shstr = sections[shstrndx]
    names = data[shstr[4]:shstr[4] + shstr[5]]
    protected = []
    for section in sections:
        if not section[5] or (section[2] & 3) != 3:
            continue
        begin = section[0]
        name = names[begin:names.find(b'\0', begin)].decode(errors='replace')
        if name == '.relro_padding':
            continue  # LLD-generated padding, not protected program content.
        inside = any(start <= section[3] and section[3] + section[5] <= start + size for start, size in relro)
        protected.append((name, section[1], section[5], inside))
    dynamic = [p for p in phdrs if p[0] == 2]
    flags = {}
    for p in dynamic:
        for at in range(p[1], p[1] + p[4], 8):
            tag, val = struct.unpack_from('<II', data, at)
            if tag == 0:
                break
            flags[tag] = val
    bind_now = 24 in flags or bool(flags.get(30, 0) & 8) or bool(flags.get(0x6ffffffb, 0) & 1)
    textrel = 22 in flags or bool(flags.get(30, 0) & 4)
    return dict(load_flags=loads, stack_flags=stack, relro_present=bool(relro),
                writable_section_protection=tuple(sorted(protected)),
                bind_now=bind_now, textrel=textrel,
                wx_load=any((f & 3) == 3 for f in loads),
                relro_pages=sum((a + n + 4095) // 4096 - a // 4096 for a, n in relro))


def main():
    p = argparse.ArgumentParser()
    for x in ('root', 'trace', 'cwd', 'manifest', 'results', 'repo'):
        p.add_argument('--' + x, required=True)
    p.add_argument('--targets', nargs='+', required=True)
    a = p.parse_args()
    sys.dont_write_bytecode = True
    repo = Path(a.repo)
    def load(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    replay = load('replay', repo/'experiments/r2_2026_12_10/relink_shared_helpers.py')
    census = load('census', repo/'experiments/rt2_device_2026_12_10/rt2c_census.py')
    layout = load('layout', repo/'experiments/runtime_writable_page_attribution_2026_12_11/analyze.py')
    links = replay.links(Path(a.trace))
    identities = {r['target']: r for r in csv.DictReader(Path(a.manifest).open())}
    output = Path(a.results)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for target in a.targets:
        original = Path(a.root) / a.cwd.lstrip('/') / target
        row = dict(target=target, status='UNKNOWN')
        if target not in links or target not in identities or not original.is_file():
            row['status'] = 'INPUT_MISSING'; rows.append(row); continue
        expected = identities[target]['original_sha256']
        if sha(original) != expected:
            row['status'] = 'ORIGINAL_SHA_MISMATCH'; rows.append(row); continue
        argv = links[target][1:]
        result_dir = output / hashlib.sha256(target.encode()).hexdigest()[:16]
        result_dir.mkdir(exist_ok=True)
        rc = replay.invoke(Path(a.root), a.cwd, result_dir, argv, 'R0')
        r0 = result_dir/'R0.elf'
        if rc != 0 or not r0.is_file() or sha(r0) != expected:
            row['status'] = 'R0_MISMATCH'; row['r0_exit'] = rc
            rows.append(row); continue
        candidate_argv = argv + ['-z', 'separate-loadable-segments']
        rc = replay.invoke(Path(a.root), a.cwd, result_dir, candidate_argv, 'R1')
        r1 = result_dir/'R1.elf'
        if rc != 0 or not r1.is_file():
            row['status'] = 'CANDIDATE_LINK_FAILED'; row['candidate_exit'] = rc
            rows.append(row); continue
        l0, l1 = layout.elf_layout(r0), layout.elf_layout(r1)
        s0, s1 = security(r0), security(r1)
        e0, e1 = census.elf_census(r0), census.elf_census(r1)
        security_equal = all(s0[k] == s1[k] for k in ('load_flags', 'stack_flags', 'relro_present',
                                                    'writable_section_protection', 'bind_now', 'textrel', 'wx_load'))
        relocation_count_equal = all(e0[k] == e1[k] for k in ('relative_targets', 'symbol_targets',
                                                              'jump_targets', 'other_targets',
                                                              'duplicate_targets', 'out_of_writable_targets'))
        status = ('SECURITY_CHANGED_REJECT' if not security_equal else
                  'RELOCATION_COUNT_CHANGED_REJECT' if not relocation_count_equal else 'ACCEPTED')
        row.update(status=status,
                   r0_exact=True, original_sha256=expected, candidate_sha256=sha(r1),
                   elf_bytes_r0=r0.stat().st_size, elf_bytes_r1=r1.stat().st_size,
                   writable_pages_r0=l0['writable_pages'], writable_pages_r1=l1['writable_pages'],
                   eager_relocation_pages_r0=e0['eager_relocation_pages'],
                   eager_relocation_pages_r1=e1['eager_relocation_pages'],
                   relative_targets_r0=e0['relative_targets'],
                   relative_targets_r1=e1['relative_targets'],
                   symbol_targets_r0=e0['symbol_targets'],
                   symbol_targets_r1=e1['symbol_targets'],
                   duplicate_targets_r0=e0['duplicate_targets'],
                   duplicate_targets_r1=e1['duplicate_targets'],
                   outside_targets_r0=e0['out_of_writable_targets'],
                   outside_targets_r1=e1['out_of_writable_targets'],
                   relro_end_padding_r0=l0['relro_end_padding_bytes'],
                   relro_end_padding_r1=l1['relro_end_padding_bytes'],
                   security_equal=security_equal,
                   relocation_count_equal=relocation_count_equal,
                   load_flags_r0=str(s0['load_flags']), load_flags_r1=str(s1['load_flags']),
                   relro_pages_r0=s0['relro_pages'], relro_pages_r1=s1['relro_pages'])
        rows.append(row)
        print(target, row['status'], row.get('writable_pages_r0'), row.get('writable_pages_r1'), flush=True)
    with (output/'results.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)), lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
    print('processed', len(rows), 'accepted', sum(r['status'] == 'ACCEPTED' for r in rows))


if __name__ == '__main__':
    main()
