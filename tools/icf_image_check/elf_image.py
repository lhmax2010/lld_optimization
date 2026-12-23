"""Read only the image partitions and ELF fields used by the P0 comparison."""

from collections import defaultdict
from dataclasses import dataclass
import hashlib
from pathlib import Path
import posixpath
import re
import shutil
import struct
import tarfile

from ext4_ro import Ext4

METRICS = ('elf_bytes', 'text_bytes', 'extab_bytes', 'exidx_bytes', 'pt_load_bytes')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class Elf:
    """Header, section and PT_LOAD subset of the Phase 4A ELF parser."""

    def __init__(self, data):
        if data[:4] != b'\x7fELF' or data[4] not in (1, 2) or data[5] not in (1, 2):
            raise ValueError('invalid ELF identification')
        self.data = data
        self.bits = 32 if data[4] == 1 else 64
        self.endian = 'little' if data[5] == 1 else 'big'
        is32 = self.bits == 32
        self.order = '<' if self.endian == 'little' else '>'
        _, self.machine, _, _, phoff, shoff, _, _, phent, phnum, shent, shnum, shstr = (
            self.unpack('HHIIIIIHHHHHH' if is32 else 'HHIQQQIHHHHHH', 16))
        section_format = 'IIIIIIIIII' if is32 else 'IIQQQQIIQQ'
        if shoff and (shnum == 0 or shstr == 0xffff or phnum == 0xffff):
            zero = self.unpack(section_format, shoff)
            shnum = shnum or zero[5]
            shstr = zero[6] if shstr == 0xffff else shstr
            phnum = zero[7] if phnum == 0xffff else phnum
        self.sections = {}
        self.loads = []
        if shnum:
            if shent < struct.calcsize(self.order + section_format):
                raise ValueError('invalid ELF section header size')
            names = self.unpack(section_format, shoff + shstr * shent)
            strings = self.bytes_at(names[4], names[5])
            for index in range(shnum):
                name, kind, _, addr, offset, size, *_ = self.unpack(
                    section_format, shoff + index * shent)
                label = strings[name:strings.index(0, name)].decode(errors='replace')
                self.sections[label] = (index, kind, addr, offset, size)
        program_format = 'IIIIIIII' if is32 else 'IIQQQQQQ'
        if phnum and phent < struct.calcsize(self.order + program_format):
            raise ValueError('invalid ELF program header size')
        for index in range(phnum):
            values = self.unpack(program_format, phoff + index * phent)
            if is32:
                kind, offset, addr, _, size, _, _, _ = values
            else:
                kind, _, offset, addr, _, size, _, _ = values
            if kind == 1:
                self.loads.append((addr, offset, size))

    def unpack(self, fmt, offset):
        return struct.unpack_from(self.order + fmt, self.data, offset)

    def bytes_at(self, offset, size):
        if offset < 0 or size < 0 or offset + size > len(self.data):
            raise ValueError('ELF data extends beyond end of file')
        return self.data[offset:offset + size]

    def section_data(self, name):
        _, kind, _, offset, size = self.sections[name]
        if kind == 8:
            raise ValueError(f'{name} is NOBITS')
        return self.bytes_at(offset, size)

    def debuglink(self):
        if '.gnu_debuglink' not in self.sections:
            return None
        raw = self.section_data('.gnu_debuglink')
        end = raw.index(0)
        crc_offset = (end + 4) & ~3
        if crc_offset + 4 > len(raw):
            raise ValueError('truncated .gnu_debuglink')
        return (raw[:end].decode(errors='replace'),
                int.from_bytes(raw[crc_offset:crc_offset + 4], self.endian))

    def build_id(self):
        if '.note.gnu.build-id' in self.sections:
            note = self.section_data('.note.gnu.build-id')
            namesz, descsz, kind = struct.unpack_from(self.order + 'III', note)
            start = 12 + ((namesz + 3) & ~3)
            if note[12:12 + namesz] == b'GNU\0' and kind == 3 and start + descsz <= len(note):
                return note[start:start + descsz].hex()
        return ''

    def metrics(self):
        sizes = [self.sections.get(name, (0, 0, 0, 0, 0))[4]
                 for name in ('.text', '.ARM.extab', '.ARM.exidx')]
        return dict(zip(METRICS, (
            len(self.data), *sizes, sum(size for _, _, size in self.loads))))


