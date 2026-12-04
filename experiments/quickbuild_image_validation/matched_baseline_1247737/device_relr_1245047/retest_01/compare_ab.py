#!/usr/bin/env python3
"""Descriptive, no-device A/B summary from frozen connected Baseline and RELR raw-derived CSVs."""
import collections
import csv
import json
from pathlib import Path
import statistics

OUT = Path(__file__).resolve().parent
BASE = OUT.parents[1] / "device_baseline" / "display_connected_recheck"
TARGETS = {
    "coreclr": "/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so",
    "clrjit": "/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so",
}


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def values(rows, key):
    return [float(row[key]) for row in rows]


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def exact(value):
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def add(rows, group, name, unit, baseline, candidate, interpretation):
    assert len(baseline) == len(candidate) == 3, (group, name)
    b = statistics.median(baseline)
    c = statistics.median(candidate)
    rows.append(dict(group=group, metric=name, unit=unit,
                     baseline_raw=";".join(exact(x) for x in baseline),
                     candidate_raw=";".join(exact(x) for x in candidate),
                     baseline_median=exact(b), candidate_median=exact(c),
                     delta=exact(c-b), change_pct=f"{100*(c-b)/b:.3f}" if b else "UNKNOWN",
                     baseline_range=f"{exact(min(baseline))}..{exact(max(baseline))}",
                     candidate_range=f"{exact(min(candidate))}..{exact(max(candidate))}",
                     interpretation=interpretation))


def g0_dir(directory):
    return directory / ("g0_repeat" if directory == OUT else "g0")


def stable_cohort(directory):
    data = json.loads((g0_dir(directory) / "aggregate.json").read_text())
    return data["snapshots"]


def file_snapshots(directory, path):
    by_snapshot = collections.defaultdict(list)
    for item in read_csv(g0_dir(directory) / "file-mapping-snapshots.local.csv"):
        if item["path"] == path:
            by_snapshot[int(item["snapshot"])].append(item)
    if set(by_snapshot) != {1, 2, 3} or any(len(group) != 1 for group in by_snapshot.values()):
        raise ValueError("target path identity or mapping count changed: " + path)
    return [by_snapshot[i][0] for i in (1, 2, 3)]


def cohort_identity(directory):
    items = read_csv(g0_dir(directory) / "process-snapshots.local.csv")
    identities = [set((x["pid"], x["starttime"]) for x in items if x["snapshot"] == str(i)) for i in (1, 2, 3)]
    stable = set.intersection(*identities)
    selected = [x for x in items if x["snapshot"] == "2" and (x["pid"], x["starttime"]) in stable]
    return collections.Counter((x["exe"], x["name"], x["uid"]) for x in selected)


def main():
    rows = []
    b = stable_cohort(BASE)
    c = stable_cohort(OUT)
    add(rows, "idle", "stable_cohort_processes", "count", [x["stable_cohort_processes"] for x in b],
        [x["stable_cohort_processes"] for x in c], "identity-matched cohort; system causal attribution blocked")
    for key in ("pss_kib", "private_dirty_kib", "shared_clean_kib", "code_rss_kib", "swap_pss_kib"):
        add(rows, "idle", "cohort_" + key, "KiB", [x["stable_cohort_aggregate"][key] for x in b],
            [x["stable_cohort_aggregate"][key] for x in c], "descriptive only; UI workload and security-service baseline not established")
    add(rows, "idle", "mem_available_kib", "KiB", [x["mem_available_kib"] for x in b],
        [x["mem_available_kib"] for x in c], "descriptive only; includes cache and kernel/GPU effects")

    for label, path in TARGETS.items():
        br, cr = file_snapshots(BASE, path), file_snapshots(OUT, path)
        for key in ("mapped_processes", "pss_kib", "rss_kib", "private_dirty_kib", "shared_clean_kib", "code_rss_kib", "swap_pss_kib"):
            add(rows, "idle_" + label, key, "count" if key == "mapped_processes" else "KiB",
                values(br, key), values(cr, key), "mapped file observation; code residency and startup state may differ")

    for label in ("geocoding", "lwe"):
        bp = read_csv(BASE / f"{label}-performance.csv")
        cp = read_csv(OUT / f"{label}-performance.csv")
        for key in ("load_us", "loader_cpu_us", "minor_faults", "major_faults"):
            add(rows, "load_" + label, key, "µs" if key.endswith("us") else "count", values(bp, key), values(cp, key),
                "three target-resident trials; zero major faults on both sides")
        bm = read_csv(BASE / f"{label}-memory.csv")
        cm = read_csv(OUT / f"{label}-memory.csv")
        for key in ("process_pss_kib", "process_rss_kib", "process_private_dirty_kib", "process_swap_pss_kib",
                    f"{label}_pss_kib", f"{label}_rss_kib", f"{label}_private_dirty_kib", f"{label}_code_rss_kib"):
            add(rows, "memory_" + label, key, "KiB", values(bm, key), values(cm, key),
                "separate memory process; target mapping is the local RELR exposure")
    write_csv(OUT / "ab-comparison.csv", rows)

    bc, cc = cohort_identity(BASE), cohort_identity(OUT)
    cohort = []
    for exe, name, uid in sorted(set(bc) | set(cc)):
        cohort.append(dict(exe=exe, name=name, uid=uid, baseline_count=bc[(exe,name,uid)],
                           candidate_count=cc[(exe,name,uid)], delta=cc[(exe,name,uid)]-bc[(exe,name,uid)]))
    write_csv(OUT / "cohort-identity-ab.csv", cohort)
    print(json.dumps({"metric_rows": len(rows), "cohort_rows": len(cohort),
                      "cohort_multiset_equal": bc == cc, "stable_processes_baseline":sum(bc.values()),
                      "stable_processes_candidate":sum(cc.values())}))


if __name__ == "__main__":
    main()
