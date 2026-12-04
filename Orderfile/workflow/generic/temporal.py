"""Native LLVM Temporal input and existing generators. A process stays a trace."""
from pathlib import Path
import re
import sys

from provenance import artifact, command, digest, need, sha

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


def profile_inputs(root, data):
    encoding = data["format"]
    need(data["collector"] == "LLVM_TEMPORAL_RUNTIME" and encoding in ("profraw", "profdata"),
         "expected genuine LLVM Temporal profile inputs")
    inputs, used_paths, runs = [], set(), set()
    need(data["inputs"] and (encoding != "profdata" or len(data["inputs"]) == 1),
         "expected ordered raw inputs or one indexed profile")
    for item in data["inputs"]:
        path = artifact(root, item["artifact"])
        need(path.suffix == "." + encoding and path.resolve() not in used_paths, "wrong profile format or repeated path")
        used_paths.add(path.resolve())
        origins = item["traces"]
        need(origins and (encoding != "profraw" or len(origins) == 1), "profraw needs one process origin")
        for origin in origins:
            run = origin["run"]
            need(all(isinstance(origin[k], str) and origin[k] for k in ("run", "scenario", "process"))
                 and run not in runs, "missing or duplicated profile run identity")
            runs.add(run)
        inputs.append((path, item["artifact"]["sha256"], origins))
    return inputs


def read_temporal(tool, target_id, inputs, encoding, scratch):
    observed, sources, paths = [], [], []
    for path, expected_sha, refs in inputs:
        ids, traces = traces_from_show(command([tool, "show", "--binary-ids", "--temporal-profile-traces", path]).stdout)
        need(ids == [target_id], "Profile Build ID does not match the training DSO")
        need(len(traces) == len(refs), "Profile trace count differs from its independent origins")
        paths.append(path)
        observed.extend(traces)
        sources.extend({**origin, "artifact_sha256": expected_sha, "weight": weight, "length": len(names)}
                       for origin, (weight, names) in zip(refs, traces, strict=True))
    profile, options = paths[0], []
    if encoding == "profraw":
        profile = scratch/"merged.profdata"
        options = ["--num-threads=1", f"--temporal-profile-trace-reservoir-size={len(observed)}",
                   f"--temporal-profile-max-trace-length={max(len(names) for _, names in observed)}"]
        command([tool, "merge", *options, *paths, "-o", profile])
        need(traces_from_show(command([tool, "show", "--binary-ids", "--temporal-profile-traces", profile]).stdout)
             == ([target_id], observed), "native merge changed process boundaries, weights, order or Build ID")
    return profile, observed, {"format": encoding, "traces": sources, "merge_options": options,
                               "profile_sha256": sha(profile), "trace_sequence_sha256": digest(observed)}


def generate(tool, profile, traces, strategy, native):
    if strategy == "llvm-bp":
        command([tool, "order", profile, "-o", native])
        ordered = order_names(native.read_text())
        info = {"method": strategy, "tool_sha256": sha(tool)}
    else:
        need(strategy == "google" and all(w == 1 for w, _ in traces), "Google requires unit-weight traces")
        vendor = HERE.parent/"vendor/chromium"
        sys.path.insert(0, str(vendor))
        from cluster import Clustering
        ordered = Clustering.ClusteredSymbolLists([seq for _, seq in traces], None)
        native.write_text("\n".join(ordered) + "\n")
        info = {"method": strategy, "size_map": None, "cluster_sha256": sha(vendor/"cluster.py"),
                "license_sha256": sha(vendor/"LICENSE")}
    need(len(ordered) == len(set(ordered)) and set(ordered) == {n for _, seq in traces for n in seq},
         "generator did not preserve the complete Training identity set")
    return ordered, info
