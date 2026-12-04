#!/usr/bin/env python3
"""Describe local SDB samples; never turn pilot values into acceptance PASS."""
import argparse
import csv
import json
import pathlib
import statistics


def describe(values):
    values = sorted(values)
    n = len(values)
    if not n:
        return None
    pos = (n - 1) * .95
    lo = int(pos)
    p95 = values[lo] + (values[min(lo + 1, n - 1)] - values[lo]) * (pos - lo)
    return dict(n=n, mean=statistics.mean(values), median=statistics.median(values),
                minimum=values[0], maximum=values[-1], range=values[-1] - values[0],
                observed_p95=p95)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", nargs="+", type=pathlib.Path)
    p.add_argument("--out", required=True, type=pathlib.Path)
    a = p.parse_args()
    rows = []
    for run in a.runs:
        for line in (run / "samples.jsonl").read_text().splitlines():
            rec = json.loads(line)
            if rec["mode"] != "full":
                continue
            common = dict(run=str(run), variant=rec["variant"], scenario=rec["scenario"],
                          build_id=rec["build_id"], boot_id=rec["boot_id"],
                          pid=rec["pid"], starttime=rec["starttime"], index=rec["index"],
                          timestamp_utc=rec["timestamp_utc"], raw_sha256=rec["raw_sha256"])
            for scope, values in [("process", rec["process"]),
                                  *[(t["path"], t["metrics"]) for t in rec["targets"]]]:
                rows.append({**common, "scope": scope, **values,
                             "minor_faults_total": rec["minor_faults"],
                             "major_faults_total": rec["major_faults"],
                             "sample_minor_fault_delta": rec["sample_minor_fault_delta"],
                             "sample_major_fault_delta": rec["sample_major_fault_delta"]})
    if not rows:
        raise SystemExit("no full valid samples")
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "memory-raw.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    metrics = ("pss_kib", "rss_kib", "private_dirty_kib", "shared_clean_kib",
               "swap_pss_kib", "code_rss_kib", "sample_minor_fault_delta", "sample_major_fault_delta")
    groups = {}
    for row in rows:
        key = (row["variant"], row["scenario"], row["scope"], row["build_id"])
        groups.setdefault(key, []).append(row)
    summary = []
    for key, samples in sorted(groups.items()):
        for metric in metrics:
            vals = [r[metric] for r in samples if metric in r]
            if vals:
                summary.append(dict(zip(("variant", "scenario", "scope", "build_id"), key),
                                    metric=metric, **describe(vals)))
    with (a.out / "memory-summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary)
    (a.out / "analysis-scope.json").write_text(json.dumps({
        "status": "DESCRIPTIVE_ONLY", "independent_sessions": "UNKNOWN",
        "p95": "observed small-sample description only", "source_runs": [str(x) for x in a.runs],
        "note": "sample fault delta is only the collector window, not business-load faults",
    }, indent=2) + "\n")
    print(json.dumps(dict(full_samples=len({(r["run"], r["index"]) for r in rows}), groups=len(groups))))


if __name__ == "__main__":
    main()
