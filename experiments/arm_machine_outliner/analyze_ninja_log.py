#!/usr/bin/env python3
"""Compare serial common-object compile durations from the retained Ninja log."""
import csv
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path

E = Path(__file__).resolve().parent
R = E / 'rootless'
path = R / 'candidate/.ninja_log'
assert path.is_file()
records = defaultdict(list)
for line in path.read_text().splitlines()[1:]:
    fields = line.split('\t')
    if len(fields) != 5:
        continue
    start, end, _, output, command_hash = fields
    if 'CMakeFiles/starfish_object_library.dir/' not in output or not output.endswith('.obj'):
        continue
    records[output].append((int(end) - int(start), command_hash))
rows = []
for output, builds in sorted(records.items()):
    assert len(builds) >= 2, (output, builds)
    baseline, candidate = builds[-2:]
    rows.append({'object': output, 'baseline_ms': baseline[0],
                 'candidate_ms': candidate[0], 'delta_ms': candidate[0] - baseline[0],
                 'baseline_command_hash': baseline[1], 'candidate_command_hash': candidate[1]})
with (R / 'object-compile-durations.csv').open('w', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
baseline = [r['baseline_ms'] for r in rows]
candidate = [r['candidate_ms'] for r in rows]
with path.open('rb') as stream:
    log_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
summary = {'object_count': len(rows), 'ninja_log_sha256': log_hash,
           'baseline_compile_sum_ms': sum(baseline), 'candidate_compile_sum_ms': sum(candidate),
           'compile_sum_delta_ms': sum(candidate) - sum(baseline),
           'baseline_compile_median_ms': statistics.median(baseline),
           'candidate_compile_median_ms': statistics.median(candidate),
           'command_hash_changed_count': sum(r['baseline_command_hash'] != r['candidate_command_hash'] for r in rows),
           'interpretation': 'single serial target rebuild each; cache/system variability remains; no controlled peak RSS comparison'}
(R / 'compile-duration-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
print(json.dumps(summary, indent=2))
