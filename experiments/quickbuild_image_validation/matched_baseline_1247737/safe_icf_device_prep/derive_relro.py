#!/usr/bin/env python3
"""Offline RELRO-overlapping VMA proxy from frozen measure.py full samples.

VMA PSS/dirty are upper-bound proxies; they do not isolate exact RELRO pages.
"""
import argparse
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = HERE.parent
LAYOUT = {
    "baseline": BASE / "baseline-elf-details.json.gz",
    "icf": ROOT / "experiments/quickbuild_image_validation/p0/icf-elf-details.json.gz",
}
spec = importlib.util.spec_from_file_location("g0", BASE / "device_baseline_a2/g0/analyze.py")
g0 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g0)
SMAPS_BLOCK = re.compile(r"^@@SAMPLE_BEGIN@@ smaps\n(.*?)\n@@SAMPLE_END@@ smaps 0$", re.M | re.S)

def derive(capture, variant):
    details = {r["path"]: r for r in json.load(gzip.open(LAYOUT[variant], "rt"))}
    rows = []
    for line in (capture / "samples.jsonl").read_text().splitlines():
        record = json.loads(line)
        if record.get("mode") != "full" or record.get("variant") != variant:
            raise ValueError("wrong mode/variant in samples")
        raw_path = capture / record["raw_file"]
        raw_bytes = raw_path.read_bytes()
        if hashlib.sha256(raw_bytes).hexdigest() != record["raw_sha256"]:
            raise ValueError("sample hash mismatch")
        match = SMAPS_BLOCK.search(raw_bytes.decode(errors="replace").replace("\r", ""))
        if not match:
            raise ValueError("full smaps block missing")
        entries = g0.parse_smaps(match[1])
        for target in record["targets"]:
            path = target["path"]
            relro = details[path]["relro"][0]
            lo = relro["offset"] // 4096 * 4096
            hi = (relro["offset"] + relro["filesz"] + 4095) // 4096 * 4096
            selected = []
            for e in entries:
                h = e["header"]
                offset = int(h[3], 16)
                end = offset + int(h[1], 16) - int(h[0], 16)
                if h[6] == path and "r" in h[2] and "x" not in h[2] and offset < hi and lo < end:
                    selected.append(e)
            row = dict(variant=variant, scenario=record["scenario"], sample_index=record["index"],
                       boot_id=record["boot_id"], pid=record["pid"], starttime=record["starttime"],
                       path=path, relro_offset_start=lo, relro_offset_end=hi,
                       relro_vma_count=len(selected), proxy_only=True)
            for key in g0.FIELDS:
                row[g0.KEY[key]] = sum(e["metrics"][key] for e in selected)
            rows.append(row)
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True, help="measure.py output directory")
    parser.add_argument("--variant", choices=tuple(LAYOUT), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to(ROOT):
        parser.error("output must stay inside workspace")
    rows = derive(args.capture, args.variant)
    if not rows:
        raise SystemExit("no full samples")
    with args.out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"rows": len(rows), "paths": sorted({r["path"] for r in rows})}))

if __name__ == "__main__":
    main()
