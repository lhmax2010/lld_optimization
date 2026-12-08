#!/usr/bin/env python3
"""Reuse the previous ThinLTO ELF reader for paired RPM payload analysis."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
from collections import Counter

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "thinlto_platform/analyze_pair.py"
spec = importlib.util.spec_from_file_location("prior_analyze_pair", OLD)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
PACKAGES = tuple(n for n in ("harfbuzz", "ffmpeg") if all(
    (HERE / "runs" / n / v / "result.json").exists() and
    json.loads((HERE / "runs" / n / v / "result.json").read_text()).get("exit_code") == 0
    for v in ("baseline", "thinlto")))


def main():
    rows = []
    raw = {}
    for package in PACKAGES:
        raw[package] = {}
        for variant in ("baseline", "thinlto"):
            side = HERE / "runs" / package / variant
            entries = {}
            for rpm in sorted((side / "rpmbuild/RPMS").rglob("*.rpm")):
                if any(token in rpm.name for token in ("debug", "devel", "doc")):
                    continue
                dest = side / "extracted" / rpm.stem
                if not dest.exists():
                    prior.unpack_rpm(rpm, dest)
                for file in sorted(dest.rglob("*")):
                    if not file.is_file() or file.is_symlink():
                        continue
                    with file.open("rb") as stream:
                        if stream.read(4) != b"\x7fELF":
                            continue
                    rel = str(file.relative_to(dest))
                    record = prior.elf_record(file)
                    entries[(rpm.name, rel)] = record
            raw[package][variant] = {"|".join(key): value for key, value in entries.items()}
        a, b = raw[package]["baseline"], raw[package]["thinlto"]
        for key in sorted(set(a) | set(b)):
            x, y = a.get(key), b.get(key)
            rpm_name, rel = key.split("|", 1)
            if x is None or y is None:
                rows.append({"package": package, "rpm": rpm_name, "elf": rel, "status": "UNPAIRED"})
                continue
            exports_x = Counter(tuple(s[:4]) for s in x["exported_symbols"])
            exports_y = Counter(tuple(s[:4]) for s in y["exported_symbols"])
            sec = (".text", ".rodata", ".data.rel.ro", ".ARM.exidx", ".ARM.extab")
            row = {"package": package, "rpm": rpm_name, "elf": rel, "status": "PAIRED",
                   "bytes_a": x["bytes"], "bytes_b": y["bytes"], "bytes_delta": y["bytes"]-x["bytes"],
                   "sha256_a": x["sha256"], "sha256_b": y["sha256"],
                   "load_a": x["load_filesz_sum"], "load_b": y["load_filesz_sum"],
                   "soname_equal": x["soname"] == y["soname"],
                   "needed_equal": x["needed"] == y["needed"],
                   "exports_equal": exports_x == exports_y,
                   "removed_exports": len(list((exports_x-exports_y).elements())),
                   "added_exports": len(list((exports_y-exports_x).elements())),
                   "relro_equal": x["has_gnu_relro"] == y["has_gnu_relro"],
                   "execstack_equal": x["has_exec_stack"] == y["has_exec_stack"],
                   "wx_equal": x["has_wx_load"] == y["has_wx_load"],
                   "textrel_equal": x["has_textrel"] == y["has_textrel"],
                   "machine_equal": x["machine"] == y["machine"],
                   "arch": x["machine"]}
            for s in sec:
                field = s.lstrip(".").replace(".", "_")
                row[field+"_a"] = x["sections"].get(s, 0)
                row[field+"_b"] = y["sections"].get(s, 0)
                row[field+"_delta"] = row[field+"_b"]-row[field+"_a"]
            rows.append(row)
    (HERE / "analysis").mkdir(exist_ok=True)
    (HERE / "analysis/elf-raw.json").write_text(json.dumps(raw, indent=2)+"\n")
    with (HERE / "analysis/elf-comparison.csv").open("w", newline="") as stream:
        fields = sorted(set().union(*(row.keys() for row in rows)))
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    for row in rows:
        print(row["package"], row["elf"], row.get("bytes_delta"), row.get("text_delta"), row.get("exports_equal"))


if __name__ == "__main__":
    main()
