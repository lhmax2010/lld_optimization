#!/usr/bin/env python3
"""Map K-1's unknown ELFs to matching, streamed Tizen debuginfo."""
import argparse
import bz2
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import gzip
import hashlib
import json
import lzma
import mmap
from pathlib import Path, PurePosixPath
import re
import runpy
import subprocess
import sys
import tempfile
from urllib.request import build_opener
import zlib

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/icf_image_check'))
from elf_image import Elf, sha256
from ext4_ro import Ext4
from fetch_debuginfo import debug_paths
from repository import Repo, TizenRedirect, package_nodes, public_url, read_exact, read_header

K1 = ROOT / 'experiments/link_gap_census_2026_12_23'
INPUT = runpy.run_path(str(K1 / 'k1-inputs.py'))
SNAPS = INPUT['SNAPS']
LIMIT = 1_000_000_000
CHUNK = 1 << 20


def image_facts(rows, partitions):
    by_partition = defaultdict(dict)
    for row in rows:
        by_partition[row['partition']][row['path']] = row
    facts = {}
    for partition, wanted in by_partition.items():
        image = Ext4(partitions / f'{partition}.img')
        for path, inode in image.walk():
            if path not in wanted:
                continue
            data = image.read(inode)
            row = wanted[path]
            if hashlib.sha256(data).hexdigest() != row['sha256']:
                raise ValueError(f'K-1 identity mismatch: {path}')
            elf = Elf(data)
            debug_name, crc = elf.debuglink() or ('', None)
            facts[path] = dict(build_id=elf.build_id(), debug_name=debug_name, crc=crc)
    if set(facts) != {row['path'] for row in rows}:
        raise ValueError('Missing ELF in pinned partitions')
    return facts


def plan(rows, image, scratch, receipts):
    jobs = {}
    statuses = {}
    for role, snap in SNAPS.items():
        index = Repo(snap + 'repos/standard/debug/', scratch / 'metadata', receipts)
        primary = index.metadata('primary')
        # Base the package identity on Source RPM plus target version and VCS.
        source_rpm = {}
        for node in package_nodes(primary):
            source_rpm[node.findtext('{*}checksum')] = node.findtext('.//{*}sourcerpm', '')
        packages = {pkg['sha256']: pkg for pkg in index.packages() if
                    pkg['arch'] == 'armv7l' and pkg['name'].endswith('-debuginfo')}
        by_source = defaultdict(set)
        for digest, pkg in packages.items():
            suffix = '-' + pkg['version'] + '.src.rpm'
            srpm = source_rpm[digest]
            if srpm.endswith(suffix):
                by_source[srpm[:-len(suffix)], pkg['version']].add(digest)
        wanted = defaultdict(dict)
        for row in rows:
            if row['repository'] != role:
                continue
            path = row['path']
            ident = image[path]
            paths = set(debug_paths(dict(path=path, a_debug_name=ident['debug_name'],
                                         a_build_id=ident['build_id']), 'a'))
            for digest in sorted(by_source[row['source_package'], row['version']]):
                pkg = packages[digest]
                if pkg['vcs'] and row['vcs'] and pkg['vcs'] != row['vcs']:
                    continue
                wanted[digest][path] = paths
            statuses[path] = dict(debug_status='NO_LISTED_DEBUG_MEMBER', debug_candidates=[])
        for node in package_nodes(index.metadata('filelists')):
            digest = node.get('pkgid')
            if digest not in wanted:
                continue
            files = {item.text for item in node.findall('{*}file')}
            selected = defaultdict(set)
            for path, paths in wanted[digest].items():
                hits = paths & files
                if not hits:
                    continue
                pkg = packages[digest]
                statuses[path]['debug_candidates'].append(pkg['url'])
                if pkg['bytes'] > LIMIT:
                    statuses[path]['debug_status'] = 'SKIP_GT_1GB'
                    jobs[digest] = (pkg, {})
                    continue
                statuses[path]['debug_status'] = 'NO_BUILD_ID_MATCH'
                # The build-id entry is often a symlink. Match the adjacent
                # canonical debuginfo path by the actual ELF note afterward.
                basename = PurePosixPath(path).name
                debug_name = image[path]['debug_name']
                bases = {basename + '.debug', debug_name}
                for member in hits | {f for f in files if PurePosixPath(f).name in bases}:
                    selected[member].add(path)
            if selected:
                jobs[digest] = (packages[digest], selected)
        for path, info in statuses.items():
            if info['debug_status'] == 'NO_LISTED_DEBUG_MEMBER' and not image[path]['build_id']:
                info['debug_status'] = 'NO_IMAGE_BUILD_ID'
    return jobs, statuses


