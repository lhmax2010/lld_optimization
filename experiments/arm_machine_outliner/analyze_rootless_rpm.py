#!/usr/bin/env python3
"""Compare the isolated Candidate common RPM with the prior verified Baseline."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
R = E / 'rootless'
OUT = R / 'rpm_analysis'
OUT.mkdir(exist_ok=True)
prior = W / 'experiments/relr_expansion/lwe/baseline/RPMS'
candidate = R / 'package_candidate/rpmbuild/RPMS'
files = {
    'baseline': prior / 'lightweight-web-engine-profile_common-1.5.11-1.armv7l.rpm',
    'candidate': next(candidate.rglob('lightweight-web-engine-profile_common-1.5.11-1.armv7l.rpm')),
}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def command(args, **kwargs):
    p = subprocess.run(args, capture_output=True, timeout=180, **kwargs)
    assert p.returncode == 0, (args, p.stderr[-500:])
    return p.stdout.decode('utf-8', 'replace')


rows = {}
for stage, rpm in files.items():
    dest = OUT / (stage + '-payload')
    dest.mkdir(exist_ok=True)
    first = subprocess.Popen(['rpm2cpio', str(rpm)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    second = subprocess.run(['cpio', '-id', '--quiet', '--no-absolute-filenames'],
                            cwd=dest, stdin=first.stdout, capture_output=True, timeout=180)
    first.stdout.close()
    rc = first.wait(timeout=30)
    assert rc == 0 and second.returncode == 0, (stage, rc, second.stderr[-500:])
    metadata = command(['rpm', '-qp', '--qf', '%{NAME}|%{EPOCHNUM}|%{VERSION}|%{RELEASE}|%{ARCH}|%{BUILDHOST}|%{BUILDTIME}|%{PAYLOADCOMPRESSOR}\n', str(rpm)])
    requires = command(['rpm', '-qp', '--requires', str(rpm)])
    provides = command(['rpm', '-qp', '--provides', str(rpm)])
    (OUT / (stage + '-requires.txt')).write_text(requires)
    (OUT / (stage + '-provides.txt')).write_text(provides)
    payload = {}
    for path in dest.rglob('*'):
        relative = str(path.relative_to(dest))
        if path.is_symlink():
            payload[relative] = {'symlink': str(path.readlink())}
        elif path.is_file():
            payload[relative] = {'bytes': path.stat().st_size, 'sha256': sha(path)}
    rows[stage] = {'rpm_path': str(rpm.relative_to(W)), 'rpm_bytes': rpm.stat().st_size,
                   'rpm_sha256': sha(rpm), 'metadata': metadata.strip(),
                   'requires': sorted(requires.splitlines()),
                   'provides': sorted(provides.splitlines()), 'payload': payload}
    (OUT / (stage + '-rpm.json')).write_text(json.dumps(rows[stage], indent=2) + '\n')
before, after = rows['baseline'], rows['candidate']
changed = sorted(path for path in before['payload'].keys() | after['payload'].keys()
                 if before['payload'].get(path) != after['payload'].get(path))
result = {'baseline_rpm_bytes': before['rpm_bytes'],
          'candidate_rpm_bytes': after['rpm_bytes'],
          'delta_bytes': after['rpm_bytes'] - before['rpm_bytes'],
          'change_percent': 100 * (after['rpm_bytes'] - before['rpm_bytes']) / before['rpm_bytes'],
          'payload_changed_paths': changed,
          'requires_equal': before['requires'] == after['requires'],
          'provides_equal': before['provides'] == after['provides'],
          'metadata_baseline': before['metadata'], 'metadata_candidate': after['metadata']}
(OUT / 'comparison.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
