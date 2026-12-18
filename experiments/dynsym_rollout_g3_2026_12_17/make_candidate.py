#!/usr/bin/env python3
"""Render the target-scoped version script into a private spec copy."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

def main():
    p=argparse.ArgumentParser()
    for key in ('baseline-spec','allowlist','closure','candidate-spec','evidence'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    closure=json.loads(a.closure.read_text())
    if closure['status']!='PASS':
        raise SystemExit('source consumer gate not passed')
    names={row['name'] for row in csv.DictReader(a.allowlist.open()) if row['decision']=='RETAIN'}
    names.update(row['name'] for row in closure['lookups'])
    if not names or not all(re.fullmatch(r'[A-Za-z0-9_.$]+',n) for n in names):
        raise SystemExit('unexpected allowlist names')
    mp='{\n  global:\n'+''.join(f'    "{n}";\n' for n in sorted(names))+'  local: *;\n};\n'
    target=(
        'target_link_options(inference-engine-tflite PRIVATE\n'
        '  "LINKER:--version-script=${CMAKE_CURRENT_SOURCE_DIR}/g3-allowlist.map"\n'
        '  "LINKER:--undefined-version")\n'
    )
    graft=("cat > g3-allowlist.map <<'G3_ALLOWLIST'\n"+mp+'G3_ALLOWLIST\n'
           "cat >> CMakeLists.txt <<'G3_LINK_OPTIONS'\n\n"+target+'G3_LINK_OPTIONS\n\n')
    base=a.baseline_spec.read_text()
    anchor='%cmake .\n'
    if base.count(anchor)!=1:
        raise SystemExit('original cmake invocation missing or ambiguous')
    candidate=base.replace(anchor,graft+anchor)
    a.candidate_spec.write_text(candidate)
    h=lambda data:sha256(data.encode()).hexdigest()
    a.evidence.write_text(json.dumps(dict(
        map_names=len(names),map_sha256=h(mp),base_spec_sha256=h(base),
        candidate_spec_sha256=h(candidate),scope='inference-engine-tflite sole CMake DSO target',
        options=['--version-script=<source>/g3-allowlist.map','--undefined-version'],
        CMake_rule=target,
    ),indent=2,sort_keys=True)+'\n')

if __name__=='__main__':
    main()
