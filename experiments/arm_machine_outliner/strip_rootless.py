#!/usr/bin/env python3
"""Reproduce the RPM debug split on target-level ELFs without making an RPM."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
R = E / 'rootless'
OLD = W / 'experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
assert len(sys.argv) == 2 and sys.argv[1] in ('baseline', 'candidate')
stage = sys.argv[1]
d = R / stage
target = 'liblightweight-web-engine.common-impl.so'
assert (d / target).is_file()
args = ['bwrap', '--unshare-user', '--uid', '0', '--gid', '0', '--ro-bind', str(OLD), '/',
        '--bind', str(d), '/mnt', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
        '/usr/bin/eu-strip', '-R', '.comment', '-f', '/mnt/' + target + '.debug',
        '-F', target + '.debug', '-o', '/mnt/packaged-like.so', '/mnt/' + target]
p = subprocess.run(args, capture_output=True, timeout=180)
assert p.returncode == 0, p.stderr[-500:]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


file = d / 'packaged-like.so'
row = {'stage': stage, 'argv': args, 'bytes': file.stat().st_size,
       'sha256': sha(file), 'unstripped_sha256': sha(d / target),
       'scope': 'same eu-strip options for A/B; no RPM package built'}
(d / 'strip-result.json').write_text(json.dumps(row, indent=2) + '\n')
print(stage, row['bytes'], row['sha256'])
