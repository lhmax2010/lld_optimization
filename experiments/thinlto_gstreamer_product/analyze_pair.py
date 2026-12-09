#!/usr/bin/env python3
"""Compare exact-path ELF payloads in a GStreamer RPM pair."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
from collections import Counter

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "thinlto_platform/analyze_pair.py"
spec = importlib.util.spec_from_file_location("thinlto_elf_reader", PRIOR)
elf_reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(elf_reader)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(side):
    result = {"rpms": {}, "elf": {}}
    for rpm in sorted((HERE / "artifacts" / side).glob("*.rpm")):
        result["rpms"][rpm.name] = {"bytes": rpm.stat().st_size, "sha256": digest(rpm)}
        if any(token in rpm.name for token in ("-debuginfo-", "-debugsource-")):
            continue
        destination = HERE / "analysis" / "extracted" / side / rpm.stem
        if not destination.exists():
            elf_reader.unpack_rpm(rpm, destination)
        for path in sorted(destination.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as stream:
                if stream.read(4) != b"\x7fELF":
                    continue
            relative = str(path.relative_to(destination))
            if relative in result["elf"]:
                raise RuntimeError(f"duplicate ELF payload path: {relative}")
            record = elf_reader.elf_record(path)
            record["rpm"] = rpm.name
            result["elf"][relative] = record
    return result


def main():
    analysis = HERE / "analysis"
    analysis.mkdir(exist_ok=True)
    raw = {side: load(side) for side in ("baseline", "candidate")}
    (analysis / "elf-raw.json").write_text(json.dumps(raw, indent=2) + "\n")
    rows = []
    for path in sorted(set(raw["baseline"]["elf"]) | set(raw["candidate"]["elf"])):
        a = raw["baseline"]["elf"].get(path)
        b = raw["candidate"]["elf"].get(path)
        row = {"path": path, "status": "PAIRED" if a and b else "UNPAIRED"}
        if a and b:
            for key in ("bytes", "load_filesz_sum"):
                row[key + "_a"] = a[key]
                row[key + "_b"] = b[key]
                row[key + "_delta"] = b[key] - a[key]
            for section in (".text", ".rodata", ".data.rel.ro", ".dynsym", ".dynstr",
                            ".rel.dyn", ".rela.dyn", ".relr.dyn", ".ARM.exidx", ".ARM.extab"):
                key = section.strip(".").replace(".", "_")
                row[key + "_a"] = a["sections"][section]
                row[key + "_b"] = b["sections"][section]
                row[key + "_delta"] = b["sections"][section] - a["sections"][section]
            row["sha256_a"], row["sha256_b"] = a["sha256"], b["sha256"]
            row["rpm_a"], row["rpm_b"] = a["rpm"], b["rpm"]
            row["soname_equal"] = a["soname"] == b["soname"]
            row["needed_equal"] = a["needed"] == b["needed"]
            row["exports_equal"] = Counter(map(tuple, a["exported_symbols"])) == Counter(map(tuple, b["exported_symbols"]))
            row["machine_equal"] = a["machine"] == b["machine"]
            row["versions_equal"] = {s[0].split("@")[-1] for s in a["imported_symbols"] if "@" in s[0]} == {s[0].split("@")[-1] for s in b["imported_symbols"] if "@" in s[0]}
            for key in ("has_gnu_relro", "has_exec_stack", "has_wx_load", "has_textrel"):
                row[key + "_equal"] = a[key] == b[key]
        rows.append(row)
    fields = sorted(set().union(*(r.keys() for r in rows)))
    with (analysis / "elf-comparison.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)
    rpm_rows = []
    for name in sorted(set(raw["baseline"]["rpms"]) | set(raw["candidate"]["rpms"])):
        a = raw["baseline"]["rpms"].get(name)
        b = raw["candidate"]["rpms"].get(name)
        rpm_rows.append({"rpm": name, "status": "PAIRED" if a and b else "UNPAIRED",
                         "bytes_a": a["bytes"] if a else "", "bytes_b": b["bytes"] if b else "",
                         "delta": b["bytes"]-a["bytes"] if a and b else "",
                         "sha256_a": a["sha256"] if a else "", "sha256_b": b["sha256"] if b else ""})
    with (analysis / "rpm-comparison.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, rpm_rows[0].keys())
        writer.writeheader()
        writer.writerows(rpm_rows)
    print(json.dumps({"rpm_count": len(rpm_rows), "elf_count": len(rows),
                      "unpaired_elf": sum(r["status"] != "PAIRED" for r in rows)}, indent=2))


if __name__ == "__main__":
    main()
