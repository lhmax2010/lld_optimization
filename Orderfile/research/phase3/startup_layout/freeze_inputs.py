#!/usr/bin/env python3
"""Extract the public numeric fixture from the four frozen, local Map/ELF pairs."""

import argparse
from collections import Counter
import csv
from hashlib import file_digest
import json
from pathlib import Path
import sys

PHASE3 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PHASE3.parent / "phase2" / "validator"))
from elf import ELF
from layout import parse_map

RETAINED = {
    "R-A1": "links/R-A1/r1", "R-A2": "links/R-A2/r1",
    "R-E0": "3.2b2a-retained/r1", "R-E1": "3.2b2b-retained/r1",
}
DISTANCES = ("start_distance", "midpoint_distance", "both_centers_distance", "gap")


def read_tsv(path):
    with path.open() as source:
        return list(csv.DictReader(source, delimiter="\t"))


def write_tsv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerows(rows)


def hash_file(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_retained(root, group, freeze, receipt, sizes):
    directory = root / RETAINED[group]
    elf_file, map_file = directory / "result.elf", directory / "layout.map"
    for role, path in (("elf", elf_file), ("map", map_file)):
        expected = freeze["source_hashes"][group][role]
        require(hash_file(path) == expected == receipt[path.name], f"{group}: {role} SHA256 mismatch")

    elf = ELF(elf_file)
    require((elf.is_64, elf.machine, elf.type, elf.endian) == (False, 40, 3, "<"),
            f"{group}: invalid ELF identity")
    require(elf.build_id == sizes["build_id"], f"{group}: Build ID mismatch")
    code = next(section for section in elf.sections if section.name == ".text")
    require(len(elf.exec_segments) == 1, f"{group}: unexpected executable segments")
    address, offset, length = elf.exec_segments[0]
    require(address <= code.address and code.address + code.size <= address + length,
            f"{group}: .text exceeds file-backed executable segment")
    rows = sorted((row for row in parse_map(map_file.read_text()).values()
                   if row.output == ".text" and row.size), key=lambda row: row.address)
    internal = [row for row in rows if row.input.startswith("<internal>")]
    require(len(internal) == 1 and internal[0] is rows[-1]
            and internal[0].input == "<internal>:(.text.thunk)",
            f"{group}: unexpected synthetic layout")
    ordinary = {row.input: row for row in rows[:-1]}
    require(len(ordinary) == len(rows) - 1 == freeze["scope"]["sections"],
            f"{group}: unsupported section count or duplicate labels")
    meta = {
        "text_base": code.address, "text_size": code.size,
        "exec_segment": [address, offset, length], "build_id": elf.build_id,
        "synthetic_tail": {
            "address": internal[0].address, "size": internal[0].size,
            "alignment": internal[0].alignment,
        },
    }
    return ordinary, meta, elf


def entry_candidates(elf, by_label):
    """Final STT_FUNC names unique among definitions, exactly at a Map section start."""
    functions = elf.symbols()
    require(functions is not None, "R-E1: missing full symbol table")
    targets = {row.address: key for key, row in by_label.items()}
    definitions = Counter(sym.name for sym in functions if sym.section != 0)
    candidates = set()
    for sym in functions:
        if sym.type != 2 or sym.size <= 0 or definitions[sym.name] != 1:
            continue
        if not 0 < sym.section < len(elf.sections) or elf.sections[sym.section].name != ".text":
            continue
        key = targets.get(elf.code_address(sym))
        if key is not None and sym.size <= by_label[key].size:
            candidates.add(key)
    return candidates


def focus_functions(historical, by_group, id_by_label, scope):
    explicit = (historical / "3.2b2a/E0.order").read_text().splitlines()
    startup = (historical / "3.2b2a/startup-symbols.txt").read_text().splitlines()
    ranked = read_tsv(historical / "3.2b2b/ranked-placement.tsv")
    require([row["name"] for row in ranked] == explicit and len(set(explicit)) == scope["explicit_sections"],
            "frozen 199 explicit names mismatch")
    require(len(set(startup)) == len(startup) == scope["startup_functions"], "startup list count mismatch")
    require({row["name"] for row in ranked if int(row["startup"])} == set(startup),
            "startup list does not match rank receipt")
    result = []
    for rank, row in enumerate(ranked):
        label, size = row["input_section"], int(row["size"])
        offsets = []
        for group, by_label in by_group.items():
            section = by_label[label]
            offset = int(row[f"{group}_addr"], 16) - section.address
            require(section.row == int(row[f"{group}_row"]) and 0 <= offset <= section.size - size,
                    f"{group}: function-to-section receipt mismatch at rank {rank + 1}")
            offsets.append(offset)
        require(id_by_label[label] == rank and len(set(offsets)) == 1,
                f"unexpected prefix ID or changing function offset at rank {rank + 1}")
        result.append((rank, int(row["startup"]), offsets[0], size))
    return result


def graph_evidence(historical, by_group, id_by_label, scope):
    rows = read_tsv(historical / "3.2b2b/fixed-87-edges.tsv")
    require(len(rows) == scope["edges"] and sum(int(row["weight"]) for row in rows) == scope["weight"],
            "fixed graph scope mismatch")
    weights = [int(row["weight"]) for row in rows]
    require(weights == sorted(weights, reverse=True), "historical graph weight order changed")
    result = []
    edge_ids = set()
    for row in rows:
        src, dst = row["caller_input"], row["callee_input"]
        edge = id_by_label[src], id_by_label[dst]
        require(edge not in edge_ids, "duplicate canonical edge")
        edge_ids.add(edge)
        coords = []
        for group, by_label in by_group.items():
            require(by_label[src].address == int(row[f"{group}_caller_va"])
                    and by_label[dst].address == int(row[f"{group}_callee_va"]),
                    f"{group}: edge endpoint mismatch")
            coords.extend(int(float(row[f"{group}_{name}"]) * (2 if name == "both_centers_distance" else 1))
                          for name in DISTANCES)
        result.append((*edge, int(row["weight"]), *coords))
    require(rows[0]["weight"] == "324" and "ff_h264_decode_mb_cabac" in rows[0]["caller_input"]
            and "get_cabac_noinline" in rows[0]["callee_input"], "CABAC receipt mismatch")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retained-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    historical = PHASE3 / "evidence"
    study = historical / "3.3b"
    freeze = json.loads((study / "freeze.json").read_text())
    for filename, sha in freeze["list_hashes"].items():
        require(hash_file(historical / "3.2b2a" / filename) == sha, f"{filename}: SHA256 mismatch")

    receipts = json.loads((historical / "3.2b2b/repeatability.json").read_text())
    sizes = json.loads((historical / "3.2b2b/size-unwind.json").read_text())["sizes"]
    by_group, meta = {}, {}
    for group in RETAINED:
        runs = receipts[group]
        require(len(runs) == 3 and all(run["hashes"] == runs[0]["hashes"] for run in runs),
                f"{group}: prior reproducibility receipt mismatch")
        by_group[group], meta[group], elf = load_retained(
            args.retained_root, group, freeze, runs[0]["hashes"], sizes[group])
        if group == "R-E1":
            candidates = entry_candidates(elf, by_group[group])
        elf.data.close()

    ref = by_group["R-E1"]
    labels = sorted(ref, key=lambda label: ref[label].address)
    for group, sections in by_group.items():
        require({label: (row.size, row.alignment) for label, row in sections.items()}
                == {label: (row.size, row.alignment) for label, row in ref.items()},
                f"{group}: section identities, sizes or alignments differ")
    ids = {label: index for index, label in enumerate(labels)}
    focus = focus_functions(historical, by_group, ids, freeze["scope"])
    graph = graph_evidence(historical, by_group, ids, freeze["scope"])

    args.output.mkdir(parents=True, exist_ok=True)
    write_tsv(args.output / "sections.tsv", [
        ("id", "size", "alignment", "unique_final_entry_candidate", *RETAINED),
        *((ids[label], ref[label].size, ref[label].alignment, int(label in candidates),
           *(by_group[group][label].address for group in RETAINED)) for label in labels),
    ])
    write_tsv(args.output / "explicit.tsv", [("id", "startup", "offset", "size"), *focus])
    write_tsv(args.output / "edges.tsv", [
        ("caller", "callee", "weight",
         *(f"{group}_{field}" for group in RETAINED for field in
           ("start", "midpoint", "both_centers_x2", "gap"))),
        *graph,
    ])
    (args.output / "artifact-metadata.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
