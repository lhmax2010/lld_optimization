#!/usr/bin/env python3
"""Compare saved GBS execve traces without publishing their raw argv."""
import argparse
import hashlib
import json
from pathlib import Path
import re


EXTRA = ['--push-state', '--as-needed', '-lgcc_s', '--pop-state']


def commands(path):
    compiles, links = {}, {}
    with path.open(errors='replace') as stream:
        for line in stream:
            if '= 0' not in line or 'execve(' not in line:
                continue
            match = re.search(r'execve\("([^"]+)", (\[.*\]), 0x', line)
            if not match:
                continue
            exe = match[1]
            try:
                argv = json.loads(match[2])
            except json.JSONDecodeError:
                continue
            if '-o' not in argv:
                continue
            target = argv[argv.index('-o') + 1]
            if '/emul//usr/bin/clang-22' == exe and '-c' in argv and target.startswith('subprojects/'):
                compiles[target] = argv
            elif '/emul//usr/bin/lld' == exe and target.startswith('subprojects/'):
                links[target] = argv
    return compiles, links


def normalized_link(base, candidate):
    if len(candidate) != len(base) + len(EXTRA):
        return False, None
    for at in range(len(candidate) - len(EXTRA) + 1):
        if candidate[at:at + len(EXTRA)] == EXTRA and candidate[:at] + candidate[at + len(EXTRA):] == base:
            return True, at
    return False, None


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline-trace', type=Path, required=True)
    p.add_argument('--candidate-trace', type=Path, required=True)
    p.add_argument('--packaged-targets', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    ca, la = commands(a.baseline_trace)
    cb, lb = commands(a.candidate_trace)
    packaged = set(json.loads(a.packaged_targets.read_text())['targets'])
    shared_c = sorted(set(ca) & set(cb))
    shared_l = sorted(set(la) & set(lb))
    other_c = [name for name in shared_c if ca[name] != cb[name]]
    link_bad = []
    after_gcc = []
    for name in shared_l:
        okay, at = normalized_link(la[name], lb[name])
        if not okay:
            link_bad.append(name)
        elif '-lgcc' not in lb[name] or at >= lb[name].index('-lgcc'):
            after_gcc.append(name)
    data = {
        'baseline_compile_commands': len(ca), 'candidate_compile_commands': len(cb),
        'paired_compile_commands': len(shared_c), 'compile_argv_differences': len(other_c),
        'missing_baseline_compiles': len(set(ca) - set(cb)),
        'new_candidate_compiles': len(set(cb) - set(ca)),
        'baseline_link_commands': len(la), 'candidate_link_commands': len(lb),
        'paired_link_commands': len(shared_l),
        'link_not_exact_single_insertion': len(link_bad),
        'link_option_not_before_first_lgcc': len(after_gcc),
        'packaged_targets': len(packaged),
        'packaged_link_pairs': len(packaged & set(shared_l)),
        'packaged_link_exact_single_insertion': sum(name in packaged and name not in link_bad and name not in after_gcc for name in shared_l),
        'link_option': EXTRA,
        'baseline_trace_sha256': hashlib.sha256(a.baseline_trace.read_bytes()).hexdigest(),
        'candidate_trace_sha256': hashlib.sha256(a.candidate_trace.read_bytes()).hexdigest(),
        'compile_mismatch_examples': other_c[:10],
        'link_mismatch_examples': link_bad[:10],
        'option_position_examples': after_gcc[:10],
    }
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(data, indent=2) + '\n')
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
