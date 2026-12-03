#!/usr/bin/env python3
"""Check the public strategy receipts and replay the frozen ranking."""
import csv
from pathlib import Path

from compare import CANDIDATES, recommend
from generate import check, ordered_names, read, sha

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT/"evidence"


def main():
    policy = read(ROOT/"policy.json")
    generation = read(EVIDENCE/"generation.json")
    names = set(ordered_names(ROOT.parent/"ffmpeg.order"))
    google = ROOT/"candidates/google.order"
    startup = ROOT/"candidates/startup-bp.order"
    first = ROOT/"candidates/startup-first.order"
    check(len(names) == 199 and set(ordered_names(google)) == names, "Google fixed identity scope")
    startup_names = set(ordered_names(startup))
    check(len(startup_names) == 158 and startup_names < names, "startup fixed identity scope")
    for path, field in ((google, "google_order_sha256"), (startup, "startup_order_sha256"),
                        (first, "startup_first_order_sha256")):
        check(sha(path) == generation[field], f"{path.name} hash mismatch")
    check(first.read_bytes() == (ROOT.parent/"ffmpeg.order").read_bytes(), "S2 stabilization regression")
    check(generation["real_counter_records_text_roundtrip_identical"] is True, "real record receipt")
    check(read(EVIDENCE/"candidate-freeze.json")["replayed_generation"] == "BYTE_IDENTICAL", "generation repeat")
    outcomes = read(EVIDENCE/"results.json")
    with (ROOT/"STRATEGY_COMPARISON.tsv").open() as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    check(len(rows) == len(outcomes) == 10, "scope diverged")
    numerics = set(policy["selectors"]["pareto"]) | {"explicit_ranks", *policy["selectors"]["balanced_startup_ceiling"]}
    for row in rows:
        group = row["case"]
        result = outcomes[group]
        check(row["ELF_sha256"] == result["ELF_Map"]["result.elf"] == result["qemu"]["loaded_dso_sha256"]
              and row["Map_sha256"] == result["ELF_Map"]["layout.map"] and row["I420_frames"] == "142",
              "layout and QEMU file identity mismatch")
        check(row["ABI"] == row["size_gate"] == "PASS" and row["unwind_sections"] == "4564"
              and row["range_only_thunks"] == "0", "correctness gate receipt changed")
        if group in CANDIDATES:
            a, b = result["links"]
            check(a["hashes"] == b["hashes"], "repeated link receipt mismatch")
            check(int(row["explicit_ranks"]) == result["validator"]["summary"]["M"], "Validator rank mismatch")
        for key in numerics:
            row[key] = float(row[key])
    for objective in policy["selectors"]["ranking"]:
        selection = recommend(rows, policy, objective)
        check(selection["recommended_orderfile_candidate"] == "H1"
              and selection["pareto_includes_controls"] == ["A2", "H1", "S1"], "selection replay diverged")
    check(sha(ROOT/"recommended.order") == read(EVIDENCE/"strategy-selection.json")["order_sha256"],
          "recommended artifact hash mismatch")
    with (EVIDENCE/"oracle-frames.tsv").open() as file:
        frames = list(csv.DictReader(file, delimiter="\t"))
    check(len(frames) == 1420 and all(r["expected_sha256"] == r["actual_sha256"] for r in frames),
          "archived QEMU frame mismatch")
    print("PASS: 3 generated lists, 10 linked layouts, 1,420 frame hashes, and 3 static policies")


if __name__ == "__main__":
    main()
