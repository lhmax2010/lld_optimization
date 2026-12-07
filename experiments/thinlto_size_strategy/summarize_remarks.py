#!/usr/bin/env python3
"""Summarize linker ThinLTO inline remarks without publishing raw DWARF paths."""

import collections
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "thinlto_platform"


def definition_modules(index_dot):
    symbols = collections.defaultdict(set)
    pattern = re.compile(r'M(\d+)_\d+ \[.*?label="([^|]+)\|')
    with index_dot.open(errors="replace") as stream:
        for line in stream:
            if "definition" not in line or "label=" not in line:
                continue
            match = pattern.search(line)
            if match:
                symbols[match[2]].add(int(match[1]))
    return symbols


def summarize(directory, index_dot):
    counts = collections.Counter()
    callers = collections.Counter()
    cross_source_examples = []
    confirmed_cross_module = 0
    cross_module_examples = []
    modules = definition_modules(index_dot)
    files = sorted(directory.glob("inline.yaml.thin.*"))
    manifest = []
    for path in files:
        payload = path.read_bytes()
        manifest.append({"file": path.name, "bytes": len(payload),
                         "sha256": hashlib.sha256(payload).hexdigest()})
        text = payload.decode(errors="replace")
        for item in text.split("--- "):
            if not item.strip():
                continue
            first = item.splitlines()[0]
            name = re.search(r"^Name:\s+(\S+)", item, re.M)
            if not name:
                continue
            counts[first + "/" + name[1]] += 1
            if first != "!Passed" or name[1] != "Inlined":
                continue
            caller = re.search(r"^  - Caller:\s+(\S+)", item, re.M)
            callee = re.search(r"^  - Callee:\s+(\S+)", item, re.M)
            if caller:
                callers[caller[1]] += 1
            if caller and callee and modules[caller[1]] and modules[callee[1]] and not (modules[caller[1]] & modules[callee[1]]):
                confirmed_cross_module += 1
                if len(cross_module_examples) < 5:
                    cross_module_examples.append({"caller": caller[1], "callee": callee[1],
                                                  "caller_module_ids": sorted(modules[caller[1]]),
                                                  "callee_module_ids": sorted(modules[callee[1]])})
            sources = re.findall(r"File:\s*'([^']+)'", item)
            if len(set(sources)) >= 2 and len(cross_source_examples) < 5:
                cross_source_examples.append({"caller": caller[1] if caller else None,
                                              "callee": callee[1] if callee else None,
                                              "source_basenames": sorted({Path(s).name for s in sources})[:4]})
    return {"files": manifest, "remark_counts": dict(counts),
            "top_inline_callers": callers.most_common(20),
            "confirmed_cross_module_inline_events": confirmed_cross_module,
            "cross_module_examples": cross_module_examples,
            "different_source_file_examples": cross_source_examples,
            "caution": "Cross-module count requires disjoint summary definition module sets for caller/callee plus a Passed/Inlined remark. It is a conservative count, not all imported functions."}


def main():
    result = {"libphonenumber": summarize(
                  HERE / "diagnostic", OLD / "libphonenumber/thinlto/rpmbuild/OTHER/libphonenumber-diagnostic.index.dot"),
              "lwe_common": summarize(
                  HERE / "diagnostic-lwe", OLD / "lwe/thinlto/rpmbuild/OTHER/lwe-common-diagnostic.so.index.dot")}
    out = HERE / "raw/inline-remarks-summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(out)


if __name__ == "__main__":
    main()
