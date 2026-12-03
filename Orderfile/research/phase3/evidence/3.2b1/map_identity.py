#!/usr/bin/env python3
"""Use archived Validator evidence and exact compilation-unit joins for real trace names."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def root(name):
    """LLVM 22.1.8 lld/Common/Utils.cpp getRootSymbol."""
    return name.removesuffix(".Tgm").rsplit(".llvm.", 1)[0].rsplit(".__uniq.", 1)[0]


def source_key(path):
    parts = Path(path).parts
    return "/".join(parts[parts.index("libavcodec"):]) if "libavcodec" in parts else Path(path).name


def parse_order(path):
    source = ""
    for line in path.read_text().splitlines():
        if line.startswith(("# Ordered ", "# Warning: ")):
            continue
        if line.startswith("# "):
            source = source_key(line[2:])
        elif line and not line.startswith("#"):
            yield source, line
            source = ""


def union_size(ranges):
    end = total = 0
    for start, stop in sorted(ranges):
        total += max(0, stop - max(start, end))
        end = max(stop, end)
    return total


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("validator", "train-elf", "release-elf", "release-map", "release-build",
                "release-lock", "order", "out"):
        cli.add_argument("--" + key, required=True, type=Path)
    arg = cli.parse_args()
    sys.path.insert(0, str(arg.validator))
    from elf import ELF
    from layout import parse_map
    from validate import analyze

    def index(elf):
        by_name = defaultdict(set)
        for sym in elf.symbols():
            if (sym.type == 2 and 0 < sym.section < len(elf.sections) and
                    elf.sections[sym.section].name == ".text"):
                by_name[sym.name].add((sym.value & ~1, sym.size))
        return by_name

    work = arg.out
    work.mkdir()
    order = list(parse_order(arg.order))
    assert order and len(order) == len(set(order)), "duplicate complete profile identity"
    train_elf, release_elf = ELF(arg.train_elf), ELF(arg.release_elf)
    assert train_elf.machine == release_elf.machine == 40
    train, release = index(train_elf), index(release_elf)
    preserve = {name for _, name in order}
    roots = defaultdict(set)
    for name, intervals in release.items():
        roots[root(name)].update(intervals)

    unique_train_addrs = sorted({addr for _, name in order for addr, _ in train[name]})
    lines = subprocess.run(["addr2line", "-e", str(arg.train_elf)],
                           input="".join(f"{addr:x}\n" for addr in unique_train_addrs),
                           capture_output=True, check=True, text=True).stdout.splitlines()
    assert len(lines) == len(unique_train_addrs)
    debug = dict(zip(unique_train_addrs, (source_key(line.split(":", 1)[0]) for line in lines)))

    direct_order = work / "plain-names.order"
    direct_order.write_text("".join(name + "\n" for _, name in order))
    manifest = {
        "schema": 1, "link_id": "phase3.2b1-AutoFDO-R-A1-read-only",
        "target": {"machine": 40, "build_id": release_elf.build_id},
        "linker_profile": {"id": "phase3.2b1-offline-no-link"},
        "inputs": {role: {"path": str(value.resolve()), "sha256": sha(value)} for role, value in
                   (("elf", arg.release_elf), ("map", arg.release_map), ("orderfile", direct_order))},
    }
    manifest_file = work / "manifest.json"
    manifest_file.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    result = analyze(manifest_file)
    validator = {entry["name"]: entry for entry in result["entries"]}
    assert set(validator) == preserve
    (work / "validator-summary.json").write_text(json.dumps({
        key: result[key] for key in ("identity", "summary", "isd_compliance", "page_footprint", "inputs")
    }, indent=2, sort_keys=True) + "\n")

    sections = parse_map(arg.release_map.read_text())
    locked = {row["token"]: row["sha256"] for row in json.loads(arg.release_lock.read_text())["objects"]
              if row["token"].startswith("libavcodec/")}
    if len(locked) != 363:
        raise RuntimeError(f"Expected the 363 locked FFmpeg objects, got {len(locked)}")
    assert all(sha(arg.release_build / token) == digest for token, digest in locked.items())
    object_index = {}
    object_exact = defaultdict(set)
    object_roots = defaultdict(set)
    for token in locked:
        obj = ELF(arg.release_build / token)
        object_index[token] = set()
        for sym in obj.symbols():
            if sym.type != 2 or not 0 < sym.section < len(obj.sections):
                continue
            section = obj.sections[sym.section]
            if not section.flags & 4:
                continue
            object_index[token].add((sym.name, section.name))
            identity = (token, sym.section, sym.value & ~1, sym.size)
            object_exact[sym.name].add(identity)
            object_roots[root(sym.name)].add(identity)

    stats = Counter()
    train_known, train_bound, rel_bound = [], [], []
    unresolved_size = 0
    names_per_profile = Counter(name for _, name in order)
    rows = []
    for source, name in order:
        if name.startswith("av_poc_phase_"):
            stats["markers"] += 1
            continue
        # Keep all distinct final ranges; speculative source filtering never changes name metrics.
        rc = release[name]
        root_candidates = roots[root(name)]
        matched = ("EXACT_UNIQUE" if len(rc) == 1 else "EXACT_AMBIGUOUS") if rc else (
            "ROOT_ONLY_UNIQUE" if len(root_candidates) == 1 else
            "ROOT_ONLY_AMBIGUOUS" if root_candidates else "UNMATCHED")
        stats[matched] += 1
        stats["root_unique"] += len(root_candidates) == 1
        stats["root_ambiguous"] += len(root_candidates) > 1
        stats["root_hit"] += bool(root_candidates)
        exact_obj, root_obj = len(object_exact[name]), len(object_roots[root(name)])
        stats["object_exact_hit"] += exact_obj > 0
        stats["object_exact_ambiguous"] += exact_obj > 1
        stats["object_only_exact"] += exact_obj > 0 and not rc
        stats["object_root_hit"] += root_obj > 0
        stats["object_root_ambiguous"] += root_obj > 1
        stats["object_root_only"] += root_obj > 0 and not exact_obj
        if names_per_profile[name] > 1:
            stats["duplicate_order_linkage_ids"] += 1

        tc = {(addr, size) for addr, size in train[name]
              if size and (not source or debug[addr] == source)}
        if len(tc) == 1:
            taddr, tsize = next(iter(tc))
            train_known.append((taddr, taddr + tsize))
        else:
            taddr, tsize = 0, 0
            unresolved_size += 1

        evidence, label, release_size = "UNKNOWN", "", 0
        # The Validator's live map row binds a release ELF symbol to the exact ET_REL section.
        entry = validator[name]
        if matched == "EXACT_UNIQUE" and entry["match"] == "EXACT_UNIQUE" and names_per_profile[name] == 1 and tsize:
            raddr, rsize = next(iter(rc))
            maps = {d["map_row"] for d in entry["candidates"]
                    if d["executable"] and d["address"] == raddr and d["map_row"]}
            if len(maps) == 1 and rsize:
                section = sections[next(iter(maps))]
                obj, input_section = section.input.rsplit(":(", 1)
                input_section = input_section[:-1]
                if ((name, input_section) in object_index.get(obj, ()) and
                        debug[taddr] == Path(obj).with_suffix(".c").as_posix()):
                    # This is a derived same-TU association, not code equality or verified LTO lineage.
                    evidence, label, release_size = "DERIVED_SAME_TU", obj, rsize
                    train_bound.append((taddr, taddr + tsize))
                    rel_bound.append((raddr, raddr + rsize))
                    stats["same_tu"] += 1
        rows.append((source, name, matched, len(rc), len(root_candidates), exact_obj, root_obj, entry["match"],
                     evidence, tsize or "", release_size or "", label))

    fields = ("profile_source", "profile_linkage_name", "release_name_state", "exact_ranges",
              "root_ranges", "exact_object_definitions", "root_object_definitions", "validator_exact", "cross_build_association", "training_elf_bytes",
              "mapped_release_bytes", "release_object")
    with (work / "identity.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(fields)
        writer.writerows([value if value != "" else "UNKNOWN" for value in row] for row in rows)
    summary = {
        "order_profile_identities": len(order),
        "non_marker_identities": len(rows),
        "release_objects_hash_checked": len(locked),
        "classes": dict(stats),
        "known_instrumented_functions_n": len(rows) - unresolved_size,
        "unknown_instrumented_function_size_n": unresolved_size,
        "known_instrumented_bytes_union": union_size(train_known),
        "same_tu_instrumented_bytes_union": union_size(train_bound),
        "same_tu_release_bytes_union": union_size(rel_bound),
        "release_text_bytes": next(s.size for s in release_elf.sections if s.name == ".text"),
        "next_step": "Layout effect, BP membership and unresolved cross-build lineage remain UNKNOWN.",
    }
    (work / "identity-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
