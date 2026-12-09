#!/usr/bin/env python3
"""Replay one real GStreamer C compile with only ARM hardware divide changed."""
import ast
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

W = Path(__file__).resolve().parents[2]
A = W / 'experiments/thinlto_gstreamer_product'
R = A / 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
TRACE = A / 'logs/baseline-execve.log'
OUT = Path(__file__).resolve().parent
BUILD = '/home/abuild/rpmbuild/BUILD/gstreamer-1.24.11/build'
ORIGINAL_NAME = ('subprojects/gstreamer/gst/libgstreamer-1.0.so.0.2411.0.p/'
                 'gstutils.c.o')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def argv_from_trace():
    for line in TRACE.open(errors='replace'):
        if 'gstutils.c.o' not in line or 'execve("/emul//usr/bin/clang-22"' not in line:
            continue
        match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
        if match:
            args = ast.literal_eval(match.group(1))
            if args[args.index('-o') + 1] == ORIGINAL_NAME:
                return args
    raise SystemExit('BLOCKED: exact gstutils compiler execve argv unavailable')


def compile_side(args, variant):
    args = list(args)
    output = f'/var/tmp/{variant}.o'
    args[args.index('-o') + 1] = output
    args[args.index('-MF') + 1] = f'/var/tmp/{variant}.d'
    if variant == 'hwdiv':
        args.insert(args.index('-c'), '-mhwdiv=thumb')
    cmd = ['timeout', '--signal=TERM', '--kill-after=5s', '120s', 'bwrap',
           '--unshare-user', '--uid', '0', '--gid', '0', '--unshare-net',
           '--ro-bind', str(R), '/', '--bind', str(OUT), '/var/tmp',
           '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev',
           '--chdir', BUILD, '/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang',
           *args[1:]]
    (OUT / f'{variant}-argv.json').write_text(json.dumps(args, indent=2) + '\n')
    with (OUT / f'{variant}-stdout.log').open('wb') as stdout, (OUT / f'{variant}-stderr.log').open('wb') as stderr:
        proc = subprocess.run(cmd, stdout=stdout, stderr=stderr, check=False)
    if proc.returncode:
        raise SystemExit(f'{variant} compile failed: {proc.returncode}')
    return OUT / f'{variant}.o'


def helper_relocations(path):
    text = subprocess.check_output(['readelf', '-rW', str(path)], text=True)
    return {name: len(re.findall(r'\b' + name + r'\b', text)) for name in
            ('__aeabi_idiv', '__aeabi_uidiv', '__aeabi_idivmod',
             '__aeabi_uidivmod', '__aeabi_ldivmod', '__aeabi_uldivmod')}


def section_hashes(path):
    data = Path(path).read_bytes()
    if data[:6] != b'\x7fELF\x01\x01':
        raise SystemExit('BLOCKED: expected little-endian ELF32 object')
    header = struct.unpack_from('<HHIIIIIHHHHHH', data, 16)
    offset, entry_size, count, names_index = (header[5], header[10],
                                               header[11], header[12])
    sections = [struct.unpack_from('<IIIIIIIIII', data, offset + i * entry_size)
                for i in range(count)]
    string_table = sections[names_index]
    names = data[string_table[4]:string_table[4] + string_table[5]]
    result = {}
    for section in sections:
        name = names[section[0]:].split(b'\0', 1)[0].decode()
        payload = data[section[4]:section[4] + section[5]]
        result[name] = (section[5], hashlib.sha256(payload).hexdigest())
    return result


def main():
    args = argv_from_trace()
    if '-mhwdiv=thumb' in args:
        raise SystemExit('BLOCKED: baseline already has hardware divide option')
    original = R / BUILD.lstrip('/') / ORIGINAL_NAME
    if not original.is_file():
        raise SystemExit('BLOCKED: original object missing')
    base = compile_side(args, 'baseline')
    original_sections = section_hashes(original)
    replay_sections = section_hashes(base)
    changed_sections = sorted(k for k in set(original_sections) | set(replay_sections)
                              if original_sections.get(k) != replay_sections.get(k))
    if changed_sections != ['.GCC.command.line']:
        raise SystemExit(f'BLOCKED: Baseline object replay differs: {changed_sections}')
    cand = compile_side(args, 'hwdiv')
    rows = {'original_object_sha256': sha(original),
            'baseline_replay_sha256': sha(base), 'hwdiv_sha256': sha(cand),
            'baseline_replay_changed_sections': changed_sections,
            'compiler_sha256': sha(R / 'emul/usr/bin/clang-22'),
            'original_bytes': original.stat().st_size,
            'baseline_replay_bytes': base.stat().st_size,
            'hwdiv_bytes': cand.stat().st_size,
            'baseline_helper_relocations': helper_relocations(base),
            'hwdiv_helper_relocations': helper_relocations(cand)}
    (OUT / 'results.json').write_text(json.dumps(rows, indent=2) + '\n')
    print(json.dumps(rows, indent=2))


if __name__ == '__main__':
    main()
