#!/usr/bin/env python3
"""Summarize ARM probe outputs and capture source input identities."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess


def readelf(mode, path):
    return subprocess.check_output(['readelf', '-W', mode, str(path)], text=True)


def symbols(path):
    result = {}
    for line in readelf('-s', path).splitlines():
        fields = line.split()
        if len(fields) >= 8 and fields[0].endswith(':') and fields[6].isdigit():
            result[fields[7].split('@')[0]] = (int(fields[1], 16), int(fields[2]), int(fields[6]))
    return result


def relocs(path):
    for line in readelf('-r', path).splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[2].startswith('R_ARM_'):
            yield int(fields[0], 16), fields[2], fields[4] if len(fields) >= 5 else ''


def measure(path, name):
    addr, size, ndx = symbols(path)[name]
    sections = dict(re.findall(r'^\s*\[\s*(\d+)\]\s+(\S+)', readelf('-S', path), re.M))
    relocations = list(relocs(path))
    return dict(vtable=name, section=sections[str(ndx)], vtable_bytes=size,
                dynamic_relocations=Counter(kind for _, kind, _ in relocations),
                vtable_relocations=Counter(kind for offset, kind, _ in relocations
                                           if addr <= offset < addr + size))


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('work', 'vendor', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    probes = {'libbase.so': '_ZTV4Base', 'app': '_ZTV7Derived', 'libstreambuf.so': '_ZTV6Buffer'}
    record = {}
    for side in ('absolute', 'relative'):
        directory = args.work / side
        stages = dict(line.split('\t') for line in (directory / 'results.tsv').read_text().splitlines())
        assert all(code == '0' for code in stages.values()), (side, stages)
        record[side] = dict(stages=stages, results={p: measure(directory / p, symbol)
                                                   for p, symbol in probes.items()})
    version = shutil.which('qemu-arm') or shutil.which('qemu-arm-static')
    record['qemu'] = subprocess.check_output([version, '--version'], text=True).splitlines()[0]
    runtime = args.work / 'sysroot/usr/lib/libstdc++.so.6'
    base, _, _ = symbols(runtime)['_ZTVSt15basic_streambufIcSt11char_traitsIcEE']
    offset = base + 8 + 36
    slot, = [(kind, name) for addr, kind, name in relocs(runtime) if addr == offset]
    assert slot[0] == 'R_ARM_ABS32' and 'underflow' in slot[1]
    ir = (args.work / 'relative/streambuf.ll').read_text()
    relative_load, = [line.strip() for line in ir.splitlines()
                      if 'call ptr @llvm.load.relative.i32(' in line and 'i32 36)' in line]
    rtti, = [line.strip() for line in ir.splitlines() if line.startswith('@_ZTI6Buffer =')]
    assert '@_ZTVN10__cxxabiv120__si_class_type_infoE, i32 8' in rtti
    record['system_libstdcxx_boundary'] = dict(system_slot=hex(offset), relocation=slot[0],
                                              target=slot[1], candidate_ir=relative_load,
                                              candidate_rtti_ir=rtti, mixed_abi_run='NOT_TESTED')
    inputs = json.loads((args.work / 'input-receipt.json').read_text())
    inputs['runtime_from_k1_image'] = json.loads((args.work / 'sysroot-identity.json').read_text())
    inputs['vendor'] = {name: sha(args.vendor / name) for name in ('clang', 'ld.lld')}
    for name, value in (('v0-probe-summary.json', record), ('v0-inputs.json', inputs)):
        (args.output / name).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
