#!/usr/bin/env python3
"""Offline analysis of the three A3 LWE memory trials and existing phase evidence."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
A2 = ROOT / "device_baseline_a2"
spec = importlib.util.spec_from_file_location("a2_parser", A2 / "analyze_trials.py")
parser = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parser)
LWE = "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so"
PRELOAD = "/usr/lib/lwe/common/liblightweight-web-engine.common.so"
SOURCES = {
    "A1 Baseline": ROOT / "device_baseline/display_connected_recheck",
    "RELR": ROOT / "device_relr_1245047/retest_01",
    "A2 Baseline": A2,
    "Safe ICF": ROOT / "device_icf_1246356/exploratory_01",
    "A3 Baseline": HERE,
}


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def code_pss(raw):
    text = raw.read_text().replace("\r", "")
    entries = parser.g0.parse_smaps(parser.section(text, "SMAPS"))
    return sum(e["metrics"]["Pss"] for e in entries
               if e["header"][6] == LWE and "x" in e["header"][2])


def main():
    raw = sorted(HERE.glob("lwe-memory-*.local.txt"))
    if len(raw) != 3:
        raise ValueError("exactly three A3 memory probes required")
    trials = [parser.probe(p, "memory", LWE, PRELOAD, "lwe", False) for p in raw]
    for row, path in zip(trials, raw):
        row["lwe_code_pss_kib"] = code_pss(path)
    write_csv(HERE / "lwe-memory.csv", trials)
    metrics = {
        "lwe_pss_kib": "target_mapping_pss_kib",
        "lwe_rss_kib": "target_mapping_rss_kib",
        "lwe_code_rss_kib": "code_mapping_rss_kib",
        "lwe_code_pss_kib": "code_mapping_pss_kib",
        "lwe_private_dirty_kib": "target_private_dirty_kib",
        "lwe_swap_pss_kib": "target_swap_pss_kib",
    }
    rows = []
    for phase, directory in SOURCES.items():
        current = trials if phase == "A3 Baseline" else read_csv(directory / "lwe-memory.csv")
        if len(current) != 3:
            raise ValueError(f"{phase}: expected three trials")
        for old_key, label in metrics.items():
            values = []
            for row in current:
                if old_key == "lwe_code_pss_kib" and phase != "A3 Baseline":
                    value = code_pss(directory / row["raw_file"])
                else:
                    value = int(row[old_key])
                values.append(value)
            rows.append({"phase": phase, "metric": label, "n": len(values),
                         "values_kib": "/".join(map(str, values)),
                         "median_kib": statistics.median(values),
                         "min_kib": min(values), "max_kib": max(values)})
    write_csv(HERE / "lwe-five-phase-summary.csv", rows)
    evidence = {}
    for path in [*raw, HERE / "preflight.local.txt", HERE / "drm-and-root-restore.local.txt",
                 HERE / "postcheck.local.txt", HERE / "cleanup.local.txt",
                 HERE / "execution-summary.json", HERE / "run_a3.py",
                 HERE / "analyze_a3.py", HERE / "lwe-memory.csv",
                 HERE / "lwe-five-phase-summary.csv",
                 *(d / "REPORT.md" for d in SOURCES.values() if d != HERE)]:
        evidence[str(path.relative_to(HERE.parents[3]))] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
    (HERE / "EVIDENCE_INDEX.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"a3_trials": len(trials), "a3_pss": [x["lwe_pss_kib"] for x in trials],
                      "a3_code_pss": [x["lwe_code_pss_kib"] for x in trials],
                      "a3_private_dirty": [x["lwe_private_dirty_kib"] for x in trials]}))


if __name__ == "__main__":
    main()
