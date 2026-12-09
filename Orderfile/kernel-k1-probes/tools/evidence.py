"""Read-only K1-A revalidation, EHABI analysis and allowlisted summaries."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from support import PACKAGE, need, read, verify_tree
from validate import BCD, arm_elf, artifact, compare_matrix, decode_ehabi, inspect_kernel

ARMS = ("A0", "A1", "AB", "BA")
SCOPES = ("KERNEL_STATIC", "EHABI_A0_A1", "MODULE_LD_R", "KERNEL_TEMPORAL_COMPILE_ABI")


def compare_fixed_inputs(results, key):
    values = [results[arm][key] for arm in ARMS[1:]]
    known = {value for value in values if value is not None}
    need(len(known) <= 1, f"A1/AB/BA {key} differ")
    return "MATCH" if all(values) else "NOT_PROVIDED"


def validate_matrix(directories, strict):
    results = {arm: inspect_kernel(directories[arm], arm, strict_receipts=strict) for arm in ARMS}
    for arm in ARMS[1:]:
        candidate = results[arm]
        need(results["A1"]["initcalls"] == candidate["initcalls"], "A1/AB/BA initcall order changed")
        types = lambda row: {key: (value["kind"], value["flags"]) for key, value in row["protected"].items()}
        need(types(results["A1"]) == types(candidate), "A1/AB/BA special section types or flags changed")
    if strict:
        compare_matrix(results)
    fixed_inputs = {key.removesuffix("_sha256"): compare_fixed_inputs(results, key)
                    for key in ("bcd_sha256", "script_sha256", "config_sha256")}
    public = {"scope": "KERNEL_STATIC", "closure": "VERIFIED_RECEIPTS" if strict else "NOT_REVERIFIED",
              "fixed_inputs": fixed_inputs, "runtime": "NOT_EXECUTED", "performance": "NOT_MEASURED",
              "arms": {arm: {"order": row["order"], "bytes": row["bytes"], "ehabi": row["ehabi"]["entries"],
                             "thunks": len(row["thunks"]), "thunk_bytes": sum(x["size"] for x in row["thunks"])}
                       for arm, row in results.items()}}
    return {"status": "PASS" if strict else "PASS_ARTIFACT_CHECKS", "public": public, "details": results}


def own_exact_starts(entries, symbols):
    """Only use names with a unique definition and a unique sized function at that address."""
    names = Counter(name for name, address, size in symbols)
    by_address = defaultdict(list)
    for name, address, size in symbols:
        by_address[address].append((name, size))
    owned = {}
    for entry in entries:
        occupants = by_address[entry["address"]]
        if len(occupants) == 1 and names[occupants[0][0]] == 1:
            owned[occupants[0]] = entry
    return owned


def input_exidx(directory):
    path = artifact(directory, ("bcd.o", "lib/bcd.o"), required=False)
    if path is None:
        return None
    image = arm_elf(path, 1)
    try:
        result = []
        for index, section in enumerate(image.sections):
            if section.kind != 0x70000001 or not section.size:
                continue
            need(section.size % 8 == 0 and section.link < len(image.sections), "invalid BCD EXIDX input")
            relocs = []
            for reloc in image.sections:
                if reloc.kind == 9 and reloc.info == index:
                    need(reloc.entry_size == 8 and reloc.size % 8 == 0, "invalid ARM REL records")
                    for step in range(0, reloc.size, 8):
                        at, info = image.unpack("II", reloc.offset + step)
                        relocs.append({"offset": at, "type": info & 0xff, "symbol_index": info >> 8})
            result.append({"index": index, "section": section.name, "linked_text": image.sections[section.link].name,
                           "words_before_relocation": [image.unpack("II", section.offset + step)
                                                       for step in range(0, section.size, 8)],
                           "relocations": relocs})
        return result
    finally:
        image.data.close()


def table(directory):
    image = arm_elf(directory / "vmlinux", 2)
    try:
        rows = decode_ehabi(image)
        all_symbols = image.symbols()
        need(all_symbols is not None, "EHABI comparison requires the full ELF symbol table")
        symbols = [(f.name, image.code_address(f), f.size) for f in all_symbols
                   if f.type == 2 and f.section > 0 and f.name and f.size > 0]
        return rows, symbols, own_exact_starts(rows, symbols), image.build_id
    finally:
        image.data.close()


def covering_entry(rows, starts, start, size):
    idx = bisect_right(starts, start) - 1
    if 0 <= idx < len(rows) - 1 and start + size <= starts[idx + 1]:
        return rows[idx]
    return None


def merge_like_rows(removed, new_symbols, new_rows):
    addresses = defaultdict(list)
    by_address = Counter(address for _, address, _ in new_symbols)
    for name, address, size in new_symbols:
        addresses[name].append((address, size))
    starts = [entry["address"] for entry in new_rows]
    witnesses = []
    for (name, size), old in sorted(removed.items()):
        positions = addresses[name]
        if len(positions) != 1 or positions[0][1] != size or by_address[positions[0][0]] != 1:
            continue
        start, _ = positions[0]
        effective = covering_entry(new_rows, starts, start, size)
        if effective and effective["address"] < start and old["kind"] != "EXTAB" and old["word"] == effective["word"]:
            witnesses.append({"function": name, "a0_entry": old, "a1_function_start": start, "a1_effective": effective})
    return witnesses


def compare_ehabi(a0, a1):
    old, old_symbols, old_exact, a0_id = table(a0)
    new, new_symbols, new_exact, a1_id = table(a1)
    removed = {identity: old_exact[identity] for identity in old_exact.keys() - new_exact.keys()}
    added = {identity: new_exact[identity] for identity in new_exact.keys() - old_exact.keys()}
    witnesses = merge_like_rows(removed, new_symbols, new)
    public = {"scope": "EHABI_A0_A1", "a0_entries": len(old), "a1_entries": len(new),
              "entry_delta": len(new) - len(old), "a0_exact_function_starts": len(old_exact),
              "a1_exact_function_starts": len(new_exact), "merge_like_count": len(witnesses), "cause": "UNKNOWN"}
    bcd = {}
    for arm, directory, rows, symbols in (("A0", a0, old, old_symbols), ("A1", a1, new, new_symbols)):
        starts = [entry["address"] for entry in rows]
        ends = []
        for name in BCD:
            matches = [(address, size) for symbol, address, size in symbols if symbol == name]
            if len(matches) == 1:
                address, size = matches[0]
                index = bisect_right(starts, address) - 1
                ends.append({"name": name, "start": address, "size": size,
                             "covering": covering_entry(rows, starts, address, size),
                             "neighbors": rows[max(0, index - 1):max(0, index + 3)]})
        link = directory / "links/link-vmlinux.json"
        switches = ("--merge-exidx-entries", "--no-merge-exidx-entries")
        observed = [arg for arg in read(link)["argv"] if arg in switches] if link.is_file() else None
        bcd[arm] = {"input_exidx": input_exidx(directory), "output": ends, "sentinel": rows[-1],
                    "observed_merge_options": observed}
    return {"status": "ANALYZED", "public": public,
            "details": {"build_ids": {"A0": a0_id, "A1": a1_id}, "bcd": bcd, "merge_like": witnesses,
                        "a0_only_exact_starts": [{"symbol": name, "size": size, **entry}
                                                 for (name, size), entry in sorted(removed.items())],
                        "a1_only_exact_starts": [{"symbol": name, "size": size, **entry}
                                                 for (name, size), entry in sorted(added.items())]}}


def number(value, *, signed=False, nullable=False):
    if value is None and nullable:
        return None
    need(type(value) is int and (signed or value >= 0), "invalid summary count")
    return value


def summarize(receipt):
    public = receipt["public"]
    scope = public["scope"]
    need(scope in SCOPES, "unsupported receipt scope")
    if scope == "KERNEL_STATIC":
        need(receipt["status"] in ("PASS", "PASS_ARTIFACT_CHECKS") and
             public["closure"] in ("VERIFIED_RECEIPTS", "NOT_REVERIFIED") and set(public["arms"]) == set(ARMS),
             "invalid matrix receipt")
        rows = {}
        for arm in ARMS:
            row = public["arms"][arm]
            need(len(row["order"]) == 2 and set(row["order"]) == set(BCD), "unexpected BCD identity")
            rows[arm] = {"order": row["order"],
                         "bytes": {key: number(row["bytes"][key], nullable=key in ("Image", "zImage"))
                                   for key in (".text", "vmlinux", "Image", "zImage")},
                         **{key: number(row[key]) for key in ("ehabi", "thunks", "thunk_bytes")}}
        return {"scope": scope, "status": receipt["status"], "arms": rows, "closure": public["closure"],
                "runtime": "NOT_EXECUTED", "performance": "NOT_MEASURED"}
    if scope == "EHABI_A0_A1":
        need(receipt["status"] == "ANALYZED", "invalid EHABI receipt")
        return {"scope": scope, "status": "ANALYZED", "cause": "UNKNOWN",
                **{key: number(public[key], signed=key == "entry_delta") for key in
                   ("a0_entries", "a1_entries", "entry_delta", "a0_exact_function_starts",
                    "a1_exact_function_starts", "merge_like_count")}}
    status = receipt["status"]
    need(status in ("PASS", "PASS_ARTIFACT_CHECKS"), "probe has no successful validation receipt")
    provenance = receipt.get("provenance", {})
    limits = {}
    if status == "PASS_ARTIFACT_CHECKS":
        need(provenance.get("status") == "INCOMPLETE" and provenance.get("source_reverification") == "UNAVAILABLE" and
             provenance.get("original_gbs_config") in ("VERIFIED", "NOT_REVERIFIED"), "invalid artifact-only provenance")
        limits = {"provenance": "INCOMPLETE", "source_reverification": "UNAVAILABLE",
                  "original_gbs_config": provenance["original_gbs_config"]}
    else:
        need(provenance.get("status") != "INCOMPLETE", "incomplete provenance cannot publish a full PASS")
    if scope == "MODULE_LD_R":
        need(public["same_binary"] is True and public["arms"] == 3, "invalid module receipt")
        return {"scope": scope, "status": status, "same_binary": True, "arms": 3,
                "runtime_validation": "NOT_EXECUTED", **limits}
    need(public["runtime"] == "NOT_LINKED" and public["profraw"] == "NOT_COLLECTED", "invalid temporal receipt")
    return {"scope": scope, "status": status, "runtime": "NOT_LINKED", "profraw": "NOT_COLLECTED", **limits}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    validate = commands.add_parser("validate", help="read an existing K1-A matrix")
    for arm in ARMS:
        validate.add_argument("--" + arm.lower(), type=Path, required=True)
    validate.add_argument("--strict-receipts", action="store_true", help="also require K1 per-pass closure receipts")
    ehabi = commands.add_parser("ehabi", help="compare existing A0 and A1 EHABI")
    for arm in ARMS[:2]:
        ehabi.add_argument("--" + arm.lower(), type=Path, required=True)
    summary = commands.add_parser("summary", help="print a path-free summary")
    summary.add_argument("--input", type=Path, required=True, help="private JSON receipt or published probe result directory")
    args = parser.parse_args()
    verify_tree(PACKAGE, PACKAGE / "SHA256SUMS", omit={"SHA256SUMS"})
    if args.mode == "validate":
        result = validate_matrix({arm: getattr(args, arm.lower()) for arm in ARMS}, args.strict_receipts)
    elif args.mode == "ehabi":
        result = compare_ehabi(args.a0, args.a1)
    else:
        file = args.input
        if file.is_dir():
            verify_tree(file, file / "SHA256SUMS", omit={"SHA256SUMS"})
            file = file / "VALIDATION.json"
        result = summarize(read(file))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, RuntimeError) as error:
        sys.exit(f"K1 evidence: {error}")
