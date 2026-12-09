#!/usr/bin/env python3
"""Summarize paired package size and strict exported ABI/security checks."""
import csv
from collections import Counter
import json
from pathlib import Path

A = Path(__file__).resolve().parent
RAW = json.loads((A / "analysis/elf-raw.json").read_text())
ELF = list(csv.DictReader((A / "analysis/elf-comparison.csv").open()))
RPM = list(csv.DictReader((A / "analysis/rpm-comparison.csv").open()))


def totals(key, rows=ELF):
    a = sum(int(x[key + "_a"]) for x in rows)
    b = sum(int(x[key + "_b"]) for x in rows)
    return {"baseline": a, "candidate": b, "delta": b-a,
            "percent": round((b-a)/a*100, 5) if a else None}


def rpm_totals(rows):
    a = sum(int(x["bytes_a"]) for x in rows)
    b = sum(int(x["bytes_b"]) for x in rows)
    return {"count": len(rows), "baseline": a, "candidate": b,
            "delta": b-a, "percent": round((b-a)/a*100, 5) if a else None}


def main():
    metrics = {k: totals(k) for k in ("bytes", "text", "rodata", "data_rel_ro",
              "dynsym", "dynstr", "rel_dyn", "rela_dyn", "relr_dyn",
              "ARM_exidx", "ARM_extab", "load_filesz_sum")}
    metrics["rpm_all"] = rpm_totals(RPM)
    metrics["rpm_runtime"] = rpm_totals([x for x in RPM if not any(t in x["rpm"] for t in
                                          ("-debuginfo-", "-debugsource-", "-devel-"))])
    metrics["rpm_main"] = rpm_totals([x for x in RPM if x["rpm"] == "gstreamer-1.24.11-42.armv7l.rpm"])
    metrics["rpm_debuginfo"] = rpm_totals([x for x in RPM if "-debuginfo-" in x["rpm"]])
    reloc = {}
    for side in ("baseline", "candidate"):
        counts = Counter()
        for data in RAW[side]["elf"].values():
            counts.update(data["relocation_types"])
        reloc[side] = dict(sorted(counts.items()))
    metrics["relocation_types"] = reloc
    (A / "analysis/summary.json").write_text(json.dumps(metrics, indent=2) + "\n")
    abi = {"paired_elf": len(ELF), "unpaired": [r["path"] for r in ELF if r["status"] != "PAIRED"],
           "export_differences": [], "needed_differences": [], "soname_differences": [],
           "segment_flag_differences": [], "dynamic_tag_differences": [],
           "security_differences": []}
    for path in sorted(RAW["baseline"]["elf"]):
        x, y = RAW["baseline"]["elf"][path], RAW["candidate"]["elf"][path]
        before, after = Counter(map(tuple, x["exported_symbols"])), Counter(map(tuple, y["exported_symbols"]))
        if before != after:
            abi["export_differences"].append({"path": path, "removed": list((before-after).elements()),
                                              "added": list((after-before).elements())})
        if x["needed"] != y["needed"]:
            abi["needed_differences"].append(path)
        if x["soname"] != y["soname"]:
            abi["soname_differences"].append(path)
        sig = lambda d: [(s["type"], s["flags"], s["align"]) for s in d["segments"]]
        if sig(x) != sig(y):
            abi["segment_flag_differences"].append(path)
        if x["dynamic_tags"] != y["dynamic_tags"]:
            abi["dynamic_tag_differences"].append(path)
        for key in ("has_gnu_relro", "has_exec_stack", "has_wx_load", "has_textrel"):
            if x[key] != y[key]:
                abi["security_differences"].append({"path": path, "attribute": key})
    target = "_ZNSt8__detail18__to_chars_10_implIjEEvPcjT_"
    abi["removed_weak_symbol_intra_package_imports"] = [
        path for path, data in RAW["baseline"]["elf"].items()
        if any(target == sym[0].split("@")[0] for sym in data["imported_symbols"])]
    (A / "analysis/abi-security.json").write_text(json.dumps(abi, indent=2) + "\n")
    print(json.dumps({"elf_size": metrics["bytes"], "runtime_rpm": metrics["rpm_runtime"],
                      "export_differences": abi["export_differences"],
                      "security_differences": abi["security_differences"]}, indent=2))


if __name__ == "__main__":
    main()