class DigestStream:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()
        self.size = 0

    def read(self, count=-1):
        data = self.stream.read(count)
        self.digest.update(data)
        self.size += len(data)
        return data

    def seekable(self):
        return False


@contextmanager
def rpm_http(url):
    with build_opener(TizenRedirect()).open(public_url(url), timeout=90) as response:
        raw = DigestStream(response)
        if read_exact(raw, 96)[:4] != b'\xed\xab\xee\xdb':
            raise ValueError('invalid RPM lead')
        read_header(raw)
        read_exact(raw, -raw.size % 8)
        tags = read_header(raw)
        kind = tags.get(1125, 'gzip')
        decompress = {'gzip': gzip.open, 'xz': lzma.open, 'lzma': lzma.open, 'bzip2': bz2.open}
        if kind not in decompress:
            raise ValueError(f'unsupported RPM compressor {kind}')
        with decompress[kind](raw, 'rb') as data:
            yield data, raw
            while data.read(CHUNK):
                pass
        while raw.read(CHUNK):
            pass


def discard(stream, count, output=None):
    while count:
        data = read_exact(stream, min(count, CHUNK))
        if output is not None:
            output.write(data)
        count -= len(data)


def members(stream, folder, selected, suffix):
    """Stream selected regular members one at a time, using anonymous destinations."""
    while True:
        header = read_exact(stream, 110)
        if header[:6] not in (b'070701', b'070702'):
            raise ValueError('unsupported CPIO format')
        mode, size, namesize = (int(header[a:b], 16) for a, b in ((14, 22), (54, 62), (94, 102)))
        if not 1 <= namesize <= 65536:
            raise ValueError('invalid pathname size')
        raw = read_exact(stream, namesize)
        if raw == b'TRAILER!!!\0':
            return
        if not raw.endswith(b'\0'):
            raise ValueError('unterminated CPIO pathname')
        member = '/' + re.sub(r'^(\./)+', '', raw[:-1].decode(errors='replace')).lstrip('/')
        discard(stream, -(110 + namesize) % 4)
        if mode & 0xf000 == 0x8000 and size and (member in selected or
                                                (suffix and member.endswith(suffix))):
            with tempfile.NamedTemporaryFile(dir=folder, suffix=suffix or '.debug') as extracted:
                discard(stream, size, extracted)
                extracted.flush()
                yield member, Path(extracted.name)
        else:
            discard(stream, size)
        discard(stream, -size % 4)


def strings(elf, path, dwarf):
    comment = (elf.section_data('.comment').decode(errors='replace').split('\0')
               if '.comment' in elf.sections else [])
    linkers = [line for line in comment if re.search(r'\b(?:Linker:|GNU ld|GNU gold|LLD \d)', line)]
    compilers = [line for line in comment if re.search(r'clang|GCC:|GNU (?:C|Fortran)|rustc', line)
                 and line not in linkers]
    producers = []
    if not linkers and dwarf and '.debug_info' in elf.sections:
        _, _, _, start, length = elf.sections['.debug_info']
        if length >= 12:
            wide = elf.unpack('I', start)[0] == 0xffffffff
            length_field = 12 if wide else 4
            version = elf.unpack('H', start + length_field)[0]
            die = length_field + 2 + (8 if wide else 4) + (2 if version >= 5 else 1)
            result = subprocess.run([dwarf, f'--debug-info={die}', str(path)], text=True,
                                    errors='replace', capture_output=True, timeout=60)
            producers = re.findall(r'DW_AT_producer\s+\("(.*?)"\)', result.stdout)
    return dict(linker_string=' | '.join(dict.fromkeys(linkers)),
                compiler_string=' | '.join(dict.fromkeys(compilers)),
                dwarf_producer=' | '.join(dict.fromkeys(producers)))


