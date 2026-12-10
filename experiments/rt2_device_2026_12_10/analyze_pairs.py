#!/usr/bin/env python3
"""Exploratory paired median/IQR and percentile-bootstrap intervals."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
import random
from pathlib import Path
import statistics


METRICS = ('u32_ns', 's32_ns', 'u64_ns')


def pct(values, at):
    data = sorted(values)
    index = (len(data) - 1) * at
    low = int(index)
    high = min(low + 1, len(data) - 1)
    return data[low] * (high - index) + data[high] * (index - low)


def describe(values, rng, draws):
    n = len(values)
    boots = [statistics.median(values[rng.randrange(n)] for _ in range(n))
             for _ in range(draws)]
    return {'n': n, 'median': statistics.median(values),
            'q1': pct(values, .25), 'q3': pct(values, .75),
            'iqr': pct(values, .75) - pct(values, .25),
            'median_ci95': [pct(boots, .025), pct(boots, .975)],
            'min': min(values), 'max': max(values)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--raw', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--draws', type=int, default=10000)
    a = p.parse_args()
    rows = list(csv.DictReader(a.raw.open()))
    if len(rows) != 44 or a.draws > 20000:
        raise SystemExit('expected 44 fixed RT2a runs and bounded resampling')
    rng = random.Random(12010)
    groups = defaultdict(list)
    for row in rows:
        groups[row['pair_name']].append(row)
    summary = {'raw_csv_sha256': hashlib.sha256(a.raw.read_bytes()).hexdigest(),
               'bootstrap_seed': 12010, 'bootstrap_draws': a.draws,
               'pair_results': {}}
    for name, group in groups.items():
        paired = defaultdict(dict)
        for row in group:
            if int(row['warmup']):
                continue
            paired[int(row['pair'])][row['variant']] = row
        challenger = 'D' if name == 'S_vs_D' else 'H'
        if len(paired) != 10 or any(set(x) != {'S', challenger} for x in paired.values()):
            raise SystemExit('incomplete paired rounds')
        result = {'measured_pairs': 10, 'discarded_warmup_pairs': 1,
                  'checksums_equal': len({r['checksum'] for r in group}) == 1,
                  'frequency_khz_range': [min(int(r[k]) for r in group for k in ('freq_pre_khz','freq_post_khz')),
                                          max(int(r[k]) for r in group for k in ('freq_pre_khz','freq_post_khz'))],
                  'temperature_millic_range': [min(int(r[k]) for r in group for k in ('temp_pre_millic','temp_post_millic')),
                                                max(int(r[k]) for r in group for k in ('temp_pre_millic','temp_post_millic'))],
                  'metrics': {}}
        for metric in METRICS:
            base = [float(paired[i]['S'][metric]) for i in sorted(paired)]
            cand = [float(paired[i][challenger][metric]) for i in sorted(paired)]
            diffs = [b - x for x, b in zip(base, cand)]
            ratios = [b / x for x, b in zip(base, cand)]
            result['metrics'][metric] = {
                'S': describe(base, rng, a.draws),
                challenger: describe(cand, rng, a.draws),
                'paired_delta_ns': describe(diffs, rng, a.draws),
                'paired_ratio': describe(ratios, rng, a.draws),
            }
        summary['pair_results'][name] = result
    a.output.write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({'checksums_equal': {n:x['checksums_equal'] for n,x in summary['pair_results'].items()},
                      'raw_sha256': summary['raw_csv_sha256']}))


if __name__ == '__main__':
    main()
