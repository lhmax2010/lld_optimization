#!/usr/bin/env python3
"""Compare logged Clang driver commands after removing the sole ThinLTO switch."""

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PATTERN = re.compile(r"^(?:/usr/bin/)?armv7l-tizen-linux-gnueabi-clang(?:\+\+)?\s")


def commands(path):
    selected = []
    for line in path.read_text(errors="replace").splitlines():
        if PATTERN.match(line) and (" -c " in line or " -o " in line):
            selected.append(line)
    return selected


def main(package):
    p = HERE / package
    a = commands(p / "baseline/build.log")
    b = commands(p / "thinlto/build.log")
    def normalize(line):
        return " ".join(line.replace("-flto=thin", "").split())
    differences = [{"index": i, "baseline": x[:500], "thinlto": y[:500]}
                   for i, (x, y) in enumerate(zip(a, b)) if normalize(x) != normalize(y)]
    result = {"package": package, "baseline_commands": len(a), "thinlto_commands": len(b),
              "candidate_lines_with_thinlto": sum("-flto=thin" in line for line in b),
              "baseline_lines_with_thinlto": sum("-flto=thin" in line for line in a),
              "all_commands_equal_after_removing_thinlto": len(a) == len(b) and not differences,
              "other_differences_sample": differences[:8]}
    (p / "analysis/command-audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1])
