#!/usr/bin/env python3
"""Construct bounded ELF32 ARM offset/RELA negative inputs for a lit test."""
import struct
import sys
from pathlib import Path


def main():
    src, dst = map(Path, sys.argv[1:])
    data = bytearray(src.read_bytes())
    if data[:6] != b'\x7fELF\x01\x01' or struct.unpack_from('<H', data, 18)[0] != 40:
        raise SystemExit('expected ELF32 little-endian ARM')
    shoff = struct.unpack_from('<I', data, 32)[0]
    entsize, count, strings_index = struct.unpack_from('<HHH', data, 46)
    if entsize != 40:
        raise SystemExit('unexpected ELF32 section header size')

    def header(index):
        return list(struct.unpack_from('<IIIIIIIIII', data, shoff + index * entsize))

    shstr = header(strings_index)
    names = data[shstr[4]:shstr[4] + shstr[5]]
    sections = {}
    for index in range(count):
        h = header(index)
        name = bytes(names[h[0]:]).split(b'\0', 1)[0].decode()
        sections[name] = (index, h)

    # Change only the implicit addend of the exidx pointer to its extab table.
    _, exidx = sections['.ARM.exidx.text.offset_b']
    if struct.unpack_from('<I', data, exidx[4] + 4)[0] != 0:
        raise SystemExit('unexpected original extab addend')
    struct.pack_into('<I', data, exidx[4] + 4, 4)

    # Append well-formed SHT_RELA entries; the existing section-header table
    # remains at its original offset and the section data may follow it.
    index, rel = sections['.rel.ARM.exidx.text.rela_b']
    if rel[1] != 9 or rel[5] % 8:
        raise SystemExit('expected SHT_REL entries')
    new = bytearray()
    for pos in range(rel[4], rel[4] + rel[5], 8):
        offset, info = struct.unpack_from('<II', data, pos)
        new.extend(struct.pack('<IIi', offset, info, 0))
    appended = len(data)
    data.extend(new)
    rel[1], rel[4], rel[5], rel[9] = 4, appended, len(new), 12
    struct.pack_into('<IIIIIIIIII', data, shoff + index * entsize, *rel)
    dst.write_bytes(data)


if __name__ == '__main__':
    main()
