"""Parameterization of the 2026-12-03 fold and EHABI signature checks."""

from bisect import bisect_right
from collections import Counter, defaultdict
import struct
import subprocess

from elf_image import Elf


def function_symbols(path, readelf, text_index):
    output = subprocess.check_output([readelf, '-Ws', str(path)], text=True)
    names = defaultdict(list)
    symtab = False
    for line in output.splitlines():
        if line.startswith('Symbol table '):
            symtab = line.startswith("Symbol table '.symtab'")
        if not symtab:
            continue
        fields = line.split(maxsplit=7)
        if len(fields) != 8 or fields[3] != 'FUNC' or fields[6] != str(text_index):
            continue
        address, size = int(fields[1], 16), int(fields[2])
        if address and size:
            names[fields[7]].append((address, size))
    if not names and "Symbol table '.symtab'" not in output:
        raise ValueError('debuginfo has no .symtab')
    return names


def fold_groups(a, b):
    """Unique names in each .text, grouped by new shared B addresses."""
    by_address = defaultdict(list)
    for name in sorted(a.keys() & b.keys()):
        if len(a[name]) == len(b[name]) == 1:
            by_address[b[name][0][0]].append(name)
    for address, names in sorted(by_address.items()):
        baseline = sorted({a[name][0][0] for name in names})
        if len(baseline) >= 2:
            yield dict(b_address=hex(address), names=len(names),
                       a_addresses=' '.join(hex(value) for value in baseline),
                       b_symbol_sizes=' '.join(str(b[name][0][1]) for name in names),
                       symbols=' | '.join(names))


def prel31(word, place):
    offset = word & 0x7fffffff
    if offset & 0x40000000:
        offset -= 0x80000000
    return (place + offset) & 0xffffffff


