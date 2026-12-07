#!/usr/bin/env python3
"""Derive one row per production RPM and ELF from measured paired builds."""

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = ("nsjail", "libphonenumber", "lwe")


def write_csv(path, rows):
    fields = sorted(set().union(*(row.keys() for row in rows)))
    with path.open("w", newline="") as output:
        writer = csv.DictWriter(output, fields)
        writer.writeheader()
        writer.writerows(rows)


rpm_rows, elf_rows = [], []
for package in PACKAGES:
    package_dir = HERE / package
    source = package_dir / "analysis/raw.json"
    if not source.exists():
        continue
    raw = json.loads(source.read_text())
    for rpm_name in sorted(set(raw["baseline"]) | set(raw["thinlto"])):
        a, b = raw["baseline"].get(rpm_name), raw["thinlto"].get(rpm_name)
        if a is None or b is None:
            rpm_rows.append({"package": package, "rpm": rpm_name, "status": "UNPAIRED"})
            continue
        rpm_rows.append({"package": package, "rpm": rpm_name, "status": "PAIRED",
                         "baseline_bytes": a["rpm_bytes"], "thinlto_bytes": b["rpm_bytes"],
                         "delta_bytes": b["rpm_bytes"] - a["rpm_bytes"],
                         "change_percent": round(100 * (b["rpm_bytes"] - a["rpm_bytes"]) / a["rpm_bytes"], 4),
                         "baseline_sha256": a["rpm_sha256"], "thinlto_sha256": b["rpm_sha256"]})
        for elf_name in sorted(set(a["elf"]) | set(b["elf"])):
            x, y = a["elf"].get(elf_name), b["elf"].get(elf_name)
            if x is None or y is None:
                elf_rows.append({"package": package, "rpm": rpm_name, "elf": elf_name, "status": "UNPAIRED"})
                continue
            row = {"package": package, "rpm": rpm_name, "elf": elf_name, "status": "PAIRED",
                   "baseline_sha256": x["sha256"], "thinlto_sha256": y["sha256"]}
            for key, field in (("elf", "bytes"), ("text", ".text"), ("rodata", ".rodata"),
                               ("dynsym", ".dynsym"), ("dynstr", ".dynstr"),
                               ("arm_exidx", ".ARM.exidx"), ("load_filesz_sum", "load_filesz_sum")):
                old = x["sections"][field] if field.startswith(".") else x[field]
                new = y["sections"][field] if field.startswith(".") else y[field]
                row.update({f"{key}_baseline": old, f"{key}_thinlto": new, f"{key}_delta": new - old,
                            f"{key}_change_percent": round(100 * (new - old) / old, 4) if old else ""})
            elf_rows.append(row)

write_csv(HERE / "rpm-summary.csv", rpm_rows)
write_csv(HERE / "elf-summary.csv", elf_rows)
print(f"RPMs: {len(rpm_rows)}; ELFs: {len(elf_rows)}")
