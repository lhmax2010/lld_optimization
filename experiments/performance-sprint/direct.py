#!/usr/bin/env python3
"""Recompute direct within-block BP vs Google effects from frozen CSV replicas."""
import argparse
import csv
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

SEED = 30581
REPLICATES = 20_000
METRICS = ("wall_ms", "user_ms", "system_ms", "total_cpu_ms", "major_faults",
           "minor_faults", "max_rss_kib", "fps")


def median_ci(values):
    if not values:
        return None
    if len(values) == 1:
        return [values[0], None, None]
    rng = random.Random(SEED)
    bootstrap = sorted(statistics.median(rng.choices(values, k=len(values))) for _ in range(REPLICATES))
    # Type 7 linear quantiles use indices (20000 - 1) × 0.025 and × 0.975.
    lower = bootstrap[499] * 0.025 + bootstrap[500] * 0.975
    upper = bootstrap[19499] * 0.975 + bootstrap[19500] * 0.025
    return [statistics.median(values), lower, upper]


def direct(pairs, field):
    values = [(float(b[field]), float(c[field])) for b, c in pairs if b[field] and c[field]]
    if not values:
        return None
    delta = [b - c for b, c in values]
    direction = 1 if field == "fps" else -1
    effect = median_ci([100 * (b - c) / c for b, c in values if c])
    return {
        "pairs": len(values),
        "percentage_pairs": sum(c != 0 for _, c in values),
        "bp": statistics.median(b for b, _ in values),
        "google": statistics.median(c for _, c in values),
        "absolute_median_ci": median_ci(delta),
        "percent_median_ci": effect,
        "point_median_percent": effect[0] if effect else None,
        "bp_wins": sum(d * direction > 0 for d in delta),
        "bp_losses": sum(d * direction < 0 for d in delta),
        "ties": sum(d == 0 for d in delta),
        "wall_noninferiority": ("SUPPORTED" if effect and effect[2] is not None and effect[2] <= 3
                                else "INCONCLUSIVE") if field == "wall_ms" else None,
    }


def compute_csv(path):
    records = defaultdict(list)
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row["phase"] == "formal" and row["valid"] == "1":
                records[row["scenario"], row["block"]].append(row)
    valid = defaultdict(list)
    for (scenario, _), rows in records.items():
        if len(rows) == 3 and {row["variant"] for row in rows} == set("ABC"):
            group = {row["variant"]: row for row in rows}
            valid[scenario].append((group["B"], group["C"]))
    return {scenario: {key: direct(pairs, key) for key in METRICS}
            for scenario, pairs in valid.items()}


def main():
    p = argparse.ArgumentParser(description="Frozen datasets only: B is LLVM BP and C is Google")
    p.add_argument("original", type=Path)
    p.add_argument("followup", type=Path)
    p.add_argument("memory", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--frozen-manifest", type=Path, required=True)
    args = p.parse_args()
    manifest = json.loads(args.frozen_manifest.read_text())
    for path in (args.original,args.followup):
        with path.open() as stream:
            for row in csv.DictReader(stream):
                expected = manifest["variants"][row["variant"]]["ffmpeg"]["dso"]["sha256"]
                if row["codec_sha256"] != expected:
                    raise ValueError("frozen variant does not match the codec identity")
    input_memory = json.loads(args.memory.read_text())
    memory = {"status": "DESCRIPTIVE_UNPAIRED"}
    for metric in ("rss_kib", "pss_kib"):
        medians = {}
        for variant in "BC":
            values = [row[metric] for row in input_memory["samples"][variant] if row["status"] == "PASS"]
            medians[variant] = {"median": statistics.median(values), "n": len(values)}
        memory[metric] = {**medians, "bp_minus_google_kib": medians["B"]["median"] - medians["C"]["median"]}
    data = {"bootstrap_seed": SEED, "replicates": REPLICATES, "noninferiority_wall_margin_percent": 3,
            "original": compute_csv(args.original), "followup": compute_csv(args.followup), "codec_memory": memory}
    args.output.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
