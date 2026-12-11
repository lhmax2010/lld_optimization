#!/usr/bin/env python3
"""Reduce a private isolated GBS log and execve trace to public-safe counts."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re


def digest(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--attempt', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    logs = a.attempt / 'logs'
    build, trace, resources = [logs / x for x in
                               ('build.log', 'execve.log', 'build-resources.txt')]
    exit_code = int((logs / 'exit-code.txt').read_text().strip())
    first_error = None
    progress = None
    for line in build.open(errors='replace'):
        if re.search(r'\[\s*\d+s\] \[\s*\d+%\]', line):
            progress = re.search(r'\[\s*(\d+)%\]', line).group(1)
        if first_error is None and re.search(r'(^|\s)(fatal error:|error:|FAILED:)', line):
            first_error = re.search(r'(fatal error:|error:|FAILED:)', line).group(1)
    counts = collections.Counter()
    for line in trace.open(errors='replace'):
        if not line.rstrip().endswith('= 0') or 'execve(' not in line:
            continue
        if re.search(r'execve\("/bin/armv7l-tizen-linux-gnueabi-clang(?:\+\+)?"', line):
            counts['clang_driver'] += 1
            if '"-c"' in line:
                counts['compile_driver'] += 1
        if 'execve("/emul/usr/bin/clang-22"' in line:
            counts['host_accel_clang'] += 1
        if 'execve("/usr/bin/ld.lld"' in line:
            counts['lld'] += 1
            if '"-shared"' in line:
                counts['shared_lld'] += 1
        if re.search(r'execve\("(?:/usr/bin/ld|/usr/armv7l-tizen-linux-gnueabi/bin/ld)"', line):
            counts['gnu_ld'] += 1
    root = a.attempt / 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
    tool_hashes = {}
    for label, rel in [('target_clang', 'usr/bin/clang-22'),
                       ('host_accel_clang', 'emul/usr/bin/clang-22'),
                       ('target_lld', 'usr/bin/ld.lld')]:
        path = root / rel
        if path.is_file():
            tool_hashes[label] = digest(path)
    rpmdir = a.attempt / 'GBS-ROOT/local/repos/tizen_unified_standard/armv7l/RPMS'
    rpms = {x.name: dict(bytes=x.stat().st_size, sha256=digest(x))
            for x in sorted(rpmdir.glob('*.rpm'))}
    summary = dict(exit_code=exit_code, last_build_percent=progress,
                   first_error_kind=first_error, execve_counts=dict(counts),
                   build_log_sha256=digest(build), execve_log_sha256=digest(trace),
                   resource_log_sha256=digest(resources) if resources.exists() else None,
                   tool_hashes=tool_hashes, rpm_artifacts=rpms)
    a.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps(dict(exit_code=exit_code, first_error_kind=first_error,
                          execve_counts=dict(counts), rpm_count=len(rpms)), sort_keys=True))


if __name__ == '__main__':
    main()
