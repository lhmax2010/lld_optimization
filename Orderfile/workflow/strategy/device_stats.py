#!/usr/bin/env python3
"""Summarize matched blocks without using pilot or memory samples as timing data."""
import argparse
from collections import defaultdict
import csv
from math import comb
from pathlib import Path
import random
from statistics import correlation, mean, median, quantiles

from generate import check
from prepare_device import VARIANTS

TIMING = ("process_first_ns", "decoder_init_ns", "decoder_first_ns", "wall_ns", "decode_fps",
          "user_us", "system_us", "total_cpu_us", "minor_faults", "major_faults", "voluntary_cs", "involuntary_cs")
MEMORY = ("code_rss_kib", "code_pss_kib", "process_rss_kib", "process_pss_kib")
PAIRS = tuple(("A1", variant) for variant in VARIANTS[1:]) + (
    ("E0", "E1"), ("A2", "E1"), ("E1", "G1"), ("E1", "S1"))
SUMMARY = ("stage", "scene", "cache_request", "cache_state", "memory_marker", "reference", "candidate",
           "metric", "n", "reference_median", "reference_mean", "reference_IQR", "reference_min", "reference_max",
           "candidate_median", "candidate_mean", "candidate_IQR",
           "candidate_min", "candidate_max", "paired_median_delta", "paired_median_pct", "paired_pct_CI95_lo",
           "paired_pct_CI95_hi", "paired_lower", "paired_higher", "paired_ties",
           "paired_sign_test_p_two_sided", "interpretation")
BOOTSTRAP_DRAWS = 20_000
FREQ_HEADER = ("scene", "cache_request", "reference", "candidate", "n", "start_freq_min_kHz",
               "start_freq_median_kHz", "start_freq_max_kHz", "freq_latency_pearson_r",
               "paired_median_pct", "same_start_freq_pairs", "same_start_freq_median_pct")


def bootstrap_pct(values):
    if len(values) < 8:
        return "UNKNOWN", "UNKNOWN"
    state = random.Random(99426)
    distribution = sorted(median(state.choices(values, k=len(values))) for _ in range(BOOTSTRAP_DRAWS))
    tail = BOOTSTRAP_DRAWS // 40
    return distribution[tail], distribution[-tail-1]


def paired_sign(differences, report_p):
    lower = sum(value < 0 for value in differences)
    higher = sum(value > 0 for value in differences)
    n = lower + higher
    p = (min(1, 2 * sum(comb(n, k) for k in range(min(lower, higher)+1)) / (2**n))
         if n and report_p else "UNKNOWN")
    return lower, higher, len(differences) - n, p


def total_cpu(row):
    known = [row["user_us"], row["system_us"]]
    return sum(int(value) for value in known) if all(value.isdigit() for value in known) else "UNKNOWN"


def summarize(rows):
    strata = defaultdict(dict)
    for row in rows:
        if row["status"] != "PASS":
            continue
        key = tuple(row[k] for k in SUMMARY[:5])
        variant_block = (row["variant"], row["block"])
        check(variant_block not in strata[key], "duplicate observation in paired stratum")
        strata[key][variant_block] = {**row, "total_cpu_us": total_cpu(row)}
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
                lower, higher, ties, p = paired_sign(absolute, stage in ("STARTUP", "STEADY"))
                if lo == "UNKNOWN":
                    verdict = "DESCRIPTIVE_OR_ZERO_DENOMINATOR"
                elif lo <= 0 <= hi:
                    verdict = "INCONCLUSIVE"
                elif p == "UNKNOWN" or p >= 0.05:
                    verdict = "EXPLORATORY_INTERVAL_EXCLUDES_ZERO_SIGN_TEST_INCONCLUSIVE"
                else:
                    verdict = "EXPLORATORY_INTERVAL_AND_SIGN_TEST_DIRECTION"
                def descriptive(samples):
                    q = quantiles(samples, n=4, method="inclusive") if len(samples) > 1 else [0, 0, 0]
                    return median(samples), mean(samples), q[2]-q[0], min(samples), max(samples)
                numbers = (len(values), *descriptive(references), *descriptive(candidates), median(absolute), ratio, lo, hi,
                           lower, higher, ties, p)
                yield (*key, ref, arm, metric, *(round(v, 6) if isinstance(v, float) else v for v in numbers), verdict)


def frequency_sensitivity(rows):
    strata = defaultdict(dict)
    cold = []
    for row in rows:
        if row["stage"] != "STARTUP" or row["status"] != "PASS" or not row["cpu_start_kHz"].isdigit():
            continue
        sample = (int(row["cpu_start_kHz"]), int(row["process_first_ns"]))
        strata[row["scene"], row["cache_request"], row["cache_state"]][row["variant"], row["block"]] = sample
        if row["cache_state"] == "VERIFIED_FILE_COLD":
            cold.append(sample)
    if cold:
        frequencies, times = zip(*cold)
        r = correlation(frequencies, times) if len(set(frequencies)) > 1 and len(set(times)) > 1 else None
        yield ("ALL", "cold", "-", "-", len(cold), min(frequencies), median(frequencies), max(frequencies),
               round(r, 6) if r is not None else "UNKNOWN", "-", "-", "-")
    for (scene, mode, _), blocks in sorted(strata.items()):
        for ref, arm in (("A1", "E1"), ("E1", "G1"), ("E1", "S1")):
            pairs = [(a, blocks[arm, block]) for (variant, block), a in blocks.items()
                     if variant == ref and (arm, block) in blocks]
            if not pairs:
                continue
            ratios = [(b[1]/a[1]-1)*100 for a, b in pairs]
            same = [(b[1]/a[1]-1)*100 for a, b in pairs if a[0] == b[0]]
            yield (scene, mode, ref, arm, len(pairs), "-", "-", "-", "-", round(median(ratios), 6), len(same),
                   round(median(same), 6) if same else "UNKNOWN")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--frequency-out", type=Path)
    a = p.parse_args()
    with a.raw.open() as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    with a.out.open("x", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(SUMMARY)
        writer.writerows(summarize(rows))
    if a.frequency_out:
        with a.frequency_out.open("x", newline="") as output:
            writer = csv.writer(output, delimiter="\t", lineterminator="\n")
            writer.writerow(FREQ_HEADER)
            writer.writerows(frequency_sensitivity(rows))
