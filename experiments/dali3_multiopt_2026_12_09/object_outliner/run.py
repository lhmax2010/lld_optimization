#!/usr/bin/env python3
"""Replay one real Dali3 C++ object with only -moutline added."""
import ast
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent
ROOT = EXPERIMENT / 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
TRACE = EXPERIMENT / 'baseline/execve.log'
BUILD = '/home/abuild/rpmbuild/BUILD/dali3-adaptor-3.0.0/build/tizen'
OBJECT = ('CMakeFiles/dali3-adaptor.dir/home/abuild/rpmbuild/BUILD/'
          'dali3-adaptor-3.0.0/dali/internal/accessibility/bridge/'
          'bridge-accessible.cpp.o')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def compiler_argv():
    for line in TRACE.open(errors='replace'):
        if OBJECT not in line or 'execve("/emul//usr/bin/clang-22"' not in line:
            continue
        match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
        if match:
            args = ast.literal_eval(match.group(1))
            if args[args.index('-o') + 1] == OBJECT:
                return args
    raise SystemExit('BLOCKED: original compiler execve argv unavailable')


def sections(path):
    data = path.read_bytes()
    if data[:6] != b'\x7fELF\x01\x01':
        raise SystemExit('BLOCKED: expected little-endian ELF32')
    header = struct.unpack_from('<HHIIIIIHHHHHH', data, 16)
    offset, entry_size, count, names_index = (header[5], header[10],
                                               header[11], header[12])
    parts = [struct.unpack_from('<IIIIIIIIII', data, offset + i * entry_size)
             for i in range(count)]
    string_table = parts[names_index]
    names = data[string_table[4]:string_table[4] + string_table[5]]
    result = {}
    for item in parts:
        name = names[item[0]:].split(b'\0', 1)[0].decode(errors='replace')
        payload = data[item[4]:item[4] + item[5]]
        result[name] = {'size': item[5], 'flags': item[2],
                        'sha256': hashlib.sha256(payload).hexdigest()}
    return result


def build(args, name):
    args = list(args)
    args[args.index('-o') + 1] = f'/var/tmp/{name}.o'
    args[args.index('-MF') + 1] = f'/var/tmp/{name}.d'
    if name == 'outliner':
        args.insert(args.index('-c'), '-moutline')
    (HERE / f'{name}-argv.json').write_text(json.dumps(args, indent=2) + '\n')
    command = ['timeout', '--signal=TERM', '--kill-after=5s', '180s',
               'bwrap', '--unshare-user', '--uid', '0', '--gid', '0',
               '--unshare-net', '--ro-bind', str(ROOT), '/',
               '--bind', str(HERE), '/var/tmp', '--tmpfs', '/tmp',
               '--proc', '/proc', '--dev', '/dev', '--chdir', BUILD,
               '/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang++', *args[1:]]
    with (HERE / f'{name}-stdout.log').open('wb') as stdout, \
            (HERE / f'{name}-stderr.log').open('wb') as stderr:
        result = subprocess.run(command, stdout=stdout, stderr=stderr,
                                check=False)
    if result.returncode:
        raise SystemExit(f'FAIL: {name} object compile exit={result.returncode}')
    return HERE / f'{name}.o'


def main():
    args = compiler_argv()
    if '-moutline' in args:
        raise SystemExit('BLOCKED: baseline already requests -moutline')
    original = ROOT / BUILD.lstrip('/') / OBJECT
    baseline = build(args, 'baseline')
    original_sections, baseline_sections = sections(original), sections(baseline)
    changed = sorted(name for name in set(original_sections) | set(baseline_sections)
                     if original_sections.get(name) != baseline_sections.get(name))
    if changed != ['.GCC.command.line']:
        raise SystemExit(f'BLOCKED: Baseline replay section drift: {changed}')
    candidate = build(args, 'outliner')
    record = {'original_sha256': digest(original),
              'baseline_replay_sha256': digest(baseline),
              'candidate_sha256': digest(candidate),
              'baseline_replay_changed_sections': changed,
              'compiler_sha256': digest(ROOT / 'emul/usr/bin/clang-22')}
    for name, path in (('baseline', baseline), ('outliner', candidate)):
        section_data = sections(path)
        record[name] = {
            'object_bytes': path.stat().st_size,
            'code_bytes': sum(s['size'] for s in section_data.values() if s['flags'] & 4),
            'allocated_bytes': sum(s['size'] for s in section_data.values() if s['flags'] & 2),
            'arm_exidx_bytes': sum(s['size'] for n, s in section_data.items()
                                   if n.startswith('.ARM.exidx')),
            'outlined_helper_symbols': len(re.findall(
                r'OUTLINED_FUNCTION', subprocess.check_output(
                    ['readelf', '-sW', str(path)], text=True)))
        }
    (HERE / 'results.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
