#!/usr/bin/env python3
"""Compare E/P LLD replay output, isolating allowed runtime-helper changes."""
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


def readelf(path, *args):
    return subprocess.run(["readelf", "-W", *args, str(path)],
                          capture_output=True, text=True, check=True).stdout


def dyn_symbols(path):
    content = readelf(path, "--dyn-syms", "-d")
    exports, imports = Counter(), Counter()
    for line in content.splitlines():
        match = re.match(r"\s*\d+:\s+\S+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", line)
        if not match:
            continue
        typ, binding, visibility, index, name = match.groups()
        if binding not in ("GLOBAL", "WEAK"):
            continue
        (imports if index == "UND" else exports)[(name, typ, binding, visibility)] += 1
    needed = sorted(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", content))
    soname = sorted(re.findall(r"\(SONAME\).*?\[([^\]]+)\]", content))
    versions = Counter(re.findall(r"Name:\s+(\S+)", readelf(path, "--version-info")))
    return imports, exports, needed, soname, versions


def stack_flags(data):
    is32 = data[4] == 1
    phoff = struct.unpack_from("<I" if is32 else "<Q", data, 28 if is32 else 32)[0]
    entry_size, count = struct.unpack_from("<HH", data, 42 if is32 else 54)
    return [struct.unpack_from("<I", data, phoff + i * entry_size + (24 if is32 else 4))[0]
            for i in range(count) if struct.unpack_from("<I", data, phoff + i * entry_size)[0] == 0x6474e551]


def metadata(path, llvm_readelf):
    data = path.read_bytes()
    elf = parse_elf(data)
    imports, exports, needed, soname, versions = dyn_symbols(path)
    unwind = subprocess.run([str(llvm_readelf), "--unwind", str(path)], capture_output=True, text=True)
    sections = {row["name"]: row["size"] for row in elf["sections"]}
    return {"sha256": elf["sha256"], "bytes": elf["size"], "text": elf["text"],
            "load_file_bytes": elf["load_filesz_sum"],
            "load_mem_bytes": sum(x["memsz"] for x in elf["loads"]),
            "exidx": sections.get(".ARM.exidx", 0), "extab": sections.get(".ARM.extab", 0),
            "dynsym": elf["dynsym_bytes"], "rel_dyn": sections.get(".rel.dyn", 0),
            "jump_slot": elf["relocation_types"].get("22", 0),
            "imports": imports, "exports": exports, "needed": needed,
            "soname": soname, "versions": versions,
            "security": {"load_flags": [x["flags"] for x in elf["loads"]],
                         "stack_flags": stack_flags(data), "relro_count": elf["relro_count"],
                         "bind_now": elf["bind_now"], "textrel": any(t == 22 for t, _ in elf["dynamic_tags"]),
                         "wx": any(x["flags"] & 3 == 3 for x in elf["loads"])},
            "machine": elf["machine"], "class": elf["elf_class"],
            "unwind_ok": unwind.returncode == 0 and "error:" not in unwind.stdout.lower() + unwind.stderr.lower()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("--archive-symbols", type=Path, required=True)
    parser.add_argument("--llvm-readelf", type=Path, required=True)
    args = parser.parse_args()
    replay = json.loads((args.results/"result.json").read_text())
    if not replay["s0_exact"] or len(replay["records"]) != 3:
        raise SystemExit("exact original replay and three linked arms required")
    elf = {arm: metadata(args.results/f"{arm}.elf", args.llvm_readelf) for arm in ("S0", "E", "P")}
    archive = set(json.loads(args.archive_symbols.read_text()))

    def is_helper(sym):
        name = sym[0]
        return "@GCC_" in name or name.split("@", 1)[0] in archive

    def filter_symbols(counter, helper):
        return Counter({k: v for k, v in counter.items() if is_helper(k) == helper})

    helper_imports = {arm: {k[0]: v for k, v in filter_symbols(elf[arm]["imports"], True).items()}
                      for arm in ("E", "P")}
    nonhelper_changed = (filter_symbols(elf["E"]["imports"], False) !=
                         filter_symbols(elf["P"]["imports"], False) or
                         filter_symbols(elf["E"]["exports"], False) !=
                         filter_symbols(elf["P"]["exports"], False))
    helper_exports_changed = filter_symbols(elf["E"]["exports"], True) != filter_symbols(elf["P"]["exports"], True)
    non_gcc_versions_changed = ({k: v for k, v in elf["E"]["versions"].items() if not k.startswith("GCC_")} !=
                                {k: v for k, v in elf["P"]["versions"].items() if not k.startswith("GCC_")})
    needed_changed = elf["E"]["needed"] != elf["P"]["needed"]
    soname_changed = elf["E"]["soname"] != elf["P"]["soname"]
    security_changed = elf["E"]["security"] != elf["P"]["security"]
    abi_stop = nonhelper_changed or non_gcc_versions_changed or needed_changed or soname_changed or security_changed
    result = {"target": replay["target"], "s0_exact": True,
              "arms": {arm: {k: value for k, value in elf[arm].items()
                             if k not in ("imports", "exports", "versions")}
                       for arm in ("S0", "E", "P")},
              "helper_imports": helper_imports,
              "delta_p_minus_e": {k: elf["P"][k] - elf["E"][k]
                                   for k in ("bytes", "text", "load_file_bytes", "load_mem_bytes",
                                             "exidx", "extab", "dynsym", "rel_dyn", "jump_slot")},
              "nonhelper_symbols_changed": nonhelper_changed,
              "helper_exports_changed": helper_exports_changed,
              "non_gcc_versions_changed": non_gcc_versions_changed,
              "needed_changed": needed_changed, "soname_changed": soname_changed,
              "security_changed": security_changed,
              "stop_condition": abi_stop or not all(elf[x]["unwind_ok"] for x in elf)}
    (args.results/"analysis.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("target", "helper_imports", "delta_p_minus_e", "stop_condition")}))


if __name__ == "__main__":
    main()
