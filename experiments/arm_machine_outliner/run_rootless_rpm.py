#!/usr/bin/env python3
"""Try original rpmbuild argv inside a read-only frozen GBS sysroot."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
OLD = W / 'experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
assert len(sys.argv) == 3 and sys.argv[1] in ('baseline', 'candidate') and sys.argv[2] in ('prep', 'full')
stage, phase = sys.argv[1:]
D = E / 'rootless' / ('package_' + stage)
assert (D / 'rpmbuild/SOURCES/lightweight-web-engine.spec').is_file()
spec = '/home/abuild/rpmbuild/SOURCES/lightweight-web-engine.spec'
argv = [
    'bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
    '--unshare-net', '--unshare-pid', '--ro-bind', str(OLD), '/',
    '--bind', str(D / 'rpmbuild'), '/home/abuild/rpmbuild',
    '--bind', str(D / 'var-tmp'), '/var/tmp',
    '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
    '--setenv', 'HOME', '/home/abuild',
    '/usr/bin/rpmbuild', '--define', '__make /usr/bin/make -j1 VERBOSE=1',
    '--define', '_smp_mflags -j1', '--define', '_srcdefattr (-,root,root)',
    '--define', '_topdir /home/abuild/rpmbuild', '--nosignature',
    '--target=armv7l-tizen-linux', '--define', '_build_create_debug 1',
    '-bp' if phase == 'prep' else '-ba', spec,
]
(D / (phase + '-argv.json')).write_text(json.dumps({'argv': argv, 'stage': stage, 'phase': phase}, indent=2) + '\n')
start = time.monotonic()
with (D / (phase + '.log')).open('wb') as log:
    proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        code = proc.wait(timeout=180 if phase == 'prep' else 7200)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        code = 124
result = {'stage': stage, 'phase': phase, 'exit_code': code,
          'elapsed_seconds': time.monotonic() - start}
(D / (phase + '-exit.json')).write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result), flush=True)
sys.exit(code)
