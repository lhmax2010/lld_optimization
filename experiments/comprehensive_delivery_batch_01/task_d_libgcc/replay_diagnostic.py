#!/usr/bin/env python3
"""Replay an existing HarfBuzz subset link read-only, with linker diagnostics.

The original build tree is mounted read-only. All new outputs remain in this
task's diagnostic directory. This is a link diagnostic, not an RPM rebuild.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path('/home/linhao/lss/LLD_Optimization')
HERE = Path(__file__).resolve().parent
SYMS = ('__aeabi_uidivmod', '__aeabi_f2lz')


def actual_argv(side):
    base = ROOT / 'experiments/thinlto_public_perf/runs/harfbuzz' / side
    for line in (base / 'execve.log').open():
        if 'execve("/usr/bin/ld.lld"' not in line or 'libharfbuzz-subset.so.0.60822.0' not in line:
            continue
        left = line.index('[', line.index('execve('))
        right = line.index('], 0x', left) + 1
        return base, json.loads(line[left:right])
    raise RuntimeError(f'no actual subset LLD argv in {side}')


def main(side):
    base, argv = actual_argv(side)
    out = HERE / side
    out.mkdir(parents=True, exist_ok=True)
    (out / 'original-link-argv.json').write_text(json.dumps(argv, indent=2) + '\n')
    argv = argv.copy()
    argv[argv.index('-o') + 1] = '/var/tmp/diagnostic/libharfbuzz-subset-diagnostic.so'
    argv += [f'--trace-symbol={sym}' for sym in SYMS]
    argv += ['--why-extract=/var/tmp/diagnostic/why-extract.txt']

    # Reuse the already recorded namespace/mount layout; force build inputs RO.
    bwrap = json.loads((base / 'command.json').read_text())[:98]
    assert bwrap[74] == '--bind' and bwrap[76] == '/home/abuild/rpmbuild'
    bwrap[74] = '--ro-bind'
    bwrap += ['--bind', str(out), '/var/tmp/diagnostic']
    bwrap += ['/bin/bash', '-c',
              'cd /home/abuild/rpmbuild/BUILD/harfbuzz-8.2.2/src; exec "$@"',
              'diagnostic', *argv]
    (out / 'diagnostic-command.json').write_text(json.dumps(bwrap, indent=2) + '\n')
    proc = subprocess.run(bwrap, capture_output=True, text=True, timeout=180)
    (out / 'stdout.log').write_text(proc.stdout)
    (out / 'stderr.log').write_text(proc.stderr)
    result = {'side': side, 'exit': proc.returncode,
              'original_argv_sha256': hashlib.sha256(json.dumps(actual_argv(side)[1]).encode()).hexdigest(),
              'output_exists': (out / 'libharfbuzz-subset-diagnostic.so').exists()}
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))
    return proc.returncode


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1]))
