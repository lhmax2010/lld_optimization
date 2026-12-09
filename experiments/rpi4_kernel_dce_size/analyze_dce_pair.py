#!/usr/bin/env python3
"""Read-only artifact comparison for an externally built Kernel DCE A/B pair."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def identity(path):
    digest = hashlib.sha256()
    size = 0
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
            size += len(block)
    return {'bytes': size, 'sha256': digest.hexdigest()}


def sections(path):
    header = subprocess.check_output(['readelf', '-hW', str(path)], text=True)
    if not re.search(r'Class:\s+ELF32', header) or not re.search(r'Machine:\s+ARM\b', header):
        raise ValueError(f'expected ELF32 ARM: {path}')
    listing = subprocess.check_output(['readelf', '-SW', str(path)], text=True)
    sizes = {}
    pattern = re.compile(r'^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s')
    for line in listing.splitlines():
        match = pattern.match(line)
        if match:
            sizes[match.group(1)] = sizes.get(match.group(1), 0) + int(match.group(2), 16)
    if '.text' not in sizes or '.rodata' not in sizes:
        raise ValueError(f'expected .text and .rodata: {path}')
    return {name: sizes[name] for name in ('.text', '.rodata')}


def config(path):
    result = {}
    for line in path.read_text().splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            name, value = line.split('=', 1)
            result[name] = value
        elif line.startswith('# CONFIG_') and line.endswith(' is not set'):
            result[line[2:].split(' ', 1)[0]] = 'n'
    return result


def symvers(path):
    entries = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) < 4 or fields[1] in entries:
            raise ValueError(f'invalid or duplicate Module.symvers entry at {path}:{number}')
        entries[fields[1]] = fields[0] + ' ' + ' '.join(fields[2:])
    return entries


def modules(directory):
    records = {}
    for path in sorted(directory.rglob('*.ko')):
        if path.is_symlink():
            raise ValueError(f'symlinked module needs explicit review: {path}')
        if not path.is_file():
            continue
        records[str(path.relative_to(directory))] = identity(path)
    if not records:
        raise ValueError(f'no .ko files in {directory}')
    return records


def pair(a, b):
    return {'baseline': a, 'dce': b, 'delta_bytes': b['bytes'] - a['bytes']}


def main():
    parser = argparse.ArgumentParser()
    for side in ('baseline', 'dce'):
        for kind in ('config', 'vmlinux', 'boot', 'symvers', 'modules', 'rpms'):
            parser.add_argument('--' + side + '-' + kind, type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    ac, bc = config(a_config := args.baseline_config), config(b_config := args.dce_config)
    changes = {name: [ac.get(name), bc.get(name)] for name in ac.keys() | bc.keys()
               if ac.get(name) != bc.get(name)}
    expected = {'CONFIG_LD_DEAD_CODE_DATA_ELIMINATION': ['n', 'y']}
    asy, bsy = symvers(args.baseline_symvers), symvers(args.dce_symvers)
    am, bm = modules(args.baseline_modules), modules(args.dce_modules)
    ar, br = ({p.name: identity(p) for p in sorted(d.glob('*.rpm'))}
              for d in (args.baseline_rpms, args.dce_rpms))
    if not ar or not br:
        raise ValueError('both RPM directories must contain saved RPMs')
    av, bv = sections(args.baseline_vmlinux), sections(args.dce_vmlinux)
    result = {
        'status': 'ARTIFACTS_PRECHECK_PASS' if changes == expected and set(am) == set(bm)
                  and asy == bsy and set(ar) == set(br) else 'REVIEW_REQUIRED',
        'config_sha256': [identity(a_config)['sha256'], identity(b_config)['sha256']],
        'config_changes': changes,
        'expected_config_change_only': changes == expected,
        'vmlinux': pair(identity(args.baseline_vmlinux), identity(args.dce_vmlinux)),
        'vmlinux_sections': {name: {'baseline': av[name], 'dce': bv[name],
                                    'delta_bytes': bv[name] - av[name]}
                              for name in ('.text', '.rodata')},
        'boot_image': pair(identity(args.baseline_boot), identity(args.dce_boot)),
        'module_count': [len(am), len(bm)],
        'module_bytes': [sum(x['bytes'] for x in am.values()),
                         sum(x['bytes'] for x in bm.values())],
        'module_paths_added': sorted(set(bm) - set(am))[:30],
        'module_paths_removed': sorted(set(am) - set(bm))[:30],
        'module_byte_delta_paired': sum(bm[n]['bytes'] - am[n]['bytes'] for n in am.keys() & bm.keys()),
        'symvers_sha256': [identity(args.baseline_symvers)['sha256'],
                           identity(args.dce_symvers)['sha256']],
        'symvers_entries': [len(asy), len(bsy)],
        'symvers_added': len(bsy.keys() - asy.keys()),
        'symvers_removed': len(asy.keys() - bsy.keys()),
        'symvers_changed': sum(asy[n] != bsy[n] for n in asy.keys() & bsy.keys()),
        'rpm_count': [len(ar), len(br)],
        'rpm_bytes': [sum(x['bytes'] for x in ar.values()),
                      sum(x['bytes'] for x in br.values())],
        'rpm_names_added': sorted(set(br) - set(ar))[:30],
        'rpm_names_removed': sorted(set(ar) - set(br))[:30],
        'limits': 'No linker-script KEEP reachability, module load, boot, runtime, KMI approval or performance conclusion.',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(result['status'])


if __name__ == '__main__':
    main()
