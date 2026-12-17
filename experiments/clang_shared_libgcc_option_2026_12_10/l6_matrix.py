#!/usr/bin/env python3
"""Check final link argv in paired Clang -### boundary runs."""
import argparse
import csv
import json
from pathlib import Path
import shlex
import subprocess


OPT = '-fshared-libgcc-helpers'
OFF = '-fno-shared-libgcc-helpers'
HELPER = ['--push-state', '--as-needed', '-lgcc_s', '--pop-state']
TARGETS = {'arm': ('armv7l-tizen-linux-gnueabi', '-marm'),
           'thumb': ('armv7l-tizen-linux-gnueabi', '-mthumb'),
           'aarch64': ('aarch64-linux-gnu',),
           'x86_64': ('x86_64-linux-gnu',)}
CASES = ('default', '-shared', '-static', '-static-pie', '-static-libgcc',
         '-shared-libgcc', '-nostdlib', '-nodefaultlibs', '--rtlib=compiler-rt',
         '-lgcc', '-Wl,-lgcc', '-Wl,-Bstatic', '-Wl,--as-needed', OFF)
NO_INSERT = {'-static', '-static-pie', '-static-libgcc', '-nostdlib',
             '-nodefaultlibs', '--rtlib=compiler-rt', '-Wl,-Bstatic', OFF}


def final_link(stderr):
    matches = []
    for line in stderr.splitlines():
        if not line.lstrip().startswith('"'):
            continue
        args = shlex.split(line.replace('\\$', '$'))
        if args and Path(args[0]).name in ('ld.lld', 'lld', 'ld'):
            matches.append(args)
    if len(matches) != 1:
        raise ValueError(f'expected a single final link job, saw {len(matches)}')
    return matches[0]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--bin', type=Path, required=True)
    p.add_argument('--lld', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True)
    dummy = a.output / 'driver-only.o'
    dummy.touch()
    rows, evidence = [], []
    for arch, (triple, *mode) in TARGETS.items():
        for driver in ('clang', 'clang++'):
            for case in CASES:
                common = [str(a.bin / driver), '-###', '--target=' + triple,
                          '--ld-path=' + str(a.lld), *mode, str(dummy), '-o', 'driver-only']
                flags = [] if case == 'default' else [case]
                commands = [common + flags, common + [OPT] + flags]
                errors = []
                links = []
                for command in commands:
                    result = subprocess.run(command, text=True, capture_output=True, timeout=20)
                    errors.append(result.stderr)
                    links.append(final_link(result.stderr) if not result.returncode else None)
                base, candidate = links
                active = arch in ('arm', 'thumb') and case not in NO_INSERT
                index = None
                wanted = base
                if active and base is not None:
                    user_count = 1 if case in ('-lgcc', '-Wl,-lgcc') else 0
                    gcc = [i for i, token in enumerate(base) if token == '-lgcc']
                    index = gcc[user_count] if len(gcc) > user_count else None
                    if index is not None:
                        wanted = base[:index] + HELPER + base[index:]
                ok = candidate is not None and candidate == wanted and (not active or index is not None)
                why = 'exact helper insertion' if active else 'unchanged final argv'
                if not ok:
                    why = 'unexpected token change' if not active else 'incorrect generated archive boundary or insertion'
                rows.append(dict(architecture=arch, driver=driver, case=case, expected_insert=active,
                                 first_generated_lgcc=index if index is not None else '',
                                 status='PASS' if ok else 'FAIL', detail=why))
                evidence.append(dict(case=rows[-1], commands=commands, links=links, diagnostics=errors))
    (a.output / 'matrix.local.json').write_text(json.dumps(evidence, indent=2)+'\n')
    with (a.output/'matrix.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    failed = [row for row in rows if row['status']=='FAIL']
    print(json.dumps(dict(cases=len(rows), passed=len(rows)-len(failed), failures=failed)))


if __name__ == '__main__':
    main()
