"""Read the ELF data needed by the offline Orderfile validator."""

from dataclasses import dataclass
from mmap import ACCESS_READ, mmap
from pathlib import Path
from struct import Struct, calcsize
from zlib import crc32


@dataclass(frozen=True)
class Section:
    name: str
    kind: int
    flags: int
    address: int
    offset: int
    size: int
    link: int
    info: int
    entry_size: int


@dataclass(frozen=True)
class Symbol:
    name: str
    value: int
    size: int
    section: int
    type: int
    binding: int


class ELF:
    def __init__(self, path: Path):
        with path.open("rb") as stream:
            self.data = mmap(stream.fileno(), 0, access=ACCESS_READ)
        if (len(self.data) < 16 or self.data[:4] != b"\x7fELF"
                or self.data[4] not in (1, 2) or self.data[5] not in (1, 2)
                or self.data[6] != 1):
            raise ValueError(f"Unsupported ELF header: {path}")
        self.is_64 = self.data[4] == 2
        self.endian = "<" if self.data[5] == 1 else ">"
        header = self.unpack("HHIQQQIHHHHHH" if self.is_64 else "HHIIIIIHHHHHH", 16)
        (self.type, self.machine, _, _, phoff, shoff, _, _, phsize, phnum,
         shsize, shnum, shnames) = header
        shformat = "IIQQQQIIQQ" if self.is_64 else "IIIIIIIIII"
        if shoff:
            if shsize < calcsize(self.endian + shformat):
                raise ValueError("Invalid ELF section entry size")
            zero = self.unpack(shformat, shoff)
            shnum = shnum or zero[5]
            shnames = zero[6] if shnames == 0xFFFF else shnames
            phnum = zero[7] if phnum == 0xFFFF else phnum
            self.slice(shoff, shnum * shsize)
        elif shnum or shnames or phnum == 0xFFFF:
            raise ValueError("ELF extended header indexes require section zero")
        rows = [self.unpack(shformat, shoff + i * shsize) for i in range(shnum)]
        if shnames:
            if shnames >= len(rows) or rows[shnames][1] != 3:
                raise ValueError("Invalid ELF section name table")
            names = self.slice(rows[shnames][4], rows[shnames][5])
        else:
            names = b"\x00"
        self.sections = [Section(self.string(names, name), kind, flags, address,
                                 offset, size, link, info, entsize)
                         for name, kind, flags, address, offset, size, link,
                         info, _, entsize in rows]
        self.exec_segments = []
        notes = [(section.offset, section.size) for section in self.sections if section.kind == 7]
        phformat = "IIQQQQQQ" if self.is_64 else "IIIIIIII"
        if phnum and phsize < calcsize(self.endian + phformat):
            raise ValueError("Invalid ELF program entry size")
        self.slice(phoff, phnum * phsize)
        for i in range(phnum):
            row = self.unpack(phformat, phoff + i * phsize)
            if self.is_64:
                kind, flags, offset, address, _, filesz, _, _ = row
            else:
                kind, offset, address, _, filesz, _, flags, _ = row
            if kind == 1 and flags & 1 and filesz:
                self.slice(offset, filesz)
                self.exec_segments.append((address, offset, filesz))
            if kind == 4 and filesz:
                notes.append((offset, filesz))
        self.build_id = self.read_build_id(notes)
        self.debuglink = self.read_debuglink()

    def unpack(self, fmt, offset):
        parser = Struct(self.endian + fmt)
        if offset < 0 or offset + parser.size > len(self.data):
            raise ValueError("ELF data is truncated")
        return parser.unpack_from(self.data, offset)

    def slice(self, offset, size):
        if offset < 0 or size < 0 or offset + size > len(self.data):
            raise ValueError("ELF data is truncated")
        return self.data[offset:offset + size]

    @staticmethod
    def string(table, start):
        end = table.find(b"\x00", start)
        if not 0 <= start <= end:
            raise ValueError("Invalid ELF string offset")
        return table[start:end].decode("utf-8", "surrogateescape")

    def read_build_id(self, notes):
        ids = set()
        for offset, size in set(notes):
            note = self.slice(offset, size)
            reader = Struct(self.endian + "III")
            index = 0
            while index + reader.size <= len(note):
                namesz, descsz, kind = reader.unpack_from(note, index)
                index += reader.size
                name = note[index:index + namesz]
                index += (namesz + 3) & ~3
                if index + descsz > len(note):
                    raise ValueError("Truncated ELF note")
                if kind == 3 and name == b"GNU\x00" and descsz:
                    ids.add(note[index:index + descsz].hex())
                index += (descsz + 3) & ~3
        if len(ids) > 1:
            raise ValueError("Conflicting GNU Build IDs")
        return next(iter(ids), None)

    def read_debuglink(self):
        for section in self.sections:
            if section.name == ".gnu_debuglink":
                data = self.slice(section.offset, section.size)
                name = self.string(data, 0)
                offset = (data.index(b"\x00") + 4) & ~3
                if offset + 4 != len(data):
                    raise ValueError("Invalid .gnu_debuglink")
                return name, Struct(self.endian + "I").unpack_from(data, offset)[0]
        return None

    def verify_debug(self, debug):
        if (self.is_64, self.endian, self.machine, self.type) != (
                debug.is_64, debug.endian, debug.machine, debug.type):
            raise ValueError("ELF/debuginfo target mismatch")
        checks = []
        if self.build_id and debug.build_id:
            if self.build_id != debug.build_id:
                raise ValueError("ELF/debuginfo Build ID mismatch")
            checks.append("gnu_build_id")
        if self.debuglink:
            if crc32(debug.data) != self.debuglink[1]:
                raise ValueError("ELF/debuginfo debuglink CRC mismatch")
            checks.append("gnu_debuglink_crc")
        if not checks:
            raise ValueError("Matched Build ID or debuglink CRC required for debuginfo")
        return checks

    def symbols(self, dynamic=False, wanted=None):
        kind = 11 if dynamic else 2
        tables = [i for i, s in enumerate(self.sections) if s.kind == kind]
        if not tables:
            return None
        return [symbol for index in tables for symbol in self.indexed_symbols(index, wanted).values()
                if symbol.name]

    def indexed_symbols(self, index, wanted=None):
        if not 0 < index < len(self.sections) or self.sections[index].kind not in (2, 11):
            raise ValueError("Invalid ELF symbol table index")
        table = self.sections[index]
        symbols = []
        layout = self.endian + ("IBBHQQ" if self.is_64 else "IIIBBH")
        size = calcsize(layout)
        if (not table.link or table.link >= len(self.sections)
                or self.sections[table.link].kind != 3
                or table.entry_size < size or table.size % table.entry_size):
            raise ValueError("Malformed ELF symbol table")
        strings = self.sections[table.link]
        data = self.slice(strings.offset, strings.size)
        count = table.size // table.entry_size
        self.slice(table.offset, table.size)
        extended = next((s for s in self.sections if s.kind == 18 and s.link == index), None)
        for i in range(count):
            row = self.unpack(layout[1:], table.offset + i * table.entry_size)
            if self.is_64:
                name, info, _, ndx, value, length = row
            else:
                name, value, length, info, _, ndx = row
            name = self.string(data, name)
            if wanted is not None and name not in wanted:
                continue
            if ndx == 0xFFFF:
                if not extended or extended.size < (i + 1) * 4:
                    raise ValueError("Missing extended ELF symbol section index")
                ndx = self.unpack("I", extended.offset + i * 4)[0]
                if not 0 < ndx < len(self.sections):
                    raise ValueError("Invalid extended ELF symbol section index")
            elif ndx >= 0xFF00:
                ndx = -ndx
            elif ndx >= len(self.sections):
                raise ValueError("Invalid ELF symbol section index")
            symbols.append((i, Symbol(name, value, length, ndx, info & 15, info >> 4)))
        return dict(symbols)

    def code_address(self, symbol):
        # ELF ARM uses bit 0 as a Thumb state flag on STT_FUNC.
        return symbol.value & ~1 if self.machine == 40 and symbol.type == 2 else symbol.value

    def code_range(self, symbol, target):
        if not 0 < symbol.section < len(self.sections) or not symbol.size:
            return None
        section = self.sections[symbol.section]
        address = self.code_address(symbol)
        end = address + symbol.size
        if self.type not in (2, 3) or symbol.type not in (2, 10) or section.flags & 6 != 6:
            return None
        # A detached debug ELF can describe code as NOBITS.
        if not any(s.name == section.name and s.flags & 6 == 6 and s.kind != 8
                   and s.address <= address < end <= s.address + s.size
                   for s in target.sections):
            return None
        return address, end

    def file_ranges(self, start, end):
        """Map file-backed executable bytes, allowing partial PT_LOAD coverage."""
        for address, offset, length in self.exec_segments:
            low, high = max(start, address), min(end, address + length)
            if low < high:
                yield offset + low - address, offset + high - address