@dataclass
class Entry:
    fs: Ext4
    inode: dict
    sha256: str
    architecture: tuple
    metrics: dict
    debuglink: tuple | None
    build_id: str
    aliases: tuple
    owner: str = ''
    version: str = ''
    source: str = ''

    def read(self):
        return self.fs.read(self.inode)


def resolve_parent(path, symlinks):
    """Resolve directory links inside the guest, as in P0. Keep file links intact."""
    for _ in range(40):
        parts = path.strip('/').split('/')
        for index in range(1, len(parts)):
            prefix = '/' + '/'.join(parts[:index])
            if prefix in symlinks:
                dest = posixpath.join(posixpath.dirname(prefix), symlinks[prefix])
                path = posixpath.normpath(posixpath.join(dest, *parts[index:]))
                break
        else:
            return path
    raise ValueError(f'image directory symlink cycle: {path}')


def manifests(files, packages):
    owners = {}
    current = ''
    for line in files.read_text().splitlines():
        if not line:
            continue
        if not line[0].isspace():
            current = line.split()[0]
        elif current and line.strip().startswith('/'):
            owners[line.strip()] = current
    metadata = {}
    for line in packages.read_text().splitlines():
        if line.strip():
            name, version, *source = line.split(maxsplit=2)
            metadata[name] = (version, source[0] if source else '')
    return owners, metadata


def verified_image(path, sums):
    digest = sha256(path)
    expected = [fields[0].lower() for line in sums.read_text().splitlines()
                if len(fields := line.split(maxsplit=1)) == 2
                and fields[1].lstrip('*') == path.name
                and re.fullmatch('[0-9a-fA-F]{64}', fields[0])]
    if expected != [digest]:
        raise ValueError(f'{path.name}: missing, ambiguous or mismatched SHA256SUMS entry')
    return digest


def scan(path, sums, files, packages, scratch, stack):
    """Inventory canonical inode paths in rootfs and system-data, as in P0."""
    digest = verified_image(path, sums)
    owners, metadata = manifests(files, packages)
    entries, symlinks, partitions = {}, {}, {}
    with tarfile.open(path, 'r|*') as archive:
        for member in archive:
            name = Path(member.name).name
            if name not in ('rootfs.img', 'system-data.img'):
                continue
            if not member.isfile() or name in partitions:
                raise ValueError(f'invalid or repeated partition: {name}')
            part = scratch / name
            with archive.extractfile(member) as source, part.open('xb') as target:
                shutil.copyfileobj(source, target, 1 << 20)
            fs = Ext4(part)
            stack.callback(fs.file.close)
            stack.callback(fs.data.close)
            partitions[name] = member.size
            prefix = '/opt' if name == 'system-data.img' else ''
            regular = defaultdict(list)
            for guest, inode in fs.walk():
                guest = prefix + guest
                mode = inode['mode'] & 0xf000
                if mode == 0xa000:
                    symlinks[guest] = fs.read(inode).decode(errors='surrogateescape')
                elif mode == 0x8000:
                    regular[inode['ino']].append(guest)
            for ino, aliases in regular.items():
                inode = fs.inode(ino)
                if fs.read(inode, 4) != b'\x7fELF':
                    continue
                aliases = tuple(sorted(aliases))
                guest = aliases[0]
                if guest in entries:
                    raise ValueError(f'path present in both image partitions: {guest}')
                data = fs.read(inode)
                elf = Elf(data)
                metrics = elf.metrics()
                if '/lib/debug/' in guest:
                    metrics['pt_load_bytes'] = 0
                entries[guest] = Entry(
                    fs, inode, hashlib.sha256(data).hexdigest(),
                    (elf.machine, elf.bits, elf.endian), metrics, elf.debuglink(),
                    elf.build_id(), aliases)
    if 'rootfs.img' not in partitions:
        raise ValueError('image archive has no rootfs.img')
    normalized = defaultdict(set)
    for named_path, owner in owners.items():
        normalized[resolve_parent(named_path, symlinks)].add(owner)
    for guest, entry in entries.items():
        candidates = set().union(*(normalized[name] for name in entry.aliases))
        entry.owner = next(iter(candidates)) if len(candidates) == 1 else owners.get(guest, '')
        entry.version, entry.source = metadata.get(entry.owner, ('', ''))
    return entries, dict(image_sha256=digest, download_bytes=path.stat().st_size,
                         partitions=partitions)
