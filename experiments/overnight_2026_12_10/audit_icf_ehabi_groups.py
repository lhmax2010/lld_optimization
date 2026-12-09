#!/usr/bin/env python3
"""Conservatively audit uniquely named, newly coalesced ARM function symbols.

Only symbols unique in both unstripped links enter the audit. Unnamed sections
and duplicate symbol names remain explicitly outside this coverage.
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
import re
import subprocess


SYMBOL = re.compile(r"\s*\d+:\s+([0-9a-fA-F]+)\s+(\d+)\s+FUNC\s+\S+\s+\S+\s+(\S+)\s+(.+)$")


def function_symbols(path):
    result = subprocess.run(["readelf", "-Ws", str(path)], capture_output=True,
                            text=True, check=True).stdout
    names = defaultdict(list)
    for line in result.splitlines():
        match = SYMBOL.match(line)
        if not match:
            continue
        addr, size, section, name = match.groups()
        if section in ("UND", "ABS") or not int(size) or not int(addr, 16):
            continue
        name = name.split("@", 1)[0].strip()
        names[name].append((int(addr, 16), int(size)))
    return {name: values[0] for name, values in names.items() if len(values) == 1}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    old = function_symbols(args.results / "R1.elf")
    new = function_symbols(args.results / "R2.elf")
    grouped = defaultdict(list)
    for name in old.keys() & new.keys():
        grouped[new[name][0]].append((old[name][0], new[name][1], name))
    rows = []
    for new_addr, members in sorted(grouped.items()):
        original_addresses = sorted({addr for addr, _, _ in members})
        if len(original_addresses) < 2:
            continue
        rows.append({"icf_address_hex": hex(new_addr),
                     "baseline_addresses_hex": " ".join(hex(x) for x in original_addresses),
                     "candidate_symbol_sizes": " ".join(str(size) for _, size, _ in members),
                     "symbols": " ".join(name for _, _, name in members)})
    out = args.results / "unique-symbol-fold-groups.csv"
    with out.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("icf_address_hex", "baseline_addresses_hex",
                                                       "candidate_symbol_sizes", "symbols"))
        writer.writeheader()
        writer.writerows(rows)
    print(f"unique_old={len(old)} unique_new={len(new)} comparable={len(old.keys() & new.keys())} "
          f"groups={len(rows)}")


if __name__ == "__main__":
    main()
