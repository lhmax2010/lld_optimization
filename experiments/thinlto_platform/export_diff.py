#!/usr/bin/env python3
"""Record dynamic export changes with names and bindings, without addresses."""

from collections import Counter
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def main(package):
    d = HERE / package / "analysis"
    raw = json.loads((d / "raw.json").read_text())
    rows = []
    for rpm, baseline in raw["baseline"].items():
        candidate = raw["thinlto"].get(rpm)
        if candidate is None:
            continue
        for elf, a in baseline["elf"].items():
            b = candidate["elf"].get(elf)
            if b is None:
                continue
            left = Counter(tuple(s[:4]) for s in a["exported_symbols"])
            right = Counter(tuple(s[:4]) for s in b["exported_symbols"])
            for direction, delta in (("removed", left - right), ("added", right - left)):
                for (name, kind, binding, visibility), count in sorted(delta.items()):
                    rows.append({"rpm": rpm, "elf": elf, "direction": direction, "name": name,
                                 "type": kind, "binding": binding, "visibility": visibility, "count": count})
    with (d / "export-diff.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=("rpm", "elf", "direction", "name", "type", "binding", "visibility", "count"))
        writer.writeheader()
        writer.writerows(rows)
    summary = {"package": package, "removed": sum(x["count"] for x in rows if x["direction"] == "removed"),
               "added": sum(x["count"] for x in rows if x["direction"] == "added"),
               "removed_by_binding": dict(Counter({binding: sum(x["count"] for x in rows if x["direction"] == "removed" and x["binding"] == binding)
                                                   for binding in {x["binding"] for x in rows}}))}
    (d / "export-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(summary)


if __name__ == "__main__":
    main(sys.argv[1])