def inspect(pkg, selected, image, scratch, dwarf):
    if not selected:
        return {}, dict(url=pkg['url'], metadata_sha256=pkg['sha256'], bytes=pkg['bytes'],
                        status='SKIP_GT_1GB')
    matches = {}
    with rpm_http(pkg['url']) as (stream, raw):
        for member, local in members(stream, scratch, selected, None):
            with local.open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
                elf = Elf(data)
                build_id = elf.build_id()
                for path in sorted(selected[member]):
                    ident = image[path]
                    id_match = bool(build_id) and build_id == ident['build_id']
                    if not id_match and (build_id or ident['build_id']):
                        continue
                    crc = zlib.crc32(data) == ident['crc'] if ident['crc'] is not None else None
                    # Many official outputs omit the build-id note entirely.
                    # Bind those only to an exact debuglink name and CRC from
                    # the matching snapshot, package revision and source VCS.
                    crc_only = (not build_id and not ident['build_id'] and crc is True
                                and PurePosixPath(member).name == ident['debug_name'])
                    if crc is False or not (id_match or crc_only):
                        continue
                    matches[path] = dict(debug_status='MATCH', build_id_match=id_match,
                                         debug_match_method='build-id' if id_match else 'debuglink-name+CRC32',
                                         debug_build_id=build_id, debuglink_crc_match=crc, debug_member=member,
                                         debug_url=pkg['url'], debug_sha256=pkg['sha256'],
                                         **strings(elf, local, dwarf))
    if raw.digest.hexdigest() != pkg['sha256'] or raw.size != pkg['bytes']:
        raise ValueError('RPM SHA/size mismatch')
    return matches, dict(url=pkg['url'], sha256=pkg['sha256'], bytes=pkg['bytes'],
                         status='CHECKED', matched=len(matches))


def main():
    import csv
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('k1', 'partitions', 'scratch', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--dwarfdump', required=True)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    with args.k1.open(newline='') as stream:
        all_rows = list(csv.DictReader(stream))
    rows = [row for row in all_rows if row['linker_class'] == 'unknown']
    assert len(all_rows) == 2838 and len(rows) == 339
    args.scratch.mkdir(parents=True, exist_ok=True)
    receipts = {}
    image = image_facts(rows, args.partitions)
    jobs, statuses = plan(rows, image, args.scratch, receipts)
    print(f'Plan: {len(jobs)} RPMs, {sum(p["bytes"] for p, targets in jobs.values() if targets)} download bytes',
          Counter(row['debug_status'] for row in statuses.values()), flush=True)

    def worker(item):
        digest, (pkg, selected) = item
        cache = args.scratch / (digest + '.debuglink.json')
        if cache.exists():
            return json.loads(cache.read_text())
        for retry in range(2):
            try:
                result = inspect(pkg, selected, image, args.scratch, args.dwarfdump)
                INPUT['save_json'](cache, result)
                return result
            except (OSError, EOFError, ValueError, subprocess.TimeoutExpired) as error:
                if retry:
                    return {}, dict(url=pkg['url'], bytes=pkg['bytes'], metadata_sha256=pkg['sha256'],
                                    status='ERROR', error=str(error))

    rpm_receipts = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        for matches, receipt in executor.map(worker, sorted(jobs.items())):
            rpm_receipts.append(receipt)
            for path, match in matches.items():
                old = statuses[path]
                if old['debug_status'] == 'MATCH' and old['linker_string'] != match['linker_string']:
                    raise ValueError(f'contradictory debug markers for {path}')
                old.update(match)
            if receipt['status'] == 'ERROR':
                for info in statuses.values():
                    if receipt['url'] in info['debug_candidates'] and info['debug_status'] != 'MATCH':
                        info['debug_status'] = 'DOWNLOAD_OR_DECODE_ERROR'
    for path, info in statuses.items():
        info.update(image_build_id=image[path]['build_id'])
        info.setdefault('build_id_match', False)
    INPUT['save_json'](args.output, dict(metadata=receipts, rpm_receipts=rpm_receipts, elfs=statuses,
                                       k1_sha256=sha256(args.k1)))
    print(Counter((r['debug_status'], bool(r.get('linker_string'))) for r in statuses.values()), flush=True)
    print(Counter(r['status'] for r in rpm_receipts), flush=True)


if __name__ == '__main__':
    main()
