#!/usr/bin/env python3
"""Summarize two local Clang Driver lit logs without publishing raw paths."""
import argparse
import hashlib
import json
from pathlib import Path
import re


LABELS = {'Total Discovered Tests': 'discovered', 'Unsupported': 'unsupported',
          'Passed': 'passed', 'Expectedly Failed': 'expected_fail', 'Failed': 'failed'}


def record(path):
    text = path.read_text(errors='replace')
    counts = {}
    for label, key in LABELS.items():
        matches = re.findall(r'^\s*' + re.escape(label) + r'\s*:\s*(\d+)', text, re.M)
        if not matches:
            raise ValueError('lit summary missing: ' + label)
        counts[key] = int(matches[-1])
    failures = sorted(set(re.findall(r'^FAIL: Clang :: Driver/([^\s]+)', text, re.M)))
    return {'counts': counts, 'failed_test_names': failures,
            'raw_log_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    base, cand = record(a.baseline), record(a.candidate)
    result = {'baseline': base, 'candidate': cand,
              'new_failures': sorted(set(cand['failed_test_names']) - set(base['failed_test_names'])),
              'resolved_failures': sorted(set(base['failed_test_names']) - set(cand['failed_test_names']))}
    a.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'baseline': base['counts'], 'candidate': cand['counts'],
                      'new_failures': result['new_failures']}))


if __name__ == '__main__':
    main()
