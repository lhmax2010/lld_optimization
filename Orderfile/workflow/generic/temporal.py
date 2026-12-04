"""Native LLVM Temporal input and existing generators. A process stays a trace."""
from pathlib import Path
import json
import re
import sys

from provenance import command, need, sha

HERE = Path(__file__).resolve().parent
HEADER = re.compile(r"^Temporal Profile Traces \(samples=(\d+) seen=(\d+)\):$", re.M)
RECORD = re.compile(r"^  Temporal Profile Trace (\d+) \(weight=(\d+) count=(\d+)\):\n((?:    [^\n]+\n)+)", re.M)


def traces_from_show(text):
    header = HEADER.search(text)
    need(header and int(header[1]) == int(header[2]) > 0, "Temporal traces absent or reservoir truncated")
    binary_ids = re.search(r"^Binary IDs:[ \t]*\n((?:[0-9a-f]+\n)+)", text, re.M)
    ids = binary_ids[1].splitlines() if binary_ids else []
    body, traces, offset = text[header.end():].lstrip("\n"), [], 0
    for block in RECORD.finditer(body):
        index, weight, count = map(int, block.groups()[:3])
        names = [name.strip() for name in block[4].splitlines()]
        need(index == len(traces) and block.start() == offset and weight > 0 and
             count == len(names) == len(set(names)), "incomplete or duplicate Temporal event")
        traces.append((weight, names))
        offset = block.end()
    need(len(traces) == int(header[1]) and not body[offset:].strip(), "incomplete Temporal stream")
    return ids, traces


def order_names(text):
    rows = text.splitlines()
    header = re.fullmatch(r"# Ordered (\d+) functions", rows[0]) if rows else None
    need(header, "unexpected llvm-profdata order header")
    prefix, names = None, []
    for row in rows[1:]:
        if not row or row.startswith("# Warning:"):
            continue
        if row.startswith("# "):
            need(not prefix, "ambiguous native source prefix")
            prefix = row[2:]
        else:
            need(not row.startswith("#") and not any(c.isspace() for c in row), "invalid native symbol")
            names.append(f"{prefix};{row}" if prefix else row)
            prefix = None
    need(not prefix and len(names) == int(header[1]), "native order incomplete")
    return names


def generate(tool, profile, traces, strategy, native, *, seed=None):
    if strategy == "llvm-bp":
        command([tool, "order", profile, "-o", native])
        ordered = order_names(native.read_text())
        info = {"method": strategy, "generator_id": "llvm-profdata-22.1.8-order",
                "tool_sha256": sha(tool)}
    else:
        from google_adapter import upstream_info
        need(strategy == "google" and all(w == 1 for w, _ in traces), "Google requires unit-weight traces")
        ordered = json.loads(command([sys.executable, "-B", HERE/"google_adapter.py"],
                                      input_text=json.dumps([seq for _, seq in traces]), seed=seed).stdout)
        native.write_text("\n".join(ordered) + "\n")
        info = {"method": strategy, **upstream_info()}
    need(len(ordered) == len(set(ordered)) and set(ordered) == {n for _, seq in traces for n in seq},
         "generator did not preserve the complete Training identity set")
    return ordered, info
