#!/usr/bin/env python3
"""Look for source declaration joins for unmatched local names, without emitting an orderfile."""
import argparse
from collections import Counter, defaultdict
import csv
from functools import cache
import json
from pathlib import Path
import re
import subprocess
import sys

from map_identity import sha, source_key, union_size


@cache
def declarations(obj):
    text = subprocess.run(["readelf", "--debug-dump=info,rawline", str(obj)],
                          capture_output=True, check=True, text=True).stdout
    assert text.count("(DW_TAG_compile_unit)") == 1, obj
    version = int(re.search(r"^   Version:\s+(\d+)", text, re.M)[1])
    directories, files = {}, {}
    table = None
    for line in text.splitlines():
        if line.startswith(" The Directory Table"):
            table = directories
        elif line.startswith(" The File Name Table"):
            table = files
        elif line.startswith(" Line Number Statements"):
            break
        elif table is not None:
            match = re.match(r"\s+(\d+)\s+(.+)", line)
            if not match:
                continue
            idx, rest = int(match[1]), match[2]
            if table is directories:
                directories[idx] = rest.rsplit("): ", 1)[-1]
            else:
                fields = rest.split(None, 2 if version == 5 else 3)
                if len(fields) < (3 if version == 5 else 4):
                    continue
                filename = fields[-1].rsplit("): ", 1)[-1]
                files[idx] = source_key(str(Path(directories.get(int(fields[0]), "")) / filename))
    hits = defaultdict(set)
    blocks = re.split(r"^\s*<\d+><[0-9a-f]+>: Abbrev Number: ", text, flags=re.M)
    for block in blocks[1:]:
        if "(DW_TAG_subprogram)" not in block.partition("\n")[0]:
            continue
        attrs = {key: val.rsplit("): ", 1)[-1] for key, val in re.findall(
            r"DW_AT_(name|linkage_name|decl_file|decl_line)\s*: ([^\n]+)", block)}
        if {"name", "decl_file", "decl_line"} <= attrs.keys():
            path = files.get(int(attrs["decl_file"]), "")
            hits[attrs["name"]].add((path, int(attrs["decl_line"]), attrs.get("linkage_name", "")))
    return hits


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("validator", "training-build", "release-build", "release-lock", "release-elf",
                "release-map", "identity", "output"):
        cli.add_argument("--" + key, type=Path, required=True)
    args = cli.parse_args()
    sys.path.insert(0, str(args.validator))
    from elf import ELF
    from layout import parse_map

    locked = {r["token"]: r["sha256"] for r in json.loads(args.release_lock.read_text())["objects"]}
    image = ELF(args.release_elf)
    final = {(sym.name, sym.value & ~1, sym.size) for sym in image.symbols()
             if sym.type == 2 and 0 < sym.section < len(image.sections)
             and image.sections[sym.section].name == ".text"}
    sections = defaultdict(list)
    for s in parse_map(args.release_map.read_text()).values():
        if s.output == ".text":
            sections[s.input].append(s)
    data = list(csv.DictReader(args.identity.open(), delimiter="\t"))
    counts = Counter()
    present = []
    out_rows = []
    for row in data:
        if row["release_name_state"] != "UNMATCHED":
            continue
        source, name = row["profile_source"], row["profile_linkage_name"]
        token = Path(source).with_suffix(".o").as_posix() if source else ""
        state, line, binding, size = "UNKNOWN", "", "", ""
        if token in locked and (args.training_build / token).is_file():
            training, release = args.training_build / token, args.release_build / token
            assert sha(release) == locked[token]
            train_lines = {line for path, line, _ in declarations(training).get(name, ()) if path == source}
            candidates = {(line, linkage) for path, line, linkage in declarations(release).get(name, ())
                          if path == source and line in train_lines and linkage.startswith("_ZL")
                          and ".__uniq." in linkage}
            if len(candidates) > 1:
                state = "DWARF_SOURCE_AMBIGUOUS"
            elif len(candidates) == 1:
                line, binding = next(iter(candidates))
                raw = ELF(release)
                hits = []
                for sym in raw.symbols(wanted={binding}):
                    if sym.type == 2 and 0 < sym.section < len(raw.sections):
                        key = f"{token}:({raw.sections[sym.section].name})"
                        for s in sections[key]:
                            addr = s.address + (sym.value & ~1)
                            if sym.size and addr + sym.size <= s.address + s.size and (binding, addr, sym.size) in final:
                                hits.append((addr, addr + sym.size))
                if len(hits) == 1:
                    state = "DWARF_SOURCE_JOIN"
                    size = hits[0][1] - hits[0][0]
                    present.extend(hits)
        counts[state] += 1
        out_rows.append((source, name, state, line, binding, size))
    with args.output.open("w", newline="") as file:
        out = csv.writer(file, delimiter="\t", lineterminator="\n")
        out.writerow(("source", "profile_name", "status", "decl_line", "release_elf_name", "release_text_bytes"))
        out.writerows([value if value != "" else "UNKNOWN" for value in row] for row in out_rows)
    print(json.dumps({"counts": counts, "decl_join_release_text_bytes_union": union_size(present)}, sort_keys=True))


if __name__ == "__main__":
    main()
