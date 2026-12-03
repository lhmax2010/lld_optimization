#!/usr/bin/env python3
"""Associate exact names with frozen ET_REL sections and classify unresolved trace IDs."""
import argparse
from collections import Counter, defaultdict
import csv
from functools import cache
import json
from pathlib import Path
import re
import subprocess
import sys


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("helper", "validator", "trace-identity", "training-elf", "release-elf",
                "release-build", "release-map", "release-lock", "output"):
        cli.add_argument("--" + key, type=Path, required=True)
    arg = cli.parse_args()
    sys.path[:0] = [str(arg.helper), str(arg.validator)]
    from elf import ELF
    from layout import parse_map
    from map_identity import sha, source_key, union_size
    from source_identity import declarations

    def functions(elf):
        result = defaultdict(set)
        for sym in elf.symbols():
            if (sym.type == 2 and 0 < sym.section < len(elf.sections)
                    and elf.sections[sym.section].name == ".text"):
                result[sym.name].add((sym.value & ~1, sym.size))
        return result

    rows = list(csv.DictReader(arg.trace_identity.open(), delimiter="\t"))
    training = functions(ELF(arg.training_elf))
    elf = ELF(arg.release_elf)
    release = functions(elf)
    wanted = {row["profile_linkage_name"] for row in rows}
    addrs = sorted({addr for name in wanted for addr, _ in training[name]})
    debug_lines = subprocess.run(
        ["addr2line", "-e", str(arg.training_elf)], input="".join(f"{a:x}\n" for a in addrs),
        capture_output=True, check=True, text=True,
    ).stdout.splitlines()
    assert len(debug_lines) == len(addrs)
    debug = dict(zip(addrs, [source_key(line.split(":", 1)[0]) for line in debug_lines]))

    objects = {r["token"]: r["sha256"] for r in json.loads(arg.release_lock.read_text())["objects"]
               if r["token"].startswith("libavcodec/")}
    assert len(objects) == 363
    mapped = defaultdict(list)
    for section in parse_map(arg.release_map.read_text()).values():
        if section.output == ".text":
            mapped[section.input].append(section)
    direct = defaultdict(set)
    for token, digest in objects.items():
        path = arg.release_build / token
        assert sha(path) == digest
        obj = ELF(path)
        for sym in obj.symbols(wanted=wanted):
            if sym.type != 2 or not 0 < sym.section < len(obj.sections) or not sym.size:
                continue
            section = obj.sections[sym.section]
            if not section.flags & 4:
                continue
            offset = sym.value & ~1
            for placed in mapped[f"{token}:({section.name})"]:
                addr = placed.address + offset
                if offset + sym.size <= placed.size and (addr, sym.size) in release[sym.name]:
                    direct[sym.name].add((token, placed.row, section.name, addr, sym.size))

    @cache
    def dwarf_inline(token):
        obj = arg.release_build / token
        info = subprocess.run(["readelf", "--debug-dump=info", str(obj)],
                              check=True, capture_output=True, text=True).stdout
        die = re.split(r"^\s*<\d+><([0-9a-f]+)>: Abbrev Number: ", info, flags=re.M)
        linkage = {}
        concrete = set()
        for offset, block in zip(die[1::2], die[2::2]):
            name = re.search(r"DW_AT_linkage_name\s*:\s*.*?(_Z\S+)\s*$", block, re.M)
            tag = block.partition("\n")[0]
            if "(DW_TAG_subprogram)" in tag and name:
                linkage[offset] = name[1]
            if "(DW_TAG_inlined_subroutine)" in tag and re.search(r"DW_AT_(?:low_pc|ranges)", block):
                origin = re.search(r"DW_AT_abstract_origin\s*:\s*<0x([0-9a-f]+)>", block)
                if origin:
                    concrete.add(origin[1])
        return {linkage[o] for o in concrete if o in linkage}

    classes = Counter()
    emitted_bytes, same_train, same_release = [], [], []
    output = []
    duplicates = Counter(row["profile_linkage_name"] for row in rows)
    for row in rows:
        source, name, category = (row[k] for k in
                                  ("profile_source", "profile_linkage_name", "release_name_state"))
        src = "" if source in ("", "UNKNOWN") else source
        matches = {(addr, size) for addr, size in training[name] if size and (not src or debug[addr] == src)}
        taddr, tsize = next(iter(matches)) if len(matches) == 1 else (0, 0)
        if tsize:
            emitted_bytes.append((taddr, taddr + tsize))
        detail, rel_obj, rel_sec, rel_row, rel_size = "UNKNOWN", "", "", "", ""
        if category == "EXACT_UNIQUE":
            detail = "EXACT_WITHOUT_UNIQUE_TU_BINDING"
            if duplicates[name] == len(direct[name]) == 1 and tsize:
                obj, map_row, sec_name, addr, size = next(iter(direct[name]))
                if debug[taddr] == Path(obj).with_suffix(".c").as_posix():
                    detail = "UNIQUE_SAME_TU"
                    rel_obj, rel_sec, rel_row, rel_size = obj, sec_name, map_row, size
                    same_train.append((taddr, taddr + tsize))
                    same_release.append((addr, addr + size))
        elif category.startswith("ROOT_ONLY") or category == "EXACT_AMBIGUOUS":
            detail = category
        elif int(row["exact_object_definitions"]):
            detail = "OBJECT_DEFINITION_WITHOUT_FINAL_EXACT_NAME"
        elif src:
            source_object = Path(src).with_suffix(".o").as_posix()
            if source_object in objects and name.startswith("_Z"):
                if name in dwarf_inline(source_object):
                    detail, rel_obj = "RELEASE_INLINE_INSTANCE", source_object
                else:
                    decls = declarations(arg.release_build / source_object)
                    if any(path == src and symbol == name for defs in decls.values()
                           for path, _, symbol in defs):
                        detail, rel_obj = "RELEASE_DWARF_DECLARATION_ONLY", source_object
        classes[detail] += 1
        classes["UNKNOWN_TRAINING_SIZE"] += not tsize
        output.append((source or "UNKNOWN", name, category, detail, tsize or "UNKNOWN",
                       rel_obj or "UNKNOWN", rel_sec or "UNKNOWN", rel_row or "UNKNOWN",
                       rel_size or "UNKNOWN"))

    arg.output.mkdir()
    with (arg.output / "attribution.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(("profile_source", "profile_linkage_name", "exact_root_state", "classification",
                         "known_training_bytes", "release_object", "release_input_section",
                         "release_map_row", "known_release_bytes"))
        writer.writerows(output)
    summary = {
        "non_marker_scope": len(rows), "detail_counts": dict(classes),
        "known_training_bytes_union": union_size(emitted_bytes),
        "unique_source_training_bytes_union": union_size(same_train),
        "unique_source_release_bytes_union": union_size(same_release),
        "release_text_bytes": next(s.size for s in elf.sections if s.name == ".text"),
    }
    (arg.output / "attribution.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
