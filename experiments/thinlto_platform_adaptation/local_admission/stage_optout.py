#!/usr/bin/env python3
"""Generate one VCS-pinned spec opt-out patch from the frozen source manifest.

The input is a *local* spec from the selected source RPM. This tool does not
download or edit the original spec and refuses unknown or mismatched sources.
"""
import argparse
import csv
import difflib
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def stage(source_rpm, spec_path, output):
    with (HERE / "OPT_OUT_CONFIG.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["source_rpm"] == source_rpm]
    if len(rows) != 1:
        raise ValueError("source RPM absent or ambiguous in frozen Unified opt-out manifest")
    row = rows[0]
    original = Path(spec_path).read_text()
    vcs = re.search(r"^VCS:\s*(\S+)\s*$", original, re.M)
    name = re.search(r"^Name:\s*(\S+)\s*$", original, re.M)
    if not name or not vcs or vcs.group(1) != row["vcs"]:
        raise ValueError("spec name/VCS missing or VCS differs from frozen source identity")
    if re.search(r"^%(?:global|define)\s+_lto_disable\b", original, re.M):
        raise ValueError("spec already defines _lto_disable; review it rather than add a second definition")
    anchor = vcs.group(0) + "\n"
    if original.count(anchor) != 1:
        raise ValueError("VCS anchor is not unique")
    candidate = original.replace(anchor, anchor + "%global _lto_disable 1\n", 1)
    if candidate.replace("%global _lto_disable 1\n", "", 1) != original:
        raise AssertionError("unexpected spec change")
    patch = "".join(difflib.unified_diff(original.splitlines(keepends=True),
                                         candidate.splitlines(keepends=True),
                                         fromfile="a/" + Path(spec_path).name,
                                         tofile="b/" + Path(spec_path).name))
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(patch)
    return {"source_rpm": source_rpm, "spec_name": name.group(1), "vcs": row["vcs"],
            "original_sha256": hashlib.sha256(original.encode()).hexdigest(),
            "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest(),
            "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
            "patch": str(output)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source_rpm")
    ap.add_argument("spec")
    ap.add_argument("patch")
    args = ap.parse_args()
    print(json.dumps(stage(args.source_rpm, args.spec, args.patch), indent=2))


if __name__ == "__main__":
    main()
