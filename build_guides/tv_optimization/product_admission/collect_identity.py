#!/usr/bin/env python3
"""Read only a supplied TV image/manifest and selected files on the intranet host.

Never mounts, extracts, scans the full rootfs, or uploads product artifacts.
The owner reviews the summary before sharing it outside the intranet host.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

NAMES = ('chromium', 'coreclr', 'dotnet', 'gstreamer', 'gst-', 'dali',
         'glib', 'libgio', 'libavcodec', 'kernel')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def elf_identity(path):
    with path.open('rb') as f:
        head = f.read(20)
    if len(head) < 20 or head[:4] != b'\x7fELF':
        return 'NOT_ELF'
    endian = '<' if head[5] == 1 else '>' if head[5] == 2 else None
    if not endian:
        return 'UNKNOWN_ENDIAN'
    machine = struct.unpack(endian + 'H', head[18:20])[0]
    return {'class': head[4], 'endian': head[5], 'e_machine': machine}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--product-id', required=True)
    ap.add_argument('--image', type=Path, required=True)
    ap.add_argument('--expected-image-sha256', required=True)
    ap.add_argument('--packages', type=Path, required=True)
    ap.add_argument('--package-prefix', action='append', default=[],
                    help='additional product-specific name prefix; keep private inputs internal')
    ap.add_argument('--rootfs', type=Path)
    ap.add_argument('--elf-path', action='append', default=[])
    ap.add_argument('--kernel-image', type=Path)
    ap.add_argument('--kernel-config', type=Path)
    ap.add_argument('--kernel-source-commit')
    ap.add_argument('--output-dir', type=Path, required=True)
    args = ap.parse_args()
    if not args.image.is_file() or not args.packages.is_file():
        ap.error('image and package manifest must exist on this intranet host')
    image_hash = sha(args.image)
    if image_hash.lower() != args.expected_image_sha256.lower():
        ap.error('official/owner image checksum mismatch')
    selected = []
    for line in args.packages.read_text(errors='replace').splitlines():
        first = line.split(None, 1)[0].lower() if line.split() else ''
        if first.startswith(NAMES + tuple(x.lower() for x in args.package_prefix)):
            selected.append({'package_name': first,
                             'manifest_line_sha256': hashlib.sha256(line.encode()).hexdigest()})
    files = []
    if args.elf_path and not args.rootfs:
        ap.error('--rootfs is required for --elf-path')
    if args.rootfs:
        root = args.rootfs.resolve()
        for rel in args.elf_path:
            p = (root / rel.lstrip('/')).resolve()
            if not p.is_relative_to(root) or not p.is_file():
                ap.error(f'selected ELF missing or escapes rootfs: {rel}')
            files.append({'path': rel, 'sha256': sha(p),
                          'bytes': p.stat().st_size, 'elf': elf_identity(p)})
    output = {'product_id': args.product_id, 'image_sha256': image_hash,
              'package_manifest_sha256': sha(args.packages),
              'selected_packages': selected, 'selected_elf': files,
              'kernel_image_sha256': sha(args.kernel_image) if args.kernel_image else None,
              'kernel_config_sha256': sha(args.kernel_config) if args.kernel_config else None,
              'kernel_source_commit': args.kernel_source_commit,
              'scope': 'owner-supplied TV product, read-only selected projection',
              'warning': 'Review this summary before any authorized sharing; no upload occurs.'}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    dest = args.output_dir / 'tv-product-identity.json'
    if dest.exists():
        ap.error('refusing to replace existing identity summary')
    dest.write_text(json.dumps(output, indent=2) + '\n')
    print(dest)
    print('image SHA-256', image_hash)
    print('selected package entries', len(selected), 'selected ELF', len(files))


if __name__ == '__main__':
    main()
