#!/usr/bin/env python3
"""Static R1/R2 ICF comparison for an exact R0 linker replay directory."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"analysis"))
from elf_audit import parse_elf


def symbols(path):
    p = subprocess.run(["readelf", "-W", "--dyn-syms", "-d", str(path)], capture_output=True, text=True, check=True)
    exports, imports = Counter(), Counter()
    for line in p.stdout.splitlines():
        m = re.match(r"\s*\d+:\s+\S+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", line)
        if not m:
            continue
        typ, bind, vis, ndx, name = m.groups()
        if bind in ("GLOBAL", "WEAK"):
            (imports if ndx == "UND" else exports)[(name, typ, bind, vis)] += 1
    return {"exports": exports, "imports": imports,
            "needed": sorted(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", p.stdout)),
            "soname": re.findall(r"\(SONAME\).*?\[([^\]]+)\]", p.stdout)}


def metadata(path):
    data = path.read_bytes()
    row = parse_elf(data)
    sym = symbols(path)
    is32 = data[4] == 1
    phoff = struct.unpack_from('<I' if is32 else '<Q', data, 28 if is32 else 32)[0]
    phentsize, phnum = struct.unpack_from('<HH', data, 42 if is32 else 54)
    stack_flags = []
    for index in range(phnum):
        at = phoff + index * phentsize
        if struct.unpack_from('<I', data, at)[0] == 0x6474e551:
            stack_flags.append(struct.unpack_from('<I', data, at + (24 if is32 else 4))[0])
    version_info = subprocess.run(['readelf', '-W', '--version-info', str(path)],
                                  capture_output=True, check=True).stdout
    sections = {s["name"]: s["size"] for s in row["sections"]}
    return {"sha256": row["sha256"], "bytes": row["size"],
            "text": row["text"], "exidx": sections.get(".ARM.exidx", 0),
            "extab": sections.get(".ARM.extab", 0), "dynsym": row["dynsym_bytes"],
            "rel_dyn": sections.get(".rel.dyn", 0),
            "load_filesz_sum": row["load_filesz_sum"],
            "load_memsz_sum": sum(x["memsz"] for x in row["loads"]),
            "load_flags": [x["flags"] for x in row["loads"]],
            "relro_count": row["relro_count"], "bind_now": row["bind_now"],
            "textrel": any(tag == 22 for tag, _ in row["dynamic_tags"]),
            "wx": any(x["flags"] & 3 == 3 for x in row["loads"]),
            "gnu_stack_flags": stack_flags, "version_info": version_info.decode(errors='replace'),
            "machine": row["machine"], "elf_class": row["elf_class"],
            **sym}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("results", type=Path)
    p.add_argument("--llvm-readelf", type=Path, required=True)
    a = p.parse_args()
    report = json.loads((a.results/"result.json").read_text())
    if len(report["records"]) != 3 or not report["r0_exact"]:
        raise SystemExit("R0 exact replay and three linked arms required")
    rows = {arm: metadata(a.results/f"{arm}.elf") for arm in ("R0", "R1", "R2")}
    abi_keys = ("exports", "imports", "needed", "soname", "machine", "elf_class", "version_info")
    security_keys = ("load_flags", "relro_count", "bind_now", "textrel", "wx", "gnu_stack_flags")
    abi_changed = [k for k in abi_keys if rows["R1"][k] != rows["R2"][k]]
    security_changed = [k for k in security_keys if rows["R1"][k] != rows["R2"][k]]
    for arm in rows:
        with (a.results/f"{arm}.unwind.log").open("wb") as log:
            check = subprocess.run([str(a.llvm_readelf), "--unwind", str(a.results/f"{arm}.elf")],
                                   stdout=log, stderr=subprocess.STDOUT)
        rows[arm]["unwind_exit"] = check.returncode
        rows[arm]["exports"] = sum(rows[arm]["exports"].values())
        rows[arm]["imports"] = sum(rows[arm]["imports"].values())
    log = (a.results/"R2.stderr").read_text(errors="replace") + (a.results/"R2.stdout").read_text(errors="replace")
    folds = len(re.findall(r"removing identical section", log))
    result = {"target": report["target"], "r0_exact": True, "arms": rows,
              "r1_to_r2_delta": {k: rows["R2"][k]-rows["R1"][k]
                                  for k in ("bytes", "text", "exidx", "extab", "dynsym", "rel_dyn",
                                            "load_filesz_sum", "load_memsz_sum")},
              "abi_changed_fields": abi_changed, "security_changed_fields": security_changed,
              "icf_removal_log_lines": folds,
              "static_abi": "PASS" if not abi_changed else "FAIL_OR_REVIEW",
              "static_security": "PASS" if not security_changed else "FAIL_OR_REVIEW",
              "ehabi_format": "PASS" if all(rows[x]["unwind_exit"] == 0 for x in rows) else "FAIL",
              "ehabi_semantics": "NOT_VERIFIED"}
    (a.results/"static-analysis.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps({k: result[k] for k in ("target", "r1_to_r2_delta", "icf_removal_log_lines",
                                               "static_abi", "static_security", "ehabi_format")}))


if __name__ == "__main__":
    main()
