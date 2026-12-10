#!/usr/bin/env python3
"""Assert each EHABI-negative function pair retained distinct code addresses."""
import subprocess
import sys


def main():
    output = subprocess.check_output(['llvm-nm', '--defined-only', sys.argv[1]], text=True)
    symbols = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) == 3:
            symbols[parts[2]] = int(parts[0], 16)
    for left, right in [('type_a', 'type_b'), ('personality_a', 'personality_b'),
                        ('lsda_a', 'lsda_b'), ('offset_a', 'offset_b'),
                        ('rela_a', 'rela_b')]:
        if left not in symbols or right not in symbols:
            raise SystemExit(f'missing symbols: {left}, {right}')
        if symbols[left] == symbols[right]:
            raise SystemExit(f'unsafe fold: {left}, {right}')
    print('five EHABI-negative pairs retained distinct addresses')


if __name__ == '__main__':
    main()
