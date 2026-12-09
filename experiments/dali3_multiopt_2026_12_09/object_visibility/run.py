#!/usr/bin/env python3
"""Audit whether a proposed Dali3 visibility flag is already in real argv."""
import ast
from collections import Counter
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
TRACE = HERE.parent / 'baseline/execve.log'


def main():
    counts = Counter()
    for line in TRACE.open(errors='replace'):
        if 'execve("/emul//usr/bin/clang-22"' not in line or '.o' not in line:
            continue
        match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
        if not match:
            continue
        args = ast.literal_eval(match.group(1))
        if '-c' not in args or '-o' not in args:
            continue
        output = args[args.index('-o') + 1]
        if not output.endswith('.o') or 'dali3-adaptor-3.0.0' not in output:
            continue
        target = (output.split('CMakeFiles/', 1)[-1].split('.dir/', 1)[0]
                  if 'CMakeFiles/' in output else 'other')
        counts[(target, '-fvisibility=hidden' in args)] += 1
    result = {'actual_project_compiles': sum(counts.values()),
              'already_hidden': sum(n for (target, hidden), n in counts.items() if hidden),
              'without_hidden': sum(n for (target, hidden), n in counts.items() if not hidden),
              'by_target': {target: {'hidden': counts[(target, True)],
                                     'without_hidden': counts[(target, False)]}
                            for target in sorted({t for t, _ in counts})}}
    if result['actual_project_compiles'] == 0:
        raise SystemExit('BLOCKED: no project Clang compile argv found')
    (HERE / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
