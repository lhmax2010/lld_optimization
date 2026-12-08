#!/usr/bin/env python3
"""Analyze the isolated RE2 RPM pair with the existing ELF inventory reader."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
source = WORKSPACE / "experiments/thinlto_platform/analyze_pair.py"
spec = importlib.util.spec_from_file_location("prior_elf_analysis", source)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    records = {}
    rows = []
    for variant in ("baseline", "thinlto"):
        side = HERE / "runs/re2_v2" / variant
        rpm = side / "rpmbuild/RPMS/armv7l/libre2-20250812-1.armv7l.rpm"
        dest = HERE / "analysis" / variant
        dest.mkdir(parents=True, exist_ok=True)
        prior.unpack_rpm(rpm, dest)
        elf = next(dest.rglob("libre2.so.11*"))
        elf = elf.resolve()
        record = prior.elf_record(elf)
        record["rpm_bytes"] = rpm.stat().st_size
        record["rpm_sha256"] = digest(rpm)
        record["elf_path"] = str(elf)
        obj = side / "rpmbuild/BUILD/re2/obj/so/re2/re2.o"
        magic = obj.read_bytes()[:4].hex()
        record["object_magic"] = magic
        record["object_sha256"] = digest(obj)
        record["build_result"] = json.loads((side / "result.json").read_text())
        records[variant] = record
    a, b = records["baseline"], records["thinlto"]
    for key in ("bytes", "rpm_bytes", "load_filesz_sum"):
        rows.append({"metric": key, "baseline": a[key], "thinlto": b[key],
                     "delta": b[key]-a[key], "percent": round(100*(b[key]-a[key])/a[key], 3)})
    for section in (".text", ".rodata", ".data.rel.ro", ".ARM.exidx", ".ARM.extab", ".dynsym", ".dynstr"):
        x, y = a["sections"].get(section, 0), b["sections"].get(section, 0)
        rows.append({"metric": section, "baseline": x, "thinlto": y, "delta": y-x,
                     "percent": round(100*(y-x)/x, 3) if x else None})
    with (HERE / "analysis/size.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("metric", "baseline", "thinlto", "delta", "percent"))
        writer.writeheader(); writer.writerows(rows)
    (HERE / "analysis/elf.json").write_text(json.dumps(records, indent=2) + "\n")
    abi = {field: a[field] == b[field] for field in
           ("soname", "needed", "exported_symbols", "has_gnu_relro", "has_exec_stack", "has_wx_load", "has_textrel", "machine")}
    (HERE / "analysis/abi.json").write_text(json.dumps(abi, indent=2) + "\n")
    print(json.dumps({"rows": rows, "abi": abi, "magic": {v: records[v]["object_magic"] for v in records}}, indent=2))


if __name__ == "__main__":
    main()
