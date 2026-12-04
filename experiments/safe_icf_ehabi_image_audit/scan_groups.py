#!/usr/bin/env python3
"""Bounded ELF32 ARM symbol-address evidence for existing Baseline/ICF pairs."""
import csv
import json
from pathlib import Path
import struct

OUT = Path(__file__).resolve().parent
SEL = json.loads((OUT / "selection.json").read_text())


def symbols(path):
    data = path.read_bytes()
    if data[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<H", data, 18)[0] != 40:
        return {}, "NOT_ELF32_ARM_LE"
    shoff = struct.unpack_from("<I", data, 0x20)[0]
    shentsize, shnum = struct.unpack_from("<HH", data, 0x2e)
    shs = [struct.unpack_from("<10I", data, shoff + i * shentsize) for i in range(shnum)]
    syms = [s for s in shs if s[1] == 2] or [s for s in shs if s[1] == 11]
    if not syms:
        return {}, "NO_SYMBOL_TABLE"
    sym = syms[0]
    if sym[6] >= shnum or sym[9] != 16:
        return {}, "UNSUPPORTED_SYMBOL_TABLE"
    names = shs[sym[6]]
    strings = data[names[4]:names[4] + names[5]]
    by_name = {}
    dup = set()
    for off in range(sym[4], sym[4] + sym[5], 16):
        noff, value, size, info, _, shndx = struct.unpack_from("<IIIBBH", data, off)
        if (info & 15) != 2 or not value or not size or not shndx or shndx >= 0xff00:
            continue
        end = strings.find(b"\0", noff)
        if end < 0:
            continue
        name = strings[noff:end].decode(errors="replace")
        if not name:
            continue
        if name in by_name and by_name[name] != (value, size):
            dup.add(name)
        by_name[name] = (value, size)
    for name in dup:
        by_name.pop(name, None)
    return by_name, "SYMTAB" if sym[1] == 2 else "DYNSYM"


def write(name, rows, fields):
    with (OUT / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    groups = []
    coverage = []
    for r in SEL:
        i = r["index"]
        bpath = OUT / "scratch/baseline/elf" / f"{i:04d}.elf"
        cpath = OUT / "scratch/icf/elf" / f"{i:04d}.elf"
        b, bt = symbols(bpath)
        c, ct = symbols(cpath)
        shared = b.keys() & c.keys()
        by_addr = {}
        for name in shared:
            addr, size = c[name]
            by_addr.setdefault(addr, []).append(name)
        observed = 0
        for addr, names in sorted(by_addr.items()):
            if len(names) < 2:
                continue
            baselines = sorted({b[n][0] for n in names})
            if len(baselines) < 2:
                continue
            observed += 1
            groups.append({"index": i, "path": r["path"], "package": r["package"],
                           "delta_text": r["delta_text"], "icf_address_hex": f"0x{addr:x}",
                           "symbol_count": len(names), "distinct_baseline_addresses": len(baselines),
                           "baseline_addresses_hex": " ".join(f"0x{x:x}" for x in baselines),
                           "candidate_symbol_sizes": " ".join(str(c[n][1]) for n in sorted(names)),
                           "symbols": " | ".join(sorted(names)), "symbol_source": ct})
        coverage.append({"index": i, "path": r["path"], "package": r["package"],
                         "delta_text": r["delta_text"], "baseline_symbols": len(b),
                         "candidate_symbols": len(c), "shared_names": len(shared),
                         "baseline_symbol_source": bt, "candidate_symbol_source": ct,
                         "new_shared_address_groups": observed,
                         "fold_evidence": "OBSERVED" if observed else "UNKNOWN"})
    write("observed-fold-groups.csv", groups,
          ["index", "path", "package", "delta_text", "icf_address_hex", "symbol_count",
           "distinct_baseline_addresses", "baseline_addresses_hex", "candidate_symbol_sizes",
           "symbols", "symbol_source"])
    write("elf-coverage.csv", coverage,
          ["index", "path", "package", "delta_text", "baseline_symbols", "candidate_symbols",
           "shared_names", "baseline_symbol_source", "candidate_symbol_source",
           "new_shared_address_groups", "fold_evidence"])
    print(json.dumps({"selected_pairs": len(SEL), "pairs_with_new_shared_addresses": sum(x["new_shared_address_groups"] > 0 for x in coverage),
                      "observed_groups": len(groups), "same_text_observed": sum(x["new_shared_address_groups"] > 0 and x["delta_text"] == 0 for x in coverage)}))


if __name__ == "__main__":
    main()
