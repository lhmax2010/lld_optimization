#!/usr/bin/env python3
"""Rebuild only the LWE common target in a rootless copy of the verified sysroot.

This fallback produces target-level evidence, not a GBS RPM or a full package build.
"""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
R = E / 'rootless'
OLD = W / 'experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
GBS_LOG = W / 'experiments/relr_expansion/lwe/baseline/logs/build.log'
SOURCE = '/home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11'
BUILD = SOURCE + '/out_tizen/build_29810086/unified_common/release'
TARGET = 'starfish.shared_library'
assert len(sys.argv) == 2 and sys.argv[1] in ('baseline', 'candidate')
stage = sys.argv[1]
assert (R / 'out_tizen/build_29810086/unified_common/release/build.ninja').is_file(), 'wait for copy to finish'
overlay = R / (stage + '-starfish.cmake')
assert overlay.is_file()
out = R / stage
out.mkdir(exist_ok=True)
gbs_log = GBS_LOG.read_text(errors='replace')
flags = {}
for name in ('CFLAGS', 'CXXFLAGS', 'LDFLAGS'):
    values = re.findall(r'^\[[^\n]+\] \+ ' + name + r"='([^']*)'$", gbs_log, re.M)
    assert values, name
    flags[name] = values[-1]
argv = [
    '/usr/bin/bwrap', '--die-with-parent', '--unshare-user', '--uid', '0',
    '--gid', '0', '--unshare-net', '--unshare-pid', '--ro-bind', str(OLD), '/',
    '--bind', str(R / 'out_tizen'), SOURCE + '/out_tizen',
    '--ro-bind', str(overlay), SOURCE + '/build/starfish.cmake',
    '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
    '--setenv', 'HOME', '/root', '--setenv', 'TMPDIR', '/tmp',
    *[item for name, value in flags.items() for item in ('--setenv', name, value)],
    '/usr/bin/ninja', '-C', BUILD, '-j1', '-d', 'keeprsp', TARGET,
]
(out / 'argv.json').write_text(json.dumps({'argv': argv, 'stage': stage, 'GBS_flags': flags}, indent=2) + '\n')
start = time.monotonic()
with (out / 'build.log').open('wb') as log:
    proc = subprocess.Popen(['/usr/bin/time', '-v', '-o', str(out / 'resources.txt'), *argv],
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        rc = proc.wait(timeout=7200)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        rc = 124
(out / 'exit.json').write_text(json.dumps({'exit_code': rc,
                                           'elapsed_seconds': time.monotonic() - start}, indent=2) + '\n')
print(stage, 'exit', rc, 'elapsed', round(time.monotonic() - start, 1), flush=True)
if rc:
    sys.exit(rc)
elf = R / 'out_tizen/build_29810086/unified_common/release/lib/liblightweight-web-engine.common-impl.so'
assert elf.is_file()
destination = out / elf.name
with elf.open('rb') as source, destination.open('wb') as sink:
    while chunk := source.read(8 << 20):
        sink.write(chunk)
(out / 'elf.json').write_text(json.dumps({'sha256': hashlib.sha256(destination.read_bytes()).hexdigest(),
                                          'bytes': destination.stat().st_size}, indent=2) + '\n')
control = R / 'out_tizen/build_29810086/unified_common/release'
for relative in ('build.ninja', 'CMakeCache.txt', 'CMakeFiles/starfish.shared_library.rsp'):
    source = control / relative
    if source.is_file():
        shutil.copy2(source, out / Path(relative).name)
graph_argv = argv[:argv.index('/usr/bin/ninja') + 1] + ['-C', BUILD, '-t', 'commands', TARGET]
graph = subprocess.run(graph_argv, capture_output=True, timeout=120)
assert graph.returncode == 0, graph.stderr[-500:]
(out / 'target-commands.txt').write_bytes(graph.stdout)
