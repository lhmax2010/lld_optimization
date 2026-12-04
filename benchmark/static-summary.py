#!/usr/bin/env python3
"""Summarize measured static layout metrics from verified GBS RPM pairs."""
import argparse
import csv
import json
from pathlib import Path
import sys


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("comparison", type=Path, help="results/comparison.json from verify")
args = parser.parse_args()
data = json.loads(args.comparison.read_text())
writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
writer.writerow(("strategy", "variant", "matched", "observed", "known_training_bytes",
                 "selected_training_bytes", "pages_4096", "windows_65536", "text_bytes",
                 "elf_bytes", "rpm_bytes", "thunks", "thunk_bytes", "ehabi_entries"))
for strategy, case in sorted(data.items()):
    cov = case["coverage"]
    for variant, layout_variant in (("baseline", "baseline"), ("candidate", "ordered")):
        arm = case["arm"][variant]
        footprint = case["layout"]["ranked_virtual_pages"][layout_variant]
        writer.writerow((strategy, variant, cov["selected_identities"], cov["observed_identities"],
                         cov["known_training_union_bytes"], cov["selected_training_union_bytes"],
                         footprint["4096"], footprint["65536"], arm["text_bytes"], arm["elf_bytes"],
                         case["rpm_bytes"]["baseline" if variant == "baseline" else strategy],
                         arm["thunks"]["count"], arm["thunks"]["bytes"], arm["unwind"]["entries"]))
