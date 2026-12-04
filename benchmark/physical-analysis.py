#!/usr/bin/env python3
"""Summarize complete paired blocks from the physical benchmark CSV."""
import argparse
import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

SCENARIOS = {"cold": 12, "warm": 12, "steady": 6}
METRICS = ("wall_ms", "user_ms", "system_ms", "total_cpu_ms", "fps",
           "major_faults", "minor_faults", "max_rss_kib")


def quantile(values, fraction):
    if len(values) == 1:
        return values[0]
    ordered = sorted(values)
    point = fraction * (len(values) - 1)
    low, high = math.floor(point), math.ceil(point)
    return ordered[low] + (ordered[high] - ordered[low]) * (point - low)


def summarize(values):
    return {"n": len(values), "median": statistics.median(values), "mean": statistics.mean(values),
            "iqr": quantile(values, 0.75) - quantile(values, 0.25)}


def paired(reference, candidate, metric, seed):
    deltas = [(test - base) / base * 100 for base, test in zip(reference, candidate) if base != 0]
    signs = [test - base for base, test in zip(reference, candidate)]
    better = 1 if metric == "fps" else -1
    result = {"paired_n": len(signs), "percent_n": len(deltas), "zero_baseline_n": len(signs) - len(deltas),
              "wins": sum(x * better > 0 for x in signs), "losses": sum(x * better < 0 for x in signs),
              "ties": sum(x == 0 for x in signs), "median_paired_percent": None, "bootstrap_95_percent": None}
    if deltas:
        result["median_paired_percent"] = statistics.median(deltas)
    if len(deltas) >= 2:
        rng = random.Random(seed)
        boot = [statistics.median(rng.choices(deltas, k=len(deltas))) for _ in range(20000)]
        result["bootstrap_95_percent"] = [quantile(boot, 0.025), quantile(boot, 0.975)]
    return result


def analyze(rows, static):
    output = {"bootstrap_resamples": 20000, "bootstrap_seed": 61437,
              "static": static, "first_frame": "NOT_MEASURED_NO_VERIFIED_MARKER", "scenarios": {}}
    for scenario, expected in SCENARIOS.items():
        selected = [row for row in rows if row["phase"] == "formal" and row["scenario"] == scenario]
        groups = defaultdict(list)
        for row in selected:
            groups[row["block"]].append(row)
        complete = [dict((r["variant"], r) for r in group) for group in groups.values()
                    if len(group) == 3 and {r["variant"] for r in group} == {"A", "B", "C"}
                    and all(r["valid"] == "1" for r in group)]
        record = {"requested_blocks": expected, "complete_blocks": len(complete), "attempts": len(groups),
                  "attempted_runs": len(selected), "valid_runs": sum(r["valid"] == "1" for r in selected),
                  "scope": "EXPLORATORY" if scenario == "steady" or len(complete) < expected else "PLANNED_SAMPLE",
                  "metrics": {}}
        for metric in METRICS:
            if metric == "fps" and scenario != "steady":
                record["metrics"][metric] = {"status": "NOT_APPLICABLE"}
                continue
            values = {v: [float(block[v][metric]) for block in complete] for v in "ABC"}
            record["metrics"][metric] = (
                {"summary": {v: summarize(items) for v, items in values.items()},
                 "paired_percent": {v: paired(values["A"], values[v], metric, 61437) for v in "BC"},
                 "google_vs_bp": paired(values["B"], values["C"], metric, 61437)}
                if complete else {"status": "NOT_MEASURED"}
            )
        output["scenarios"][scenario] = record
    pilot = [row for row in rows if row["phase"] == "pilot" and row["valid"] == "1"]
    output["pilot"] = {}
    for scenario in SCENARIOS:
        values = [float(row["wall_ms"]) for row in pilot if row["scenario"] == scenario and row["variant"] == "A"]
        output["pilot"][scenario] = summarize(values) if values else {"status": "NOT_MEASURED"}
    return output


def comparison(result, stream):
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(("condition", "metric", "A_median", "B_median", "C_median",
                     "B_paired_change_pct", "C_paired_change_pct", "B_CI_low", "B_CI_high",
                     "C_CI_low", "C_CI_high", "complete_blocks"))
    for name, section in result["scenarios"].items():
        for key, row in section["metrics"].items():
            if "summary" not in row:
                writer.writerow([name, key] + [row["status"]] * 9 + [section["complete_blocks"]])
                continue
            changes = row["paired_percent"]
            def cell(value):
                return "UNDEFINED" if value is None else f"{value:.6g}"
            writer.writerow([name, key] + [cell(row["summary"][v]["median"]) for v in "ABC"]
                            + [cell(changes[v]["median_paired_percent"]) for v in "BC"]
                            + [cell(n) for v in "BC" for n in (changes[v]["bootstrap_95_percent"] or (None, None))]
                            + [section["complete_blocks"]])
    for key, values in result["static"].items():
        a, b, c = (values[v] for v in "ABC")
        writer.writerow(["static", key, a, b, c, (b-a)/a*100 if a else 0, (c-a)/a*100 if a else 0,
                         "-", "-", "-", "-", "-"])
    for metric, by_variant in result.get("codec_memory", {}).items():
        writer.writerow(["untimed", metric]
                        + [by_variant[v].get("median", by_variant[v].get("status")) for v in "ABC"]
                        + ["DESCRIPTIVE"] * 6 + ["-"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    with (args.directory / "RAW_BENCHMARK_RESULTS.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    manifest = json.loads((args.directory / "ARTIFACT_MANIFEST.json").read_text())
    result = analyze(rows, manifest["static"])
    memory_path = args.directory / "CODEC_MEMORY.json"
    if memory_path.is_file():
        memory = json.loads(memory_path.read_text())["samples"]
        result["codec_memory"] = {}
        for measure in ("rss_kib", "pss_kib"):
            result["codec_memory"][measure] = {}
            for variant, observations in memory.items():
                values = [obs[measure] for obs in observations if obs["status"] == "PASS"]
                result["codec_memory"][measure][variant] = (
                    summarize(values) if values else {"n": 0, "status": "UNAVAILABLE"})
    (args.directory / "BENCHMARK_ANALYSIS.json").write_text(json.dumps(result, indent=2) + "\n")
    with (args.directory / "BENCHMARK_COMPARISON.tsv").open("w") as stream:
        comparison(result, stream)


if __name__ == "__main__":
    main()
