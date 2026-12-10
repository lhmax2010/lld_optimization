#!/usr/bin/env python3
"""Summarize paired timing and separately sampled memory without raw publication."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import random

from analyze_pairs import describe


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--timing', type=Path, required=True)
    p.add_argument('--memory', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    timing = list(csv.DictReader(a.timing.open()))
    memory = list(csv.DictReader(a.memory.open()))
    if len(timing) != 44 or len(memory) != 6:
        raise SystemExit('incomplete timing or memory sample set')
    rng = random.Random(12010)
    result = {'timing_raw_sha256': hashlib.sha256(a.timing.read_bytes()).hexdigest(),
              'memory_raw_sha256': hashlib.sha256(a.memory.read_bytes()).hexdigest(),
              'bootstrap_seed': 12010, 'bootstrap_draws': 10000,
              'timing': {}, 'memory': {}}
    for workload in ('wav', 'compute'):
        pairs = defaultdict(dict)
        for row in timing:
            if row['workload'] == workload and not int(row['warmup']):
                pairs[int(row['pair'])][row['variant']] = row
        if len(pairs) != 10 or any(set(x) != {'A', 'B'} for x in pairs.values()):
            raise SystemExit(f'incomplete {workload} pairing')
        metrics = {}
        for field in ('real_s', 'user_s', 'sys_s'):
            base = [float(pairs[i]['A'][field]) for i in sorted(pairs)]
            cand = [float(pairs[i]['B'][field]) for i in sorted(pairs)]
            metrics[field] = {
                'A': describe(base, rng, 10000), 'B': describe(cand, rng, 10000),
                'paired_delta_B_minus_A': describe([b-a for a,b in zip(base,cand)], rng, 10000),
                'paired_ratio_B_over_A': describe([b/a for a,b in zip(base,cand)], rng, 10000),
            }
        rows = [r for r in timing if r['workload'] == workload]
        result['timing'][workload] = {'measured_pairs': 10, 'warmup_pairs_discarded': 1,
              'freq_khz_range': [min(int(r[k]) for r in rows for k in ('freq_pre_khz','freq_post_khz')),
                                 max(int(r[k]) for r in rows for k in ('freq_pre_khz','freq_post_khz'))],
              'temp_millic_range': [min(int(r[k]) for r in rows for k in ('temp_pre_millic','temp_post_millic')),
                                    max(int(r[k]) for r in rows for k in ('temp_pre_millic','temp_post_millic'))],
              'metrics': metrics}
    fields = [k for k in memory[0] if k.endswith('_kib')]
    for field in fields:
        a_values = [float(r[field]) for r in memory if r['side']=='A']
        b_values = [float(r[field]) for r in memory if r['side']=='B']
        if len(a_values) != 3 or len(b_values) != 3:
            raise SystemExit('memory samples are not balanced')
        result['memory'][field] = {'A': describe(a_values,rng,10000),
                                   'B': describe(b_values,rng,10000),
                                   'median_delta_B_minus_A': sorted(b_values)[1]-sorted(a_values)[1],
                                   'paired_delta_B_minus_A': describe(
                                       [b-a for a,b in zip(a_values,b_values)],rng,10000)}
    a.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'timing_sha256': result['timing_raw_sha256'],
                      'memory_sha256': result['memory_raw_sha256']}))


if __name__ == '__main__':
    main()
