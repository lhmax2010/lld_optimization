#!/usr/bin/env python3
"""Reduce two same-configuration Driver lit runs to counts and root causes."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re


FAILURES = {'FAIL', 'UNRESOLVED', 'TIMEOUT', 'XPASS'}
MISSING = (r"'([^'/]+)': command not found",
           r"unable to find '([^'/]+)' in path")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    tests = json.loads(path.read_text())['tests']
    failed = {}
    for row in tests:
        if row['code'] in FAILURES:
            names = {tool for pattern in MISSING for tool in re.findall(pattern, row['output'])}
            failed[row['name']] = dict(status=row['code'], missing_tools=sorted(names),
                                       has_opt_in='-fshared-libgcc-helpers' in row['output'])
    return dict(counts=dict(collections.Counter(x['code'] for x in tests)),
                total=len(tests), failures=failed, raw_lit_json_sha256=digest(path))


def main():
    p = argparse.ArgumentParser()
    for arg in ('baseline', 'candidate', 'output'):
        p.add_argument('--'+arg, type=Path, required=True)
    a = p.parse_args()
    base, candidate = read(a.baseline), read(a.candidate)
    new = sorted(candidate['failures'].keys() - base['failures'].keys())
    matched_causes = {name: cause for name,cause in base['failures'].items()
                      if cause == candidate['failures'].get(name)
                      and cause['missing_tools'] and not cause['has_opt_in']}
    result = dict(baseline=base, candidate=candidate, new_failures=new,
                  same_unrelated_failure_causes=matched_causes)
    a.output.write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    print(json.dumps({key:side['counts'] for key,side in zip(('baseline','candidate'),(base,candidate))}
                     | dict(new_failures=new, matching_environment_causes=len(matched_causes)),sort_keys=True))


if __name__ == '__main__':
    main()
