#!/usr/bin/env python3
"""Synthetic-only: mark a direct-call target as address-insignificant."""
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
src = HERE / "throw-test.o"
dst = HERE / "throw-test-nosig.o"
d = bytearray(src.read_bytes())
shoff = struct.unpack_from("<I", d, 0x20)[0]
entsize, count, names_idx = struct.unpack_from("<HHH", d, 0x2e)
sections = [struct.unpack_from("<10I", d, shoff + i * entsize) for i in range(count)]
names_off = sections[names_idx][4]
def name(sec):
    i = names_off + sec[0]
    return d[i:d.index(0, i)].decode()
addrsig = next(s for s in sections if name(s) == ".llvm_addrsig")
symtab = next(s for s in sections if s[1] == 2)
strings = sections[symtab[6]]
symbols = {}
for index, off in enumerate(range(symtab[4], symtab[4] + symtab[5], 16)):
    noff = struct.unpack_from("<I", d, off)[0]
    start = strings[4] + noff
    end = d.index(0, start)
    symbols[d[start:end].decode()] = index
good = symbols["good"]
replacement = symbols["__cxa_allocate_exception"]
assert good < 128 and replacement < 128
off = addrsig[4]
end = off + addrsig[5]
assert d[off:end].count(good) == 1
assert replacement in d[off:end]
d[off:end] = d[off:end].replace(bytes([good]), bytes([replacement]))
dst.write_bytes(d)
print(f"replaced address-significance index {good} with duplicate {replacement}")
