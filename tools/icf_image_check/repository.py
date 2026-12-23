"""Read Tizen repodata and selected RPM payload members without installing RPMs."""

import bz2
from contextlib import contextmanager
import gzip
import hashlib
import lzma
from pathlib import Path
import re
import shutil
import struct
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
import xml.etree.ElementTree as ET

from elf_image import sha256


def public_url(url):
    parsed = urlsplit(url)
    if parsed.netloc != 'download.tizen.org' or parsed.scheme != 'https':
        raise ValueError('only https://download.tizen.org URLs are supported')
    return url


class TizenRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, public_url(newurl))


class Repo:
    def __init__(self, url, scratch, evidence):
        self.url = public_url(url.rstrip('/') + '/')
        self.scratch = scratch
        self.evidence = evidence
        self.downloaded = set()
        self.opener = build_opener(TizenRedirect())
        self.index = self.fetch('repodata/repomd.xml')

    def fetch(self, relative, expected=None):
        url = public_url(urljoin(self.url, relative))
        folder = self.scratch / hashlib.sha256(url.encode()).hexdigest()[:24]
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / Path(urlsplit(url).path).name
        if not expected or not path.is_file() or sha256(path) != expected:
            with self.opener.open(url, timeout=90) as source, NamedTemporaryFile(
                    dir=folder, delete=False) as target:
                temporary = Path(target.name)
                try:
                    shutil.copyfileobj(source, target, 1 << 20)
                    target.flush()
                    digest = sha256(temporary)
                    if expected and digest != expected:
                        raise ValueError(f'SHA-256 mismatch: {url}')
                    temporary.replace(path)
                    self.downloaded.add(url)
                finally:
                    temporary.unlink(missing_ok=True)
        self.evidence[url] = sha256(path)
        return path

    def metadata(self, kind):
        entry = ET.parse(self.index).find(f'.//{{*}}data[@type="{kind}"]')
        if entry is None:
            raise ValueError(f'{self.url} has no {kind} metadata')
        checksum = entry.find('{*}checksum')
        if checksum.get('type') != 'sha256':
            raise ValueError(f'{kind} metadata does not declare SHA-256')
        return self.fetch(entry.find('{*}location').get('href'), checksum.text)

    def packages(self):
        for item in package_nodes(self.metadata('primary')):
            checksum = item.find('{*}checksum')
            if checksum.get('type') != 'sha256':
                continue
            version = item.find('{*}version')
            href = item.find('{*}location').get('href')
            yield dict(name=item.findtext('{*}name'), arch=item.findtext('{*}arch'),
                       version=f"{version.get('ver')}-{version.get('rel')}",
                       epoch=version.get('epoch'), vcs=version.get('vcs'),
                       sha256=checksum.text, href=href,
                       url=public_url(urljoin(self.url, href)),
                       bytes=int(item.find('{*}size').get('package')))


def package_nodes(path):
    open_file = gzip.open if path.suffix == '.gz' else Path.open
    with open_file(path, 'rb') as stream:
        tree = ET.iterparse(stream, events=('start', 'end'))
        _, root = next(tree)
        for event, node in tree:
            if event == 'end' and node.tag.rsplit('}', 1)[-1] == 'package':
                yield node
                root.remove(node)


def read_exact(stream, count):
    data = stream.read(count)
    if len(data) != count:
        raise ValueError('truncated RPM or cpio payload')
    return data


def read_header(stream):
    magic, count, size = struct.unpack('>8sII', read_exact(stream, 16))
    if magic != b'\x8e\xad\xe8\x01\0\0\0\0' or count > 1_000_000 or size > 128 << 20:
        raise ValueError('invalid RPM header')
    indices = read_exact(stream, 16 * count)
    payload = read_exact(stream, size)
    return {tag: payload[offset:payload.index(0, offset)].decode(errors='replace')
            for tag, typ, offset, _ in struct.iter_unpack('>IIII', indices) if typ == 6}


@contextmanager
def rpm_payload(path):
    with path.open('rb') as stream:
        if read_exact(stream, 4) != b'\xed\xab\xee\xdb':
            raise ValueError('invalid RPM lead')
        stream.seek(96)
        read_header(stream)
        stream.seek((-stream.tell()) % 8, 1)
        tags = read_header(stream)
        compressor = tags.get(1125, 'gzip')
        opener = {'xz': lzma.open, 'lzma': lzma.open, 'gzip': gzip.open, 'bzip2': bz2.open}.get(
            compressor)
        if opener:
            with opener(stream, 'rb') as payload:
                yield tags, payload
        elif compressor == 'none':
            yield tags, stream
        elif compressor == 'zstd':
            try:
                from compression import zstd
            except ImportError as error:
                raise ValueError('zstd RPMs require Python 3.14+') from error
            with zstd.open(stream, 'rb') as payload:
                yield tags, payload
        else:
            raise ValueError(f'unsupported RPM compressor: {compressor}')


def cpio_members(stream, select):
    """Read selected regular files or link contents without extracting guest paths."""
    while True:
        header = read_exact(stream, 110)
        if header[:6] not in (b'070701', b'070702'):
            raise ValueError('unsupported cpio format')
        mode = int(header[14:22], 16) & 0xf000
        size = int(header[54:62], 16)
        namesize = int(header[94:102], 16)
        if not 1 <= namesize <= 65536:
            raise ValueError('invalid cpio path length')
        raw = read_exact(stream, namesize)
        if not raw.endswith(b'\0'):
            raise ValueError('unterminated cpio path')
        name = '/' + re.sub(r'^(\./)+', '', raw[:-1].decode(errors='surrogateescape')).lstrip('/')
        if name == '/TRAILER!!!':
            return
        read_exact(stream, (-(110 + namesize)) % 4)
        if select(name) and mode in (0x8000, 0xa000):
            yield name, mode, read_exact(stream, size)
        else:
            # Decompress and discard in bounded chunks, including the last chunk.
            while size > 1 << 20:
                read_exact(stream, 1 << 20)
                size -= 1 << 20
            read_exact(stream, size)
        read_exact(stream, (-size) % 4)
