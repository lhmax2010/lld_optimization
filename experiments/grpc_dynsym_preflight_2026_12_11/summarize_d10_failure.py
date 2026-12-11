#!/usr/bin/env python3
"""Reduce a private GBS failure log without copying build commands into a report."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re


def main():
    p = argparse.ArgumentParser()
    p.add_argument('log', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    data = a.log.read_text(errors='replace').splitlines()
    failures = []
    undefined = collections.Counter()
    target = None
    for i, line in enumerate(data):
        m = re.search(r'ld\.lld: error: undefined symbol: (.*)', line)
        if m:
            undefined[m.group(1)] += 1
            failures.append(i + 1)
        if 'Linking CXX executable' in line and target is None and failures:
            target = line.split('Linking CXX executable', 1)[1].strip()
    first = failures[0] if failures else None
    excerpt = []
    if first:
        # Keep bounded context; long command lines are represented by a digest.
        for n in range(max(1, first - 30), min(len(data), first + 30) + 1):
            s = data[n - 1]
            if len(s) > 400:
                s = s[:240] + f' ... [truncated; sha256={hashlib.sha256(s.encode()).hexdigest()}]'
            excerpt.append({'line': n, 'text': s})
    result = {
        'log_sha256': hashlib.sha256(a.log.read_bytes()).hexdigest(),
        'first_lld_undefined_line': first,
        'undefined_symbol_count': len(undefined),
        'undefined_symbols': sorted(undefined),
        'lld_undefined_diagnostic_count': len(failures),
        'context': excerpt,
    }
    a.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ('first_lld_undefined_line', 'undefined_symbol_count', 'lld_undefined_diagnostic_count', 'undefined_symbols')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
