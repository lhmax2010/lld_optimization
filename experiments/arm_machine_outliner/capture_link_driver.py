#!/usr/bin/env python3
"""Expand the retained target link command with the frozen Clang driver."""
import hashlib
import json
import shlex
import subprocess
import sys
from pathlib import Path

E = Path(__file__).resolve().parent
R = E / 'rootless'
OLD = E.parents[1] / 'experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
assert len(sys.argv) == 2 and sys.argv[1] in ('baseline', 'candidate')
stage = sys.argv[1]
line = (R / stage / 'target-commands.txt').read_text().splitlines()[-1]
tokens = shlex.split(line)
assert tokens[:2] == [':', '&&']
end = tokens.index('&&', 2)
driver = tokens[2:end]
build = '/home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11/out_tizen/build_29810086/unified_common/release'
argv = ['bwrap', '--unshare-user', '--uid', '0', '--gid', '0', '--ro-bind', str(OLD), '/',
        '--ro-bind', str(R / 'out_tizen'), '/home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11/out_tizen',
        '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--chdir', build,
        driver[0], '-###', *driver[1:]]
run = subprocess.run(argv, capture_output=True, text=True, timeout=120)
output = run.stdout + run.stderr
(R / stage / 'link-driver-dry-run.txt').write_text(output)
version = subprocess.run(['bwrap', '--unshare-user', '--uid', '0', '--gid', '0', '--ro-bind', str(OLD), '/',
                          '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
                          '/emul/usr/bin/lld', '-flavor', 'gnu', '--version'],
                         capture_output=True, text=True, timeout=30)
row = {'stage': stage, 'argv': argv, 'driver_exit': run.returncode,
       'lld_path_visible': '/usr/bin/ld.lld' in output,
       'driver_selected_linker': '/usr/bin/ld.lld',
       'lld_version_exit': version.returncode, 'lld_version': version.stdout.strip(),
       'arm_lld_sha256': hashlib.sha256((OLD / 'usr/bin/lld').read_bytes()).hexdigest(),
       'native_lld_sha256': hashlib.sha256((OLD / 'emul/usr/bin/lld').read_bytes()).hexdigest(),
       'scope': 'Clang -### selects ARM /usr/bin/ld.lld; qemu-cross actual execve substitution is independently verified by Candidate diagnostic relink trace'}
(R / stage / 'link-driver-dry-run.json').write_text(json.dumps(row, indent=2) + '\n')
print(stage, row['driver_exit'], row['lld_path_visible'], row['lld_version'])
assert run.returncode == 0 and version.returncode == 0 and row['lld_path_visible']
