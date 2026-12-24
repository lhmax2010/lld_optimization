#!/usr/bin/env python3
"""Publish the bounded %check summary from the E-1b GBS log."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('attempt', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    attempt = args.attempt
    log = attempt / 'logs/build.log'
    e1 = Path(__file__).resolve().parent / 'e1-test-summary.py'
    evidence = runpy.run_path(str(e1))['inspect'](log)
    text = log.read_text(errors='replace')
    evidence['gbs_exit'] = int((attempt / 'logs/exit-code.txt').read_text())
    evidence['ran_check'] = 'Executing(%check)' in text
    dependency_lines = re.findall(
        r'\[\s*(\d+)/(\d+)\]\s+(?:keeping|cumulate|installing)\s+(\S+)', text)
    installed = {name for _, _, name in dependency_lines}
    evidence['install_log_nvr_count'] = len(installed)
    expected = {Path(line.split(' ', 1)[1]).name.rsplit('.', 2)[0]
                for line in (attempt / 'solve.txt').read_text().splitlines() if line.endswith('.rpm')}
    evidence['install_log_matches_frozen_nvrs'] = expected == installed
    evidence['install_log_missing_nvrs'] = sorted(expected - installed)
    evidence['install_log_extra_nvrs'] = sorted(installed - expected)
    trace = attempt / 'logs/execve.log'
    if trace.is_file():
        with trace.open('rb') as stream:
            evidence['execve_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    evidence['test_count_complete'] = (
        evidence['declared_test_counts'] == [1617]
        and evidence['pass_count'] + evidence['fail_count'] == 1617)
    if not evidence['test_count_complete'] and evidence['gbs_exit']:
        first = re.search(r'(?im)^.*(?:expansion error|error:|ERROR|failed to|permission denied|incorrect password|no valid sudoers).*$', text)
        if first:
            window = text[:first.start()].splitlines()[-30:] + text[first.start():].splitlines()[:31]
            (attempt / 'logs/first-error.private.txt').write_text('\n'.join(window) + '\n')
            evidence['first_error_local'] = True
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + '\n')
    print(json.dumps({k: evidence[k] for k in (
        'gbs_exit', 'ran_check', 'test_count_complete', 'pass_count', 'fail_count',
        'install_log_nvr_count', 'install_log_matches_frozen_nvrs')}))


if __name__ == '__main__':
    main()
