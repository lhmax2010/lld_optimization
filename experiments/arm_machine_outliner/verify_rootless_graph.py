#!/usr/bin/env python3
"""Prove the common-target Ninja command difference is only -moutline."""
import hashlib
import json
from pathlib import Path

E = Path(__file__).resolve().parent
R = E / 'rootless'
a, b = ((R / s / 'target-commands.txt').read_text().splitlines() for s in ('baseline', 'candidate'))
diffs = []
for index, (left, right) in enumerate(zip(a, b)):
    if left != right:
        diffs.append({'index': index, 'baseline_sha256': hashlib.sha256(left.encode()).hexdigest(),
                      'candidate_sha256': hashlib.sha256(right.encode()).hexdigest(),
                      'target_object_compile': 'starfish_object_library.dir/' in right and ' -c ' in right,
                      'only_added_moutline': right.replace(' -moutline', '') == left,
                      'moutline_count': right.count(' -moutline')})
ok = len(a) == len(b) and bool(diffs) and all(
    row['target_object_compile'] and row['only_added_moutline'] and row['moutline_count'] == 1
    for row in diffs
)
result = {'baseline_command_count': len(a), 'candidate_command_count': len(b),
          'changed_command_count': len(diffs), 'only_target_compile_adds_moutline': ok,
          'changed_commands': diffs}
(R / 'build-graph-diff.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({k: v for k, v in result.items() if k != 'changed_commands'}, indent=2))
raise SystemExit(0 if ok else 1)
