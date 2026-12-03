#!/usr/bin/env python3
"""Bind ideal H1 extra ranks to retained ET_REL and final ELF entries, without linking."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from hashlib import sha256

from freeze_inputs import ELF, PHASE3, RETAINED, hash_file, load_retained, require
from simulate import Fixture, read_json, read_tsv, required_front_rank

ARCHIVE_LIST_SHA256 = "d2914ef51ba8a684804d2b4bfe4bc734995ba52790760fe7747ba4572615fe49"


def original_objects(root):
    lock = root / "g0/link-input-lock.json"
    historical = read_json(PHASE3 / "evidence/3.2b2b/g0.json")
    require(hash_file(lock) == historical["release_input_lock_sha256"], "direct objects lock hash mismatch")
    members = root / "audit/archive-members.json"
    require(hash_file(members) == ARCHIVE_LIST_SHA256, "extracted archive members receipt hash mismatch")
    objects = {r["token"]: (Path(r["path"]), r["sha256"]) for r in read_json(lock)["objects"]}
    objects.update({r["label"]: (Path(r["member"]["path"]), r["member"]["sha256"]) for r in read_json(members)})
    require(len(objects) == 379, "unexpected full ET_REL object closure")
    return objects


def desired_entries(elf, rows):
    labels_at = {row.address: i for i, row in rows.items()}
    syms = elf.symbols()
    final_counts = Counter(s.name for s in syms if s.section != 0)
    names = defaultdict(dict)
    for s in syms:
        if s.type != 2 or final_counts[s.name] != 1 or not 0 < s.section < len(elf.sections):
            continue
        if elf.sections[s.section].name != ".text":
            continue
        label = labels_at.get(elf.code_address(s))
        if label is not None and 0 <= s.size <= rows[label].size:
            names[label][s.name] = s.size
    return names


def analyze(root, order_file):
    fixture = Fixture(PHASE3 / "evidence/3.3b")
    reference = "R-E1"
    receipt = read_json(PHASE3 / "evidence/3.2b2b/repeatability.json")[reference][0]["hashes"]
    sizes = read_json(PHASE3 / "evidence/3.2b2b/size-unwind.json")["sizes"][reference]
    by_label, _, elf = load_retained(root, reference, fixture.freeze, receipt, sizes)
    ordered = sorted(by_label.values(), key=lambda row: row.address)
    order = tuple(int(r["H1_BOUNDARY"]) for r in read_tsv(order_file))
    require(len(order) == len(ordered) and set(order) == set(range(len(ordered)))
            and order[:len(fixture.prefix)] == fixture.prefix, "invalid H1 output permutation")
    front = required_front_rank(order[len(fixture.prefix):])
    rows = {i: ordered[i] for i in front}
    names = desired_entries(elf, rows)
    raw_names = {name for alternatives in names.values() for name in alternatives}
    elf.data.close()

    objects = original_objects(root)
    candidates = defaultdict(list)
    for token, (path, identity) in objects.items():
        require(hash_file(path) == identity, "ET_REL input hash mismatch")
        obj = ELF(path)
        for sym in obj.symbols(wanted=raw_names) or []:
            if sym.section != 0:
                candidates[sym.name].append((
                    token, obj.sections[sym.section].name if sym.section > 0 else None,
                    obj.code_address(sym), sym.type, sym.size,
                ))
        obj.data.close()

    rank_receipts = []
    for i in front:
        label, section = rows[i].input.rsplit(":(", 1)
        section = section[:-1]
        suitable = [(name, size) for name, size in sorted(names[i].items())
                    if candidates[name] == [(label, section, 0, 2, size)]]
        selected = max(suitable, key=lambda item: item[1]) if suitable else None
        rank_entry = {"section_id": i, "positive_size_final_entry_candidates": sum(v > 0 for v in names[i].values()),
                      "exact_unique_object_to_elf_entry": selected is not None,
                      "object_sha256": objects[label][1] if label in objects else None}
        if selected is not None:
            name, size = selected
            rank_entry.update({"symbol_size": size, "symbol_sha256": sha256(name.encode("utf-8", "surrogateescape")).hexdigest()})
            if size == 0:
                rank_entry["zero_size_public_crt_entry"] = name
        rank_receipts.append(rank_entry)
    return {
        "variant": "H1_BOUNDARY",
        "object_closure_definitions_checked": len(objects),
        "source_order_sha256": hash_file(order_file),
        "required_new_ranks": len(front),
        "unique_input_to_final_entry_bindings": sum(row["exact_unique_object_to_elf_entry"] for row in rank_receipts),
        "rank_receipts": rank_receipts,
        "actual_linker_placement": "UNKNOWN",
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--retained-root", required=True, type=Path)
    cli.add_argument("--orders", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    args = cli.parse_args()
    args.output.write_text(json.dumps(analyze(args.retained_root, args.orders), indent=2) + "\n")


if __name__ == "__main__":
    main()