class Ehabi:
    def __init__(self, data):
        self.elf = Elf(data)
        if (self.elf.machine, self.elf.bits, self.elf.endian) != (40, 32, 'little'):
            raise ValueError('12-03 method requires little-endian ARM ELF32')
        if '.ARM.exidx' not in self.elf.sections:
            raise ValueError('no .ARM.exidx')
        _, _, address, _, size = self.elf.sections['.ARM.exidx']
        if not size or size % 8:
            raise ValueError('invalid .ARM.exidx size')
        self.entries = sorted((prel31(self.read(place, 4), place), place,
                               self.read(place + 4, 4))
                              for place in range(address, address + size, 8))
        self.starts = [entry[0] for entry in self.entries]

    def read(self, addr, size):
        for base, offset, filesz in self.elf.loads:
            if base <= addr and addr + size <= base + filesz:
                return int.from_bytes(self.elf.bytes_at(offset + addr - base, size), 'little')
        raise ValueError(f'EHABI address outside a file-backed LOAD: {addr:#x}')

    def leb(self, addr, signed=False):
        value = 0
        for shift in range(0, 70, 7):
            byte = self.read(addr, 1)
            addr += 1
            value |= (byte & 0x7f) << shift
            if not byte & 0x80:
                if signed and byte & 0x40:
                    value -= 1 << (shift + 7)
                return value, addr
        raise ValueError('overlong LEB128')

    def encoded(self, encoding, addr):
        fmt = encoding & 0x0f
        if fmt == 1:
            return self.leb(addr)
        if fmt in (0, 3, 11):
            word = self.read(addr, 4)
            if fmt == 11 and word & 0x80000000:
                word -= 1 << 32
            return word, addr + 4
        raise ValueError(f'unsupported LSDA call-site encoding: {encoding:#x}')

    def actions(self, pointer, tt_base, tt_enc):
        chain = []
        for _ in range(64):
            index, nxt = self.leb(pointer, signed=True)
            offset, _ = self.leb(nxt, signed=True)
            if index > 0:
                if tt_base is None or tt_enc & 0x0f not in (0, 3, 11):
                    raise ValueError(f'unsupported LSDA type-table encoding: {tt_enc:#x}')
                address = tt_base - 4 * index
                word = self.read(address, 4)
                if tt_enc & 0x70 == 0x10:
                    target = (address + word) & 0xffffffff
                elif tt_enc & 0x70 == 0:
                    target = ('abs', word)
                else:
                    raise ValueError(f'unsupported LSDA type-table addressing: {tt_enc:#x}')
                chain.append(('catch', target))
            elif index < 0:
                # Keep the 12-03 raw specification marker.
                chain.append(('spec', index))
            else:
                chain.append(('cleanup',))
            if offset == 0:
                return tuple(chain)
            pointer = nxt + offset
        raise ValueError('unterminated LSDA action chain')

    def lsda(self, addr):
        lp_enc = self.read(addr, 1)
        if lp_enc != 0xff:
            raise ValueError('unsupported LSDA LPStart')
        tt_enc = self.read(addr + 1, 1)
        addr += 2
        tt_base = None
        if tt_enc != 0xff:
            offset, addr = self.leb(addr)
            tt_base = addr + offset
        cs_enc = self.read(addr, 1)
        length, addr = self.leb(addr + 1)
        end = addr + length
        self.read(end - 1, 1)
        sites = []
        while addr < end:
            start, addr = self.encoded(cs_enc, addr)
            length, addr = self.encoded(cs_enc, addr)
            landing, addr = self.encoded(cs_enc, addr)
            action, addr = self.leb(addr)
            if addr > end:
                raise ValueError('truncated LSDA call-site record')
            chain = self.actions(end + action - 1, tt_base, tt_enc) if action else ()
            sites.append((start, length, landing, chain))
        return lp_enc, tt_enc, cs_enc, tuple(sites)

    def entry(self, addr):
        index = bisect_right(self.starts, addr & ~1) - 1
        if index < 0:
            raise ValueError('no covering .ARM.exidx entry')
        return self.entries[index][1:]

    def survivor_kind(self, addr):
        _, word = self.entry(addr)
        if word == 1:
            return 'CANTUNWIND'
        return 'INLINE' if word & 0x80000000 else 'EXTAB'

    def signature(self, addr):
        place, word = self.entry(addr)
        if word == 1:
            return ('CANTUNWIND',)
        if word & 0x80000000:
            return ('INLINE', word)
        extab = prel31(word, place + 4)
        first = self.read(extab, 4)
        if first & 0x80000000:
            index = (first >> 24) & 0xf
            count = 0 if index == 0 else (first >> 16) & 0xff
            return 'EXTAB_COMPACT', tuple(self.read(extab + 4 * j, 4) for j in range(count + 1))
        personality = prel31(first, extab)
        count = self.read(extab + 4, 4) >> 24
        ops = tuple(self.read(extab + 4 + 4 * j, 4) for j in range(count + 1))
        return 'EXTAB_GENERIC', personality, ops, self.lsda(extab + 4 + 4 * (count + 1))


def compare_groups(groups, baseline, candidate):
    failures = (ValueError, struct.error)
    try:
        before = Ehabi(baseline)
        error = ''
    except failures as exc:
        before, error = None, str(exc)
    try:
        after = Ehabi(candidate)
    except failures:
        after = None
    for group in groups:
        addresses = [int(addr, 16) for addr in group['a_addresses'].split()]
        signatures, kinds, reasons = set(), Counter(), set()
        if before is None:
            reasons.add(error)
        else:
            for address in addresses:
                try:
                    signature = before.signature(address)
                except failures as exc:
                    reasons.add(str(exc))
                else:
                    signatures.add(signature)
                    kinds[signature[0]] += 1
        try:
            survivor = after.survivor_kind(int(group['b_address'], 16)) if after else ''
        except failures:
            survivor = ''
        if reasons:
            status, reason = 'UNPARSEABLE', '; '.join(sorted(reasons))
        elif len(signatures) == 1:
            status, reason = 'SAME', 'baseline members have the same unwind signature'
        else:
            status, reason = 'DIFFERENT', 'baseline members have different unwind signatures'
        yield dict(b_address=group['b_address'], status=status, reason=reason,
                   baseline_addresses=len(addresses), distinct_signatures=len(signatures),
                   kinds=';'.join(f'{key}={count}' for key, count in sorted(kinds.items())),
                   b_survivor_kind=survivor)
