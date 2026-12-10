#!/usr/bin/env python3
"""Conservatively recognize same symbolic branch targets after relocation."""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess


INSTRUCTION = re.compile(r'^\s*([0-9a-f]+):\s+(.+)$')
TARGET = re.compile(r'0x[0-9a-f]+\s+(?=<[^>]+>)')
BRANCH_IMMEDIATE = re.compile(r'\s+@ imm = #0x[0-9a-f]+')


def disassemble(tool_root, elf, output):
    cmd = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
           '--unshare-net', '--ro-bind', str(tool_root.resolve()), '/',
           '--tmpfs', '/var/tmp', '--ro-bind', str(elf.resolve()), '/var/tmp/input.elf',
           '--proc', '/proc', '--dev', '/dev', '/emul/usr/bin/llvm-objdump',
           '-d', '--section=.text', '--no-show-raw-insn', '--symbolize-operands',
           '/var/tmp/input.elf']
    with output.open('wb') as stream:
        result = subprocess.run(cmd, stdout=stream, stderr=subprocess.PIPE, timeout=600)
    if result.returncode:
        raise RuntimeError(f'objdump failed: {result.returncode}')


def instructions(path):
    addresses, values = [], []
    with path.open(errors='replace') as stream:
        for line in stream:
            match = INSTRUCTION.match(line)
            if match:
                addresses.append(int(match[1], 16))
                values.append(match[2].strip())
    return addresses, values


def normalized(text):
    # Only an explicitly symbolized PC target is eligible for normalization.
    # Constant immediates and anonymous branch targets remain untouched.
    if '<' not in text or '>' not in text:
        return text
    text = TARGET.sub('', text)
    text = BRANCH_IMMEDIATE.sub('', text)
    return text


def excerpt(addresses, values, start, size):
    lo, hi = bisect_left(addresses, start), bisect_left(addresses, start + size)
    if lo == hi or addresses[lo] != start:
        return None
    return values[lo:hi]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--per-symbol', type=Path, required=True)
    p.add_argument('--tool-root', type=Path, required=True)
    p.add_argument('--elf-pair', nargs=2, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(a.per_symbol.open()))
    selected = []
    pair_counts = {}
    for left, right in a.elf_pair:
        name = Path(left).name + ' / ' + Path(right).name
        paths = []
        for label, elf in [('left', left), ('right', right)]:
            output = a.output / (hashlib.sha256(str(elf).encode()).hexdigest()[:12] + '.disasm.local.txt')
            disassemble(a.tool_root, Path(elf), output)
            paths.append(output)
        first, second = instructions(paths[0]), instructions(paths[1])
        counts = Counter()
        for row in rows:
            if row['pair'] != name:
                continue
            if row['class'] != 'UNRESOLVED_BYTE_DIFFERENCE':
                counts[row['class']] += 1
                continue
            if row['left_size'] != row['right_size']:
                continue
            x = excerpt(*first, int(row['left_addr']), int(row['left_size']))
            y = excerpt(*second, int(row['right_addr']), int(row['right_size']))
            if x is None or y is None or len(x) != len(y):
                cls = 'DISASSEMBLY_UNAVAILABLE'
            elif x != y and [normalized(v) for v in x] == [normalized(v) for v in y]:
                cls = 'SAME_SYMBOLIC_PC_TARGETS'
            else:
                cls = 'UNRESOLVED_BYTE_DIFFERENCE'
            counts[cls] += 1
            if cls == 'SAME_SYMBOLIC_PC_TARGETS':
                selected.append({'pair': name, 'symbol': row['symbol'],
                                 'function_size': row['left_size'], 'class': cls})
        pair_counts[name] = dict(counts)
        del first, second
    with (a.output / 'same-symbolic-targets.local.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['pair', 'symbol', 'function_size', 'class'],
                                lineterminator='\n')
        writer.writeheader()
        writer.writerows(selected)
    summary = {'counts': pair_counts, 'same_symbolic_target_rows': len(selected),
               'same_symbolic_target_csv_sha256': hashlib.sha256(
                   (a.output / 'same-symbolic-targets.local.csv').read_bytes()).hexdigest()}
    (a.output / 'pc-relative-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
