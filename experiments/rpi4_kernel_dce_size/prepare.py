#!/usr/bin/env python3
"""Create minimal independent Kernel 6.12.80 GBS spec candidates."""
import argparse
import difflib
import hashlib
from pathlib import Path

SPEC_SHA256 = 'bc39a41bdf0def353a4d5ba2ffcb6eb6eb3200b4c665db2638bd26c0a7925812'
ANCHOR = '    ./scripts/kconfig/merge_config.sh -m -O build/${target} ${BASE_CONFIG} ${EXTRA_FRAGMENTS}\n'
CHANGES = {
    'dce': '    ./scripts/config --file build/${target}/.config --enable LD_DEAD_CODE_DATA_ELIMINATION\n',
    'size': ('    ./scripts/config --file build/${target}/.config '
             '--disable CC_OPTIMIZE_FOR_PERFORMANCE --enable CC_OPTIMIZE_FOR_SIZE\n'),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('original_spec', type=Path)
    parser.add_argument('output_dir', type=Path)
    args = parser.parse_args()
    data = args.original_spec.read_bytes()
    if hashlib.sha256(data).hexdigest() != SPEC_SHA256:
        raise SystemExit('BLOCKED: original spec SHA-256 does not match frozen SRPM')
    original = data.decode()
    if original.count(ANCHOR) != 1:
        raise SystemExit('BLOCKED: Kernel config merge anchor is not unique')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, extra in CHANGES.items():
        updated = original.replace(ANCHOR, ANCHOR + extra)
        (args.output_dir / f'{name}.spec').write_text(updated)
        diff = difflib.unified_diff(original.splitlines(keepends=True),
                                    updated.splitlines(keepends=True),
                                    fromfile='a/packaging/linux-rpi.spec',
                                    tofile='b/packaging/linux-rpi.spec')
        (args.output_dir / f'{name}.spec.diff').write_text(''.join(diff))
        print(name, hashlib.sha256(updated.encode()).hexdigest())


if __name__ == '__main__':
    main()
