#!/usr/bin/env python3
"""Aggregate bounded EHABI evidence without modifying earlier LWE audit."""
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter

HERE = Path(__file__).resolve().parent
PAIR_DIR = HERE.parent / "quickbuild_image_validation/matched_baseline_1247737"
LWE_DIR = Path("/home/linhao/lss/LLD_Image_Check/results/2026-12-03-safe-icf-ehabi-fold-audit")


def read(name):
    with (HERE / name).open(newline="") as stream:
        return list(csv.DictReader(stream))


def write(name, rows):
    with (HERE / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    selection = json.loads((HERE / "selection.json").read_text())
    coverage = read("elf-coverage.csv")
    structural = read("ehabi-structure.csv")
    mdnsd = read("mdnsd-ehabi-groups.csv")
    all_pairs = list(csv.DictReader((PAIR_DIR / "icf-elf-pairs.csv").open()))
    assert len(selection) == len(coverage) == len(structural) == 855
    assert len(mdnsd) == 6
    hash_ok = 0
    for r in selection:
        i = f"{r['index']:04d}.elf"
        for variant, expected in (("baseline", r["baseline_sha256"]),
                                  ("icf", r["candidate_sha256"])):
            path = HERE / "scratch" / variant / "elf" / i
            assert sha(path) == expected, (variant, r["path"])
            hash_ok += 1
    old = list(csv.DictReader((LWE_DIR / "icf-ehabi-survivors.csv").open()))
    assert len(old) == 35
    old_groups = list(csv.DictReader((LWE_DIR / "icf-ehabi-groups.csv").open()))
    lwe_symbols = {r["icf_address_hex"]: r for r in csv.DictReader(
        (PAIR_DIR / "icf-lwe-folded-symbol-groups.csv").open())}
    def symbol_size(group):
        return max(map(int, lwe_symbols[group["icf_address"]]["candidate_symbol_sizes"].split()))
    exceptional = []
    for r in old:
        exceptional.append({"component": "LWE common-impl", "group": r["icf_address"],
                            "classification": r["classification"], "baseline_kinds": r["baseline_kinds"],
                            "candidate_survivor": r["survivor"], "calls": int(r["bl_imm"]) + int(r["blx_reg"]),
                            "sample_symbols": r["symbols"][:250], "evidence": str(LWE_DIR / "icf-ehabi-survivors.csv")})
    write("exception-groups.csv", exceptional)
    same_text = []
    for r in structural:
        if int(r["delta_text"]) != 0:
            continue
        same_text.append({"path": r["path"], "package": r["package"],
                          "baseline_exidx_bytes": r["baseline_exidx_bytes"],
                          "icf_exidx_bytes": r["icf_exidx_bytes"],
                          "baseline_extab_bytes": r["baseline_extab_bytes"],
                          "icf_extab_bytes": r["icf_extab_bytes"],
                          "code_fold_status": "UNKNOWN"})
    write("same-text-metadata-changes.csv", same_text)
    summary = {
        "all_elf_pairs": len(all_pairs),
        "text_shrink_pairs": sum(int(r["delta_text"]) < 0 for r in all_pairs),
        "same_text_pairs": sum(int(r["delta_text"]) == 0 for r in all_pairs),
        "selected_changed_pairs": len(selection),
        "selected_text_shrink": sum(r["delta_text"] < 0 for r in selection),
        "selected_same_text_changed_hash": sum(r["delta_text"] == 0 for r in selection),
        "extracted_elf_hashes_verified": hash_ok,
        "baseline_structure": dict(Counter(r["baseline_status"] for r in structural)),
        "candidate_structure": dict(Counter(r["icf_status"] for r in structural)),
        "symbol_sources": dict(Counter(r["baseline_symbol_source"] for r in coverage)),
        "non_lwe_pairs_with_observed_new_shared_addresses": sum(int(r["new_shared_address_groups"]) > 0 for r in coverage if "common-impl" not in r["path"]),
        "non_lwe_observed_groups": len(mdnsd),
        "same_text_pairs_with_smaller_extab": sum(int(r["icf_extab_bytes"]) < int(r["baseline_extab_bytes"]) for r in same_text),
        "same_text_pairs_with_smaller_exidx": sum(int(r["icf_exidx_bytes"]) < int(r["baseline_exidx_bytes"]) for r in same_text),
        "lwe_old_audit_groups": 994,
        "lwe_old_audit_mixed_unwind_groups": len(old),
        "lwe_old_audit_classifications": dict(Counter(r["classification"] for r in old)),
        "lwe_mixed_signature_extra_code_proxy_bytes": sum(
            (int(r["distinct_unwind_signatures"]) - 1) * symbol_size(r)
            for r in old_groups if r["status"] == "DIFFERENT"),
        "lwe_skip_any_unwindable_fold_code_proxy_bytes": sum(
            (int(lwe_symbols[r["icf_address"]]["distinct_baseline_addresses"]) - 1) * symbol_size(r)
            for r in old_groups if "INLINE" in r["kinds"] or "EXTAB" in r["kinds"]),
        "total_observed_text_delta_bytes": sum(int(r["delta_text"]) for r in all_pairs if int(r["delta_text"]) < 0),
    }
    (HERE / "coverage-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    sources = [PAIR_DIR / "icf-elf-pairs.csv", PAIR_DIR / "icf-lwe-folded-symbol-groups.csv",
               LWE_DIR / "README.md", LWE_DIR / "icf-ehabi-groups.csv", LWE_DIR / "icf-ehabi-survivors.csv",
               HERE / "scratch/ICF.cpp", HERE / "scratch/SyntheticSections.cpp",
               HERE / "selection.json", HERE / "observed-fold-groups.csv",
               HERE / "elf-coverage.csv", HERE / "ehabi-structure.csv",
               HERE / "mdnsd-ehabi-groups.csv", HERE / "mdnsd-group-semantics.csv",
               HERE / "synthetic/runtime-results.json",
               HERE / "synthetic/none-nosig", HERE / "synthetic/safe-nosig",
               HERE / "REPORT.md", HERE / "synthetic/REPLAY.md",
               HERE / "proposed-lit/arm-icf-ehabi.s"]
    sources.extend(sorted((HERE / "evidence/lwe-existing").iterdir()))
    (HERE / "evidence-sha256.json").write_text(json.dumps({str(p): sha(p) for p in sources}, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
