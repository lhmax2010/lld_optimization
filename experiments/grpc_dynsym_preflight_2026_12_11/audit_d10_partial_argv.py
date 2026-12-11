#!/usr/bin/env python3
"""Compare completed Candidate execve argv against an unchanged Baseline prefix."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re


def read(path):
    comp, links = Counter(), Counter()
    parse_fail = 0
    for line in path.open(errors='replace'):
        if 'execve(' not in line or not line.rstrip().endswith('= 0'):
            continue
        match = re.search(r'execve\("([^"]+)"\s*,\s*\[', line)
        if not match:
            continue
        executable = match.group(1)
        if executable not in ('/bin/armv7l-tizen-linux-gnueabi-clang',
                              '/bin/armv7l-tizen-linux-gnueabi-clang++',
                              '/usr/bin/ld.lld'):
            continue
        try:
            pos = line.index('[', line.index('execve('))
            args, _ = json.JSONDecoder().raw_decode(line[pos:])
        except (ValueError, IndexError):
            parse_fail += 1
            continue
        if executable.startswith('/bin/armv7l-tizen-linux-gnueabi-clang') and '-c' in args:
            comp[tuple(args)] += 1
        elif executable == '/usr/bin/ld.lld':
            links[tuple(args)] += 1
    return comp, links, parse_fail


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    bc, bl, bbad = read(a.baseline)
    cc, cl, cbad = read(a.candidate)
    flag_names = ('--version-script=', '--undefined-version')
    normalized = Counter()
    flags = Counter()
    for argv, count in cl.items():
        for name in flag_names:
            flags[name] += sum(x.startswith(name) for x in argv) * count
        normalized[tuple(x for x in argv if not any(x.startswith(f) for f in flag_names))] += count
    out = {
        'baseline_compile_count': bc.total(),
        'candidate_compile_count': cc.total(),
        'candidate_compile_argv_absent_from_baseline': (cc - bc).total(),
        'baseline_link_count': bl.total(),
        'candidate_link_count': cl.total(),
        'candidate_link_argv_after_removing_two_flags_absent_from_baseline': (normalized - bl).total(),
        'candidate_link_flag_occurrences': dict(flags),
        'parse_failures': {'baseline': bbad, 'candidate': cbad},
    }
    a.output.write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
    print(json.dumps(out, sort_keys=True))


if __name__ == '__main__':
    main()
