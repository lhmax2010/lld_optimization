#!/usr/bin/env python3
"""Cross-check input audit with old-linker defects and prior named audit."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path


def rows(path):
    return list(csv.DictReader(path.open()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--r2", type=Path, required=True)
    p.add_argument("--r3", type=Path, required=True)
    p.add_argument("--positive-examples", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    by_arm = {}
    for arm, path in (("R2", a.r2), ("R3", a.r3)):
        by_target = defaultdict(list)
        for row in rows(path):
            by_target[row["target"]].append(row)
        by_arm[arm] = by_target
    positive = rows(a.positive_examples)
    positive_checked = 0
    for example in positive:
        names = (example["function_1_mangled"], example["function_2_mangled"])
        matches = [r for r in by_arm["R3"][example["target"]]
                   if all(n in r["selected"] + " " + r["removed"] for n in names)]
        if len(matches) != 1 or matches[0]["status"] != "DIFFERENT":
            raise SystemExit(f"positive old-linker sample mismatch: {example['target']}")
        positive_checked += 1
    named_total = named_direct = named_unmapped = 0
    for item in json.loads(a.manifest.read_text()):
        folder = Path(item["results"])
        group_csv = folder / "unique-symbol-fold-groups.csv"
        old_csv = folder / "ehabi-audit.csv"
        if not group_csv.is_file() or not old_csv.is_file():
            continue
        named = rows(group_csv)
        previous = rows(old_csv)
        if len(named) != len(previous):
            raise SystemExit("prior named audit row count mismatch")
        for group, old in zip(named, previous):
            named_total += 1
            if old["status"] != "SAME":
                raise SystemExit("prior negative reference is not SAME")
            names = group["symbols"].split()
            matches = [r for r in by_arm["R2"][item["target"]]
                       if sum(n in r["selected"] + " " + r["removed"] for n in names) >= 2]
            if not matches:
                named_unmapped += 1
                continue
            if any(r["status"] != "SAME" for r in matches):
                raise SystemExit(f"negative named group mismatch: {item['target']}")
            named_direct += 1
    result = {"positive_old_linker_examples_checked": positive_checked,
              "positive_status": "PASS", "prior_same_named_groups": named_total,
              "directly_mapped_negative_groups": named_direct,
              "unmapped_named_groups": named_unmapped,
              "direct_negative_status": "PASS"}
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
