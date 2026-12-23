"""Verify packed host LLD provenance using probe-packed.py's .text comparison."""

import hashlib
import posixpath
import re

from elf_image import Elf
from repository import Repo, cpio_members, rpm_payload


def payload_linker(rpm, directory):
    paths = {f'{directory}/{name}' for name in ('ld.lld', 'lld')}
    with rpm_payload(rpm) as (tags, payload):
        members = {name: (mode, data)
                   for name, mode, data in cpio_members(payload, paths.__contains__)}
    for path in sorted(paths):
        visited = set()
        while path in members and path not in visited:
            visited.add(path)
            mode, data = members[path]
            if mode == 0x8000 and data.startswith(b'\x7fELF'):
                elf = Elf(data)
                if (elf.machine, elf.bits) != (62, 64):
                    raise ValueError('RPM linker member is not x86-64')
                text = elf.section_data('.text')
                if not text:
                    raise ValueError('RPM linker member has empty .text')
                interp = (elf.section_data('.interp').rstrip(b'\0').decode(errors='replace')
                          if '.interp' in elf.sections else '')
                return dict(member=path, sha256=hashlib.sha256(data).hexdigest(),
                            text_sha256=hashlib.sha256(text).hexdigest(),
                            build_id=elf.build_id(), interpreter=interp, vcs=tags.get(5034))
            if mode != 0xa000:
                break
            link = data.decode(errors='surrogateescape')
            path = posixpath.normpath(posixpath.join(posixpath.dirname(path), link))
    raise ValueError(f'x86-64 LLD member missing from payload: {directory}')


def identify(base, scratch):
    evidence = {}
    result = dict(status='NOT_TESTED', artifacts=evidence)
    if not base:
        return result
    result['base_repository'] = base
    snapshot = re.search(r'/tizen-base-toolchain_([^/]+)/', base)
    result['base_snapshot'] = snapshot[1] if snapshot else None
    try:
        repo = Repo(base, scratch, evidence)
        choices = [p for p in repo.packages() if (p['name'], p['arch']) in
                   {('clang-accel-x86_64-armv7l', 'armv7l'), ('llvm', 'x86_64')}]
        for label, name, directory in (
                ('packed', 'clang-accel-x86_64-armv7l', '/emul/usr/bin'),
                ('native', 'llvm', '/usr/bin')):
            rows = [row for row in choices if row['name'] == name]
            if len(rows) != 1:
                raise ValueError(f'expected one {name} RPM in selected Base, got {len(rows)}')
            row = rows[0]
            rpm = repo.fetch(row['href'], row['sha256'])
            payload = payload_linker(rpm, directory)
            if row['vcs'] and payload['vcs'] != row['vcs']:
                raise ValueError(f'{name} VCS differs between repodata and RPM header')
            result[label] = dict(rpm=row, linker=payload)
        packed, native = (result[label]['linker'] for label in ('packed', 'native'))
        result['llvm_vcs'] = native['vcs']
        if not native['vcs']:
            raise ValueError('native llvm RPM has no VCS record')
        result['text_match'] = packed['text_sha256'] == native['text_sha256']
        result['status'] = 'PASS' if result['text_match'] else 'FAIL'
    except (OSError, ValueError) as exc:
        result.update(status='BLOCKED', reason=str(exc))
    return result
