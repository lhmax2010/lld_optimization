#!/usr/bin/env python3
"""Targeted static ICF/EHABI checks against the separately relinked LLD."""
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
ROOT = HERE.parents[2]
TOOL = ROOT / "experiments/ehabi_icf_fix/build/bin"
LLD = RAW / "corrected/ld.lld"
results = {}


def link(name, obj, level):
    out = RAW / (name + "." + level + ".corrected.so")
    args = [str(LLD), "-shared", "--icf=" + level, "--no-merge-exidx-entries",
            "--print-icf-sections", str(obj), "-o", str(out)]
    proc = subprocess.run(args, capture_output=True, text=True)
    return proc, out


for level in ("safe", "all"):
    proc, out = link("descriptors", ROOT / "experiments/ehabi_icf_fix/test-output/arm.o", level)
    folds = proc.stdout + proc.stderr
    unwind = subprocess.run([str(TOOL / "llvm-readelf"), "--unwind", str(out)],
                            capture_output=True, text=True) if proc.returncode == 0 else None
    results["descriptors_" + level] = {
        "link_exit": proc.returncode,
        "equal_cantunwind_fold": "(.text.cant_b)" in folds,
        "equal_inline_fold": "(.text.inline_b)" in folds,
        "different_unwind_kept": "(.text.different)" not in folds,
        "extab_kept": "(.text.extab_b)" not in folds,
        "unwind_parse_exit": unwind.returncode if unwind else None,
        "unwind_names_present": all("FunctionName: " + n in unwind.stdout for n in
                                    ("cant_a", "inline_a", "different", "extab_a", "extab_b")) if unwind else False,
    }
    (RAW / ("descriptors-" + level + "-fold.log")).write_text(folds)
    if unwind:
        (RAW / ("descriptors-" + level + "-unwind.txt")).write_text(unwind.stdout + unwind.stderr)

for level in ("safe", "all"):
    proc, out = link("start_offset", RAW / "exidx-start-offset.o", level)
    folds = proc.stdout + proc.stderr
    unwind = subprocess.run([str(TOOL / "llvm-readelf"), "--unwind", str(out)],
                            capture_output=True, text=True) if proc.returncode == 0 else None
    results["start_offset_" + level] = {
        "link_exit": proc.returncode,
        "no_fold": "removing identical section" not in folds,
        "unwind_parse_exit": unwind.returncode if unwind else None,
        "unwind_entries": unwind.stdout.count("FunctionAddress:") if unwind else None,
    }
    (RAW / ("start-offset-" + level + "-fold.log")).write_text(folds)
    if unwind:
        (RAW / ("start-offset-" + level + "-unwind.txt")).write_text(unwind.stdout + unwind.stderr)

proc, out = link("x86", ROOT / "experiments/ehabi_icf_fix/test-output/x86.o", "safe")
results["x86_safe"] = {"link_exit": proc.returncode,
                       "unchanged_non_arm_fold": "(.text.second)" in proc.stdout + proc.stderr}
(RAW / "x86-fold.log").write_text(proc.stdout + proc.stderr)
(HERE / "targeted-results.json").write_text(json.dumps(results, indent=2) + "\n")
print(json.dumps(results, indent=2))
