#!/usr/bin/env python3
"""Compare E/P/P2 saved links and exact native R0 outputs, per ELF."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "overnight_2026_12_10"))
from analyze_libcall_relink import metadata


def helper_counter(imports, names):
    return Counter({k[0]: n for k, n in imports.items()
                    if "@GCC_" in k[0] or k[0].split("@", 1)[0] in names})


def nonhelper(counter, names):
    return Counter({k: n for k, n in counter.items()
                    if "@GCC_" not in k[0] and k[0].split("@", 1)[0] not in names})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--t2", type=Path, required=True)
    p.add_argument("--t2-components", type=Path, required=True)
    p.add_argument("--t5", type=Path, required=True)
    p.add_argument("--p2", type=Path, required=True)
    p.add_argument("--archive-symbols", type=Path, required=True)
    p.add_argument("--llvm-readelf", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mismatches", type=Path, required=True)
    a = p.parse_args()
    symbols = set(json.loads(a.archive_symbols.read_text()))
    t2_by_sha = {json.loads((d / "result.json").read_text())["original_sha256"]: d
                 for d in a.t2.iterdir() if d.is_dir() and (d / "result.json").is_file()}
    native_by_target = {r["target"]: t2_by_sha[r["r0_sha256"]] / "R0.elf"
                        for r in csv.DictReader(a.t2_components.open()) if r["component"].startswith("GStreamer")}
    rows, mismatches = [], []
    folders = [d for d in a.t5.iterdir() if d.is_dir() and (d / "result.json").is_file() and d.name.startswith("gst-")]
    if len(folders) != 157:
        raise SystemExit(f"expected 157 saved T5 directories; found {len(folders)}")
    for t5 in sorted(folders):
        saved = json.loads((t5 / "result.json").read_text())
        if not saved["s0_exact"] or any(r["returncode"] != 0 for r in saved["records"]):
            raise SystemExit(f"T5 original replay gate failed: {saved['target']}")
        target = saved["target"]
        p2 = a.p2 / t5.name
        current = json.loads((p2 / "result.json").read_text())
        if current["returncode"] != 0 or current["original_sha256"] != saved["original_sha256"]:
            raise SystemExit(f"P2 replay gate failed: {target}")
        if target not in native_by_target:
            raise SystemExit(f"native Baseline exact R0 missing: {target}")
        native = metadata(native_by_target[target], a.llvm_readelf)
        e = metadata(t5 / "E.elf", a.llvm_readelf)
        p_old = metadata(t5 / "P.elf", a.llvm_readelf)
        p_new = metadata(p2 / "P2.elf", a.llvm_readelf)
        h = {"native": helper_counter(native["imports"], symbols),
             "E": helper_counter(e["imports"], symbols),
             "P": helper_counter(p_old["imports"], symbols),
             "P2": helper_counter(p_new["imports"], symbols)}
        missing = sorted(set(h["native"]) - set(h["P2"]))
        added = sorted(set(h["P2"]) - set(h["native"]))
        if missing or added:
            mismatches.append(dict(target=target, native_only=' '.join(missing), p2_only=' '.join(added)))
        checks = {
            "nonhelper_imports": nonhelper(e["imports"], symbols) == nonhelper(p_new["imports"], symbols),
            "nonhelper_exports": nonhelper(e["exports"], symbols) == nonhelper(p_new["exports"], symbols),
            "non_gcc_versions": {k: v for k, v in e["versions"].items() if not k.startswith("GCC_")} ==
                                {k: v for k, v in p_new["versions"].items() if not k.startswith("GCC_")},
            "needed": e["needed"] == p_new["needed"], "soname": e["soname"] == p_new["soname"],
            "security": e["security"] == p_new["security"],
            "unwind_format": all(x["unwind_ok"] for x in (native, e, p_old, p_new))}
        row = dict(target=target, p2_sha256=current["sha256"], original_sha256=saved["original_sha256"],
                   native_helper_imports=sum(h["native"].values()), e_helper_imports=sum(h["E"].values()),
                   p_helper_imports=sum(h["P"].values()), p2_helper_imports=sum(h["P2"].values()),
                   helper_set_equal_native=not (missing or added), **checks)
        for k, out in (("bytes", "bytes"), ("text", "text"), ("load_file", "load_file_bytes"),
                       ("load_mem", "load_mem_bytes"), ("exidx", "exidx"), ("extab", "extab")):
            for arm, obj in (("native", native), ("E", e), ("P", p_old), ("P2", p_new)):
                row[f"{arm}_{k}"] = obj[out]
        rows.append(row)
        if len(rows) % 20 == 0:
            print(f"analyzed {len(rows)}/157", flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with a.mismatches.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=("target", "native_only", "p2_only")); w.writeheader(); w.writerows(mismatches)
    totals = {f"{arm}_{k}": sum(row[f"{arm}_{k}"] for row in rows)
              for arm in ("native", "E", "P", "P2")
              for k in ("bytes", "text", "load_file", "load_mem", "exidx", "extab")}
    print(json.dumps({"outputs": len(rows), "helper_set_mismatches": len(mismatches),
                      "stopping_gate_failures": {k: sum(not row[k] for row in rows)
                                                 for k in checks},
                      "helper_imports": {arm: sum(row[f"{arm.lower()}_helper_imports"] for row in rows)
                                         for arm in ("native", "E", "P", "P2")},
                      "totals": totals}))


if __name__ == "__main__":
    main()
