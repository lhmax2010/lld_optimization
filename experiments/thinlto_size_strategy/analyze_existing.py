#!/usr/bin/env python3
"""Bounded, read-only analysis of the existing ThinLTO package evidence."""

import collections
import csv
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "experiments/thinlto_platform"
OUT = Path(__file__).resolve().parent / "raw" / "existing-evidence.json"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def compile_flags(package):
    log = OLD / package / "thinlto/build.log"
    seen = collections.Counter()
    examples = {}
    for number, line in enumerate(log.open(errors="replace"), 1):
        if "clang" not in line or " -c " not in line or "-flto=thin" not in line:
            continue
        if package == "lwe":
            continue  # Ninja logs do not contain its individual cc1 commands.
        flags = re.findall(r"(?<!\S)-O(?:[0-3sz]|fast)(?!\S)", line)
        if flags:
            seen[flags[-1]] += 1
            examples.setdefault(flags[-1], number)
    result = {"build_log_sha256": digest(log), "logged_compile_commands": dict(seen),
              "example_line": examples}
    if package == "lwe":
        commands = OLD / "lwe/thinlto/ninja-common-starfish.shared_library.commands.txt"
        main = collections.Counter()
        for line in commands.open(errors="replace"):
            if " -c " not in line or "starfish_object_library" not in line:
                continue
            flags = re.findall(r"(?<!\S)-O(?:[0-3sz]|fast)(?!\S)", line)
            if flags:
                main[flags[-1]] += 1
        result["main_engine_ninja_commands"] = dict(main)
        result["main_engine_ninja_commands_sha256"] = digest(commands)
    return result


def graph(path):
    modules = 0
    counts = collections.Counter()
    edge = re.compile(r"M(\d+)_\d+ -> M(\d+)_\d+")
    with path.open(errors="replace") as stream:
        for line in stream:
            if line.lstrip().startswith("// Module:"):
                modules += 1
            match = edge.search(line)
            if match:
                key = ("cross_module_" if match[1] != match[2] else "same_module_")
                key += "call" if "// call" in line else "ref"
                counts[key] += 1
    return {"sha256": digest(path), "modules": modules, "summary_edges": dict(counts),
            "note": "Summary graph edges show possible calls/references, not actual imports or inlining."}


def lost_exports(package, elf_match, resolution):
    diff = OLD / package / "analysis/export-diff.csv"
    with diff.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    lost = {r["name"] for r in rows if r["direction"] == "removed" and elf_match in r["elf"]}
    bindings = collections.Counter(r["binding"] for r in rows if r["direction"] == "removed" and elf_match in r["elf"])
    flags = collections.defaultdict(set)
    with resolution.open(errors="replace") as stream:
        for line in stream:
            if line.startswith("-r="):
                fields = line[3:].rstrip("\n").split(",", 2)
                if len(fields) == 3 and fields[1] in lost:
                    flags[fields[1]].add(fields[2])
    return {"export_diff_sha256": digest(diff), "resolution_sha256": digest(resolution),
            "lost_symbols": len(lost), "binding": dict(bindings),
            "lost_with_resolution": len(flags),
            "lost_with_visible_to_regular_obj_flag_x": sum(any("x" in f for f in fs) for fs in flags.values()),
            "lost_without_visible_to_regular_obj_flag_x": sum(not any("x" in f for f in fs) for fs in flags.values()),
            "unmatched_lost_symbols": len(lost - flags.keys())}


def main():
    result = {"nsjail": {"compile": compile_flags("nsjail")},
              "libphonenumber": {"compile": compile_flags("libphonenumber")},
              "lwe": {"compile": compile_flags("lwe")}}
    for package, names in {
        "libphonenumber": ["libphonenumber-diagnostic", "libgeocoding-diagnostic"],
        "lwe": ["lwe-common-diagnostic.so", "lwe-tv-diagnostic.so"],
    }.items():
        result[package]["graphs"] = {}
        for name in names:
            path = OLD / package / "thinlto/rpmbuild/OTHER" / (name + ".index.dot")
            result[package]["graphs"][name] = graph(path)
    result["libphonenumber"]["main_exports"] = lost_exports(
        "libphonenumber", "usr/lib/libphonenumber.so.7.0",
        OLD / "libphonenumber/thinlto/rpmbuild/OTHER/libphonenumber-diagnostic.resolution.txt")
    for profile in ("common", "tv"):
        result["lwe"][profile + "_impl_exports"] = lost_exports(
            "lwe", f"liblightweight-web-engine.{profile}-impl.so",
            OLD / f"lwe/thinlto/rpmbuild/OTHER/lwe-{profile}-diagnostic.so.resolution.txt")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(OUT)


if __name__ == "__main__":
    main()
