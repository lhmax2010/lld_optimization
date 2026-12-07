#!/usr/bin/env python3
"""Compare named .symtab FUNC sizes in existing unstripped build outputs."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "raw/function-diffs.json"
FILES = {
    "libphonenumber": "libphonenumber/libphonenumber.so.7.0",
    "lwe_common": "lightweight-web-engine-1.5.11/out_tizen/build_29810086/unified_common/release/lib/liblightweight-web-engine.common-impl.so",
}


def inspect(path):
    data = path.read_bytes()
    result = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    text = subprocess.run(["readelf", "-sW", str(path)], check=True,
                          capture_output=True, text=True).stdout
    symbols = {}
    in_symtab = False
    for line in text.splitlines():
        if line.startswith("Symbol table '"):
            in_symtab = "'.symtab'" in line
        if not in_symtab:
            continue
        fields = line.split(maxsplit=7)
        if len(fields) < 8 or fields[3] != "FUNC" or fields[6] in ("UND", "ABS"):
            continue
        name = fields[7].split("@@", 1)[0]
        if not name or name.startswith(".L"):
            continue
        try:
            size = int(fields[2])
        except ValueError:
            continue
        symbols[name] = max(symbols.get(name, 0), size)
    result["defined_named_func_count"] = len(symbols)
    result["defined_named_func_size_sum"] = sum(symbols.values())
    return result, symbols


def main():
    outputs = {}
    for name, rel in FILES.items():
        package = "lwe" if name.startswith("lwe") else name
        base = ROOT / "experiments/thinlto_platform" / package
        left_meta, left = inspect(base / "baseline/rpmbuild/BUILD" / rel)
        right_meta, right = inspect(base / "thinlto/rpmbuild/BUILD" / rel)
        shared = left.keys() & right.keys()
        deltas = [(right[n] - left[n], n, left[n], right[n]) for n in shared]
        outputs[name] = {
            "baseline": left_meta, "thinlto": right_meta,
            "shared_named_funcs": len(shared),
            "removed_named_funcs": len(left.keys() - right.keys()),
            "added_named_funcs": len(right.keys() - left.keys()),
            "shared_positive_size_delta_sum": sum(d for d, *_ in deltas if d > 0),
            "shared_negative_size_delta_sum": sum(d for d, *_ in deltas if d < 0),
            "top_growth": sorted(deltas, reverse=True)[:20],
            "top_shrink": sorted(deltas)[:20],
            "note": "Symbol size sums can double count aliases and do not equal .text. A changed size alone does not prove inlining."
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(outputs, indent=2, sort_keys=True) + "\n")
    print(OUT)


if __name__ == "__main__":
    main()
