#!/usr/bin/env python3
"""Count ThinLTO compiler-runtime import changes from saved paired ELF records.

This extends the earlier DT_NEEDED-only audit: an unchanged libgcc_s NEEDED entry
does not make newly imported versioned helpers ABI-neutral.
"""
import argparse
from collections import Counter
import json
from pathlib import Path


def flatten(side):
    if "elf" in side:
        return side["elf"]
    if "bytes" in side and "imported_symbols" in side:
        # Saved one-ELF records use arm-specific absolute extraction roots on
        # each side. Match the shipped filename, never the temporary root.
        return {Path(side.get("elf_path", "single-elf")).name: side}
    out = {}
    for rpm, value in side.items():
        if isinstance(value, dict) and "elf" in value:
            out.update({f"{rpm}|{path}": row for path, row in value["elf"].items()})
        elif isinstance(value, dict) and "imported_symbols" in value:
            out[rpm] = value
    return out


def groups(document, label):
    if "baseline" in document:
        yield label, flatten(document["baseline"]), flatten(document.get("candidate", document.get("thinlto", {})))
    else:
        for component, pair in document.items():
            if isinstance(pair, dict) and "baseline" in pair:
                yield component, flatten(pair["baseline"]), flatten(pair.get("candidate", pair.get("thinlto", {})))


def imported(row):
    return {symbol[0] for symbol in row.get("imported_symbols", [])
            if isinstance(symbol, list) and len(symbol) >= 5 and symbol[4] == "UND"}


def helper(name, archive_symbols):
    base = name.split("@", 1)[0]
    return "@GCC_" in name or base in archive_symbols


def audit_pair(label, before, after, archive_symbols):
    paths = sorted(before.keys() & after.keys())
    counts = Counter()
    removed_counts = Counter()
    affected = []
    text_affected = text_unaffected = 0
    needed_unchanged_affected = 0
    for path in paths:
        old, new = before[path], after[path]
        added = sorted(x for x in imported(new) - imported(old) if helper(x, archive_symbols))
        removed = sorted(x for x in imported(old) - imported(new) if helper(x, archive_symbols))
        delta = new.get("sections", {}).get(".text", 0) - old.get("sections", {}).get(".text", 0)
        if added or removed:
            counts.update(added)
            removed_counts.update(removed)
            needed_same = old.get("needed") == new.get("needed")
            needed_unchanged_affected += needed_same
            affected.append({"elf": path, "added": added, "removed": removed,
                             "needed_unchanged": needed_same, "text_delta_bytes": delta,
                             "classification": "RUNTIME_HELPER_IMPORT_CHANGED",
                             "promotion_gate": "CHANGED_REVIEW_REQUIRED"})
            text_affected += delta
        else:
            text_unaffected += delta
    return {"component": label, "paired_elf": len(paths), "unpaired_baseline": len(before.keys()-after.keys()),
            "unpaired_candidate": len(after.keys()-before.keys()), "affected_elf": len(affected),
            "affected_with_unchanged_needed": needed_unchanged_affected,
            "added_imports": sum(counts.values()), "removed_imports": sum(removed_counts.values()),
            "added_by_symbol": dict(sorted(counts.items())), "removed_by_symbol": dict(sorted(removed_counts.items())),
            "text_delta_affected_bytes": text_affected, "text_delta_unaffected_bytes": text_unaffected,
            "affected": affected}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pair", action="append", nargs=2, metavar=("LABEL", "JSON"), required=True)
    p.add_argument("--archive-symbols", type=Path, help="JSON array of defined libgcc.a global names")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    names = set(json.loads(args.archive_symbols.read_text())) if args.archive_symbols else set()
    results = []
    for label, path in args.pair:
        for component, old, new in groups(json.loads(Path(path).read_text()), label):
            results.append(audit_pair(component, old, new, names))
    args.output.write_text(json.dumps({"schema": "thinlto-runtime-helper-import-v2", "results": results}, indent=2) + "\n")
    print(json.dumps({x["component"]: [x["paired_elf"], x["affected_elf"], x["added_imports"]] for x in results}))


if __name__ == "__main__":
    main()
