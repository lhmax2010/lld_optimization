#!/usr/bin/env python3
"""Load rebuilt target ELFs using the prior isolated QEMU harness and sysroot."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
R = E / 'rootless'
OLD = W / 'experiments/relr_expansion/lwe'
SYSROOT = OLD / 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
HARNESS = OLD / 'runtime/loader_smoke'
TARGET = 'liblightweight-web-engine.common-impl.so'
PAYLOAD = R / 'runtime/payload'
PAYLOAD.mkdir(parents=True, exist_ok=True)
for path in (OLD / 'runtime/baseline').glob('*.so'):
    if path.name != TARGET:
        shutil.copy2(path, PAYLOAD / path.name)
(PAYLOAD / TARGET).touch(exist_ok=True)


def sha(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


identities = {name: sha(path) for name, path in {
    'harness': HARNESS, 'qemu': SYSROOT / 'usr/bin/qemu-arm',
    'loader': SYSROOT / 'lib/ld-linux.so.3', 'libc': SYSROOT / 'lib/libc.so.6',
}.items()}
rows = []
for stage in ('baseline', 'candidate'):
    elf = R / stage / 'packaged-like.so'
    assert elf.is_file()
    out = R / 'runtime' / stage
    out.mkdir(exist_ok=True)
    argv = [
        'bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
        '--unshare-net', '--unshare-pid', '--ro-bind', str(SYSROOT), '/',
        '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
        '--ro-bind', str(PAYLOAD), '/tmp/payload',
        '--ro-bind', str(elf), '/tmp/payload/' + TARGET,
        '--ro-bind', str(HARNESS), '/tmp/loader_smoke',
        '--setenv', 'LD_LIBRARY_PATH', '/tmp/payload',
        '/usr/bin/qemu-arm', '-L', '/', '/lib/ld-linux.so.3',
        '/tmp/loader_smoke', '/tmp/payload/' + TARGET,
    ]
    attempts = []
    for i in range(3):
        try:
            p = subprocess.run(argv, capture_output=True, timeout=30)
            rc, output = p.returncode, p.stdout + p.stderr
        except subprocess.TimeoutExpired as error:
            rc, output = 'TIMEOUT', (error.stdout or b'') + (error.stderr or b'')
        (out / f'run-{i}.log').write_bytes(output)
        passed = rc == 0 and output.count(b'PASS round=') == 3 and b'PASS missing_library=expected_error' in output
        attempts.append({'exit_code': rc, 'passed': passed, 'output_sha256': hashlib.sha256(output).hexdigest()})
        if not passed:
            break
    rows.append({'stage': stage, 'elf_sha256': sha(elf), 'argv': argv,
                 'attempts': attempts, 'status': 'PASS' if len(attempts) == 3 and all(x['passed'] for x in attempts) else 'FAIL'})
    if rows[-1]['status'] == 'FAIL':
        break
(R / 'runtime/result.json').write_text(json.dumps({'identities': identities, 'scope': 'isolated QEMU loader smoke only; no business or EHABI exception-path validation', 'results': rows}, indent=2) + '\n')
print(json.dumps([{'stage': x['stage'], 'status': x['status']} for x in rows]))
sys.exit(0 if len(rows) == 2 and all(x['status'] == 'PASS' for x in rows) else 1)
