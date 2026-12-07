#!/usr/bin/env python3
"""Cross-check already indexed 1246357 LTO command evidence with 1247737 RPM metadata."""
import collections
import csv
import gzip
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
LOG_INDEX = EXPERIMENTS / "quickbuild_image_validation/p0/log-command-evidence.jsonl.gz"
PRIMARY = EXPERIMENTS / "quickbuild_image_validation/matched_baseline_1247737/raw/baseline-unified-primary.xml.gz"
NS = {"c": "http://linux.duke.edu/metadata/common", "r": "http://linux.duke.edu/metadata/rpm"}


def main():
    current = {}
    with gzip.open(PRIMARY, "rb") as f:
        root = ET.parse(f).getroot()
    for p in root.findall("c:package", NS):
        if p.findtext("c:arch", namespaces=NS) != "armv7l":
            continue
        name = p.findtext("c:name", namespaces=NS)
        version = p.find("c:version", NS)
        current[name] = {"source_rpm": p.findtext("c:format/r:sourcerpm", namespaces=NS),
                         "vcs": version.attrib.get("vcs", "")}
    counts = collections.Counter()
    with gzip.open(LOG_INDEX, "rt") as f:
        for line in f:
            x = json.loads(line)
            if x.get("label") != "baseline" or x.get("kind") not in ("compile_command", "link_command"):
                continue
            for flag in x.get("flags", {}).get("lto", []):
                if flag in ("-flto", "-fno-lto"):
                    counts[(x["package"], flag)] += 1
    rows = []
    for (name, flag), count in sorted(counts.items()):
        meta = current.get(name, {})
        rows.append({"package": name, "flag": flag, "command_evidence_count": count,
                     "historical_build": "1246357", "current_1247737_source_rpm": meta.get("source_rpm", "NOT_IN_CURRENT_UNIFIED_ARMV7L"),
                     "current_1247737_vcs": meta.get("vcs", "UNKNOWN"),
                     "current_flag_status": "NOT_REVALIDATED"})
    dest = HERE / "optout_specs/legacy-flags.csv"
    with dest.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    print(json.dumps({"historical_packages": len(set(x["package"] for x in rows)),
                      "still_present_in_current_unified_armv7l": sum(x["current_1247737_vcs"] != "UNKNOWN" for x in rows)}, indent=2))


if __name__ == "__main__":
    main()
