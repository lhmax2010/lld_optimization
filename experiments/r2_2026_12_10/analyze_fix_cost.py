#!/usr/bin/env python3
"""Compare old-linker R3/R0 and repaired-linker R2/R1 on exact saved inputs."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
from elf_audit import parse_elf

REMOVED = re.compile(r"^\s+removing identical section (.*?):\((\.text[^)]*)\)$", re.M)


def metrics(path):
    e = parse_elf(path.read_bytes())
    sec = {s["name"]: s["size"] for s in e["sections"]}
    return {"bytes": e["size"], "text": e["text"], "exidx": sec.get(".ARM.exidx", 0),
            "extab": sec.get(".ARM.extab", 0), "load_file": e["load_filesz_sum"],
            "load_mem": sum(x["memsz"] for x in e["loads"])}


def folds(path):
    text = path.read_text(errors="replace")
    return {(o, s) for o, s in REMOVED.findall(text)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--components", type=Path, required=True)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--summary", type=Path, required=True)
    a = p.parse_args()
    rows = []
    detail = []
    gst_by_sha = {}
    for folder in a.raw.glob("gst-*"):
        result = folder / "result.json"
        if folder.is_dir() and result.is_file():
            gst_by_sha[json.loads(result.read_text())["original_sha256"]] = folder
    for prior in csv.DictReader(a.components.open()):
        component, target = prior["component"], prior["target"]
        if component.startswith("Dali3"):
            folder = a.raw / ("dali-" + target)
        elif target == "subprojects/gstreamer/gst/libgstreamer-1.0.so.0.2411.0":
            folder = a.raw / "gstreamer-core"
        elif target == "subprojects/gstreamer/libs/gst/base/libgstbase-1.0.so.0.2411.0":
            folder = a.raw / "gstreamer-base"
        elif target == "subprojects/gst-editing-services/ges/libges-1.0.so.0.2411.0":
            folder = a.raw / "gstreamer-ges"
        else:
            folder = gst_by_sha.get(prior["r0_sha256"])
            if folder is None:
                raise SystemExit(f"saved target SHA absent: {target}")
        original = json.loads((folder / "result.json").read_text())
        r3 = json.loads((folder / "r3-result.json").read_text())
        if not original["r0_exact"] or r3["returncode"] != 0 or r3["r0_sha256"] != original["original_sha256"]:
            raise SystemExit(f"identity gate failed {target}")
        m = {arm: metrics(folder / f"{arm}.elf") for arm in ("R0", "R1", "R2", "R3")}
        # T2 already showed no .text/PT_LOAD change between R0/R1. Recheck it.
        if any(m["R0"][k] != m["R1"][k] for k in ("text", "exidx", "extab", "load_file", "load_mem")):
            raise SystemExit(f"R0/R1 layout gate changed {target}")
        old = folds(folder / "R3.stdout") | folds(folder / "R3.stderr")
        new = folds(folder / "R2.stdout") | folds(folder / "R2.stderr")
        rec = {"component": component, "target": target,
               "r0_sha256": original["original_sha256"], "r3_sha256": r3["sha256"],
               "old_text_folds": len(old), "new_text_folds": len(new),
               "blocked_text_folds": len(old-new), "new_only_text_folds": len(new-old)}
        for k in ("bytes", "text", "exidx", "extab", "load_file", "load_mem"):
            rec[f"old_delta_{k}"] = m["R3"][k] - m["R0"][k]
            rec[f"new_delta_{k}"] = m["R2"][k] - m["R1"][k]
            rec[f"repair_cost_{k}"] = rec[f"new_delta_{k}"] - rec[f"old_delta_{k}"]
        rows.append(rec)
        if old-new or new-old:
            detail.append({"component": component, "target": target,
                           "blocked": sorted([f"{x[0]}:({x[1]})" for x in old-new]),
                           "new_only": sorted([f"{x[0]}:({x[1]})" for x in new-old])})
    with a.csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    a.summary.write_text(json.dumps(detail, indent=2) + "\n")
    for component in sorted({r["component"] for r in rows}):
        subset = [r for r in rows if r["component"] == component]
        print(json.dumps({"component": component, "outputs": len(subset),
                          **{k: sum(r[k] for r in subset) for k in rows[0] if k.startswith(('old_delta_', 'new_delta_', 'repair_cost_')) or k.endswith('text_folds')}},
                         sort_keys=True))


if __name__ == "__main__":
    main()
