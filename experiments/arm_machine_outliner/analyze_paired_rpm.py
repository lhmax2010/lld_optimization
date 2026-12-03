#!/usr/bin/env python3
"""Compare complete rootless RPM builds and retain their package identities."""
import csv
import hashlib
import json
import subprocess
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
OUT = E / 'rootless/rpm_analysis'
OUT.mkdir(exist_ok=True)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(*args):
    p = subprocess.run(args, check=True, capture_output=True, text=True, timeout=180)
    return p.stdout


def packages(stage):
    d = E / f'rootless/package_{stage}/rpmbuild/RPMS/armv7l'
    return {p.name: p for p in sorted(d.glob('*.rpm'))}


base, cand = packages('baseline'), packages('candidate')
assert base and base.keys() == cand.keys(), (list(base), list(cand))
rows = []
for name in base:
    b, c = base[name], cand[name]
    row = {
        'rpm': name, 'baseline_bytes': b.stat().st_size,
        'candidate_bytes': c.stat().st_size,
        'delta_bytes': c.stat().st_size - b.stat().st_size,
        'baseline_sha256': sha(b), 'candidate_sha256': sha(c),
    }
    row['change_percent'] = 100 * row['delta_bytes'] / row['baseline_bytes']
    rows.append(row)
with (OUT / 'paired-package-sizes.csv').open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

name = 'lightweight-web-engine-profile_common-1.5.11-1.armv7l.rpm'
assert name in base
dump = {}
for stage, p in [('baseline', base[name]), ('candidate', cand[name])]:
    dump[stage] = run('rpm', '-qp', '--dump', str(p))
    (OUT / f'paired-{stage}-rpm-dump.txt').write_text(dump[stage])
    for kind in ('requires', 'provides'):
        (OUT / f'paired-{stage}-{kind}.txt').write_text(
            run('rpm', '-qp', '--' + kind, str(p)))

def parse_dump(raw):
    result = {}
    for line in raw.splitlines():
        parts = line.split(' ')
        assert len(parts) >= 10, line
        result[parts[0]] = {
            'bytes': int(parts[1]), 'mtime': int(parts[2]),
            'digest': parts[3], 'mode': parts[4],
            'owner': parts[5], 'group': parts[6],
            'link_target': parts[9],
        }
    return result

b, c = map(parse_dump, (dump['baseline'], dump['candidate']))
all_paths = sorted(b.keys() | c.keys())
changed_content = [p for p in all_paths if b.get(p, {}).get('digest') != c.get(p, {}).get('digest')]
changed_mtime = [p for p in all_paths if b.get(p, {}).get('mtime') != c.get(p, {}).get('mtime')]
other_metadata = [p for p in all_paths if b.get(p, {}).get('mode') != c.get(p, {}).get('mode')
                  or b.get(p, {}).get('owner') != c.get(p, {}).get('owner')
                  or b.get(p, {}).get('group') != c.get(p, {}).get('group')
                  or b.get(p, {}).get('link_target') != c.get(p, {}).get('link_target')]
target = '/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so'
assert changed_content == [target], changed_content
assert not other_metadata, other_metadata
data = {
    'baseline_main_rpm_sha256': sha(base[name]),
    'candidate_main_rpm_sha256': sha(cand[name]),
    'baseline_main_rpm_bytes': base[name].stat().st_size,
    'candidate_main_rpm_bytes': cand[name].stat().st_size,
    'delta_main_rpm_bytes': cand[name].stat().st_size - base[name].stat().st_size,
    'change_main_rpm_percent': 100 * (cand[name].stat().st_size - base[name].stat().st_size) / base[name].stat().st_size,
    'changed_content_paths': changed_content,
    'changed_mtime_paths': changed_mtime,
    'other_metadata_changed_paths': other_metadata,
    'requires_equal': (OUT / 'paired-baseline-requires.txt').read_bytes() == (OUT / 'paired-candidate-requires.txt').read_bytes(),
    'provides_equal': (OUT / 'paired-baseline-provides.txt').read_bytes() == (OUT / 'paired-candidate-provides.txt').read_bytes(),
    'target_baseline_bytes': b[target]['bytes'],
    'target_candidate_bytes': c[target]['bytes'],
}
(OUT / 'paired-comparison.json').write_text(json.dumps(data, indent=2) + '\n')
print(json.dumps(data, indent=2))
