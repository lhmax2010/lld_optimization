#!/usr/bin/env python3
"""Summarize matched blocks without using pilot or memory samples as timing data."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import random
from statistics import mean, median, quantiles

from generate import check
from prepare_device import VARIANTS

TIMING = ("process_first_ns", "decoder_init_ns", "decoder_first_ns", "wall_ns", "decode_fps",
          "user_us", "system_us", "minor_faults", "major_faults", "voluntary_cs", "involuntary_cs")
MEMORY = ("code_rss_kib", "code_pss_kib", "process_rss_kib", "process_pss_kib")
PAIRS = tuple(("A1", variant) for variant in VARIANTS[1:]) + (
    ("E0", "E1"), ("A2", "E1"), ("E1", "G1"), ("E1", "S1"))
SUMMARY = ("stage", "scene", "cache_request", "cache_state", "memory_marker", "reference", "candidate",
           "metric", "n", "reference_median", "reference_mean", "reference_IQR", "reference_min", "reference_max",
           "candidate_median", "candidate_mean", "candidate_IQR",
           "candidate_min", "candidate_max", "paired_median_delta", "paired_median_pct", "paired_pct_CI95_lo",
           "paired_pct_CI95_hi", "interpretation")


def bootstrap_pct(values):
    if len(values) < 8:
        return "UNKNOWN", "UNKNOWN"
    state = random.Random(99426)
    distribution = sorted(median(state.choices(values, k=len(values))) for _ in range(1200))
    return distribution[30], distribution[1169]


def summarize(rows):
    strata = defaultdict(dict)
    for row in rows:
        if row["status"] != "PASS":
            continue
        key = tuple(row[k] for k in SUMMARY[:5])
        variant_block = (row["variant"], row["block"])
        check(variant_block not in strata[key], "duplicate observation in paired stratum")
        strata[key][variant_block] = row
    for key, blocks in sorted(strata.items()):
        stage, _, _, _, _ = key
        metrics = MEMORY if stage == "MEMORY" else TIMING
        for ref, arm in PAIRS:
            for metric in metrics:
                values = [(float(r[metric]), float(blocks[(arm, i)][metric]))
                          for (g, i), r in blocks.items() if g == ref and (arm, i) in blocks
                          and r[metric] != "UNKNOWN" and blocks[(arm, i)][metric] != "UNKNOWN"]
                if not values:
                    continue
                references, candidates = zip(*values)
                absolute = [b-a for a, b in values]
                ratios = [(b/a-1)*100 for a, b in values if a > 0]
                ratio = median(ratios) if len(ratios) == len(values) else "UNKNOWN"
                lo, hi = bootstrap_pct(ratios) if ratio != "UNKNOWN" else ("UNKNOWN", "UNKNOWN")
                if lo == "UNKNOWN":
                    verdict = "DESCRIPTIVE_OR_ZERO_DENOMINATOR"
                elif lo <= 0 <= hi:
                    verdict = "INCONCLUSIVE"
                else:
                    verdict = "EXPLORATORY_INTERVAL_EXCLUDES_ZERO"
                def descriptive(samples):
                    q = quantiles(samples, n=4, method="inclusive") if len(samples) > 1 else [0, 0, 0]
                    return median(samples), mean(samples), q[2]-q[0], min(samples), max(samples)
                numbers = (len(values), *descriptive(references), *descriptive(candidates), median(absolute), ratio, lo, hi)
                yield (*key, ref, arm, metric, *(round(v, 6) if isinstance(v, float) else v for v in numbers), verdict)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    with a.raw.open() as source, a.out.open("x", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(SUMMARY)
        writer.writerows(summarize(csv.DictReader(source, delimiter="\t")))
