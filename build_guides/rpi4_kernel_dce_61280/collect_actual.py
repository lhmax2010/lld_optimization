#!/usr/bin/env python3
"""Copy only the requested Kernel build outputs before the GBS root is reused."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess


def file_id(path):
    sha = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            sha.update(block)
            size += len(block)
    return {'bytes': size, 'sha256': sha.hexdigest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--object-tree', type=Path, required=True,
                        help='Exact make O= directory for one normal or RT Kernel target')
    parser.add_argument('--boot-image', type=Path, required=True,
                        help='Exact zImage produced by that same target')
    parser.add_argument('--output', type=Path, required=True,
                        help='New directory inside this experiment WORK/result-variant')
    args = parser.parse_args()
    tree = args.object_tree.resolve(strict=True)
    boot = args.boot_image.resolve(strict=True)
    inputs = {'.config': tree / '.config', 'vmlinux': tree / 'vmlinux',
              'Module.symvers': tree / 'Module.symvers', 'boot': boot}
    if any(not path.is_file() or path.is_symlink() for path in inputs.values()):
        raise SystemExit('BLOCKED: required regular build output missing or symlinked')
    header = subprocess.check_output(['readelf', '-hW', str(inputs['vmlinux'])], text=True)
    if not re.search(r'Class:\s+ELF32', header) or not re.search(r'Machine:\s+ARM\b', header):
        raise SystemExit('BLOCKED: vmlinux is not ELF32 ARM')
    modules = sorted(tree.rglob('*.ko'))
    if not modules or any(not path.is_file() or path.is_symlink() for path in modules):
        raise SystemExit('BLOCKED: no regular .ko files, or a module is symlinked')
    if args.output.exists():
        raise SystemExit('BLOCKED: output already exists; refusing to overwrite evidence')
    args.output.mkdir(parents=True)
    manifest = {'scope': 'one exact GBS target object tree; no boot or KMI result',
                'input_object_tree': str(tree), 'input_boot_image': str(boot),
                'files': {}, 'modules': {}}
    for name, path in inputs.items():
        destination = args.output / name
        shutil.copy2(path, destination)
        manifest['files'][name] = file_id(destination)
    for path in modules:
        relative = path.relative_to(tree)
        destination = args.output / 'modules' / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
        manifest['modules'][str(relative)] = file_id(destination)
    (args.output / 'MANIFEST.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(f'Captured {len(modules)} modules and the four named outputs in {args.output}')


if __name__ == '__main__':
    main()
