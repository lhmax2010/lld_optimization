#!/usr/bin/env python3
"""Audit a paired E0 link using the retained Phase 3.1 and Validator v0 tools."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import subprocess
import sys


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("evidence", "work"):
        parser.add_argument("--" + name, required=True, type=Path)
    return parser.parse_args()


args = cli()
evidence, run = args.evidence.resolve(), args.work.resolve()
sys.path.insert(0, str(evidence))
import audit_pair as prior
import audit_arm as arm
from elf import ELF
from layout import footprint, pair_counts
from run_pair import read_json, sha256, write_json

audit = run / "audit"
audit.mkdir()
lookup = run / "retained"
(lookup / "links").mkdir(parents=True)
(lookup / "links/R-A1").symlink_to(evidence / "links/R-A1")
(lookup / "links/R-E0").symlink_to(run)
prior.AUDIT = arm.AUDIT = audit
prior.E = lookup
groups = ("R-A1", "R-E0")
for name in groups:
    (audit / name).mkdir()

lock = read_json(evidence / "g0/link-input-lock.json")
order = (run / "E0.order").read_text().splitlines()
startup = (run / "startup-symbols.txt").read_text().splitlines()
assert len(order) == len(set(order)) == 199 and len(startup) == len(set(startup)) == 158
wanted = set(order)
targets = {group: prior.result(group) for group in groups}

inputs = {entry["token"]: Path(entry["path"]) for entry in lock["objects"]}
definitions = defaultdict(list)
for label, path in inputs.items():
    obj = ELF(path)
    for sym in obj.symbols(wanted=wanted):
        if sym.type == 2 and sym.size and 0 < sym.section < len(obj.sections):
            sec = obj.sections[sym.section]
            if sec.flags & 4:
                definitions[sym.name].append((f"{label}:({sec.name})", obj.code_address(sym), sym.size))


def locator(target):
    elf, _, map_by_input = target
    found = {}
    for sym in elf.symbols(wanted=wanted):
        if sym.type != 2 or not sym.size or not 0 < sym.section < len(elf.sections):
            continue
        if elf.sections[sym.section].name != ".text":
            continue
        address = elf.code_address(sym)
        choices = [(row, size) for label, offset, size in definitions[sym.name]
                   for row in map_by_input[label] if row.output == ".text" and
                   row.address + offset == address and offset + size <= row.size and size == sym.size]
        assert len(choices) == 1 and sym.name not in found, (sym.name, choices)
        row, width = choices[0]
        found[sym.name] = row, address, width
    assert found.keys() == wanted
    return found


positions = {group: locator(targets[group]) for group in groups}
assert all(positions["R-A1"][name][0].input == positions["R-E0"][name][0].input
           and positions["R-A1"][name][2] == positions["R-E0"][name][2] for name in order)
prior.tsv(audit / "ranked-placement.tsv", [
    {"rank": rank, "name": name, "startup": int(name in startup),
     "input_section": positions["R-A1"][name][0].input,
     "size": positions["R-A1"][name][2],
     **{f"{group}_{k}": v for group in groups for k, v in
        (("row", positions[group][name][0].row), ("addr", hex(positions[group][name][1])))}}
    for rank, name in enumerate(order, 1)
])


def validator(group, found):
    dest = audit / group
    live = prior.read_run(group).resolve()
    raw = read_json(live / "ld.argv.json")
    rebound = raw[:]
    rebound[raw.index("-o") + 1] = str(live / "result.elf")
    idx = next(i for i, token in enumerate(raw) if token.startswith("--Map="))
    rebound[idx] = f"--Map={live / 'layout.map'}"
    argv = dest / "argv-output-binding.json"
    write_json(argv, rebound)
    isd = dest / "isd-receipt.json"
    write_json(isd, {"map_sha256": sha256(live / "layout.map"),
                     "provenance": prior.ISD_REF,
                     "isds": [{"map_row": row, "isd": "default-.text", "reference": prior.ISD_REF}
                              for row in sorted({item[0].row for item in found.values()})]})
    paths = {
        "argv": argv, "layout_evidence": isd, "elf": live / "result.elf", "map": live / "layout.map",
        "link_log": live / "ld.stderr.txt", "orderfile": run / "E0.order",
        "linker": Path(prior.WRAP[-1]), "linker_version": evidence / "g0/lld.version.txt",
        "linker_help": evidence / "g0/lld.help.txt",
    }
    manifest = dest / "validator-manifest.json"
    write_json(manifest, {
        "schema": 1, "link_id": f"FFmpeg-8.0.1-AFDO-{group}",
        "target": {"machine": 40, "build_id": targets[group][0].build_id},
        "argv_cwd": str(prior.CWD),
        "inputs": {role: prior.artifact(path) for role, path in paths.items()},
        "linker_profile": {"id": "ffmpeg-E0-lld", "semantics": "tizen-llvm-22.1.8-de305f2"},
    })
    for run_name in ("validator", "validator-repeat"):
        subprocess.run([sys.executable, "-B", str(prior.VALIDATOR / "validate.py"),
                        "--manifest", str(manifest), "--out", str(dest / run_name)], check=True)
    digests = {f.name: sha256(f) for f in (dest / "validator").iterdir()}
    assert all(sha256(dest / "validator-repeat" / name) == digest for name, digest in digests.items())
    report = read_json(dest / "validator/report.json")
    effective = {key: report[key] for key in
                 ("summary", "identity", "capability", "isd_compliance", "page_footprint")}
    return effective | {"repeated_output_sha256": digests}


layout = {}
for group, target in targets.items():
    elf, sections, _ = target
    at = positions[group]
    ranks = {}
    for rank, name in enumerate(order, 1):
        item = at[name][0]
        ranks.setdefault(item.row, rank)
    ordered = sorted((rank, sections[row].address) for row, rank in ranks.items())
    code_rows = sorted((s.address, s.row) for s in sections.values()
                       if s.output == ".text" and s.size and not s.input.startswith("<internal>"))
    functions = lambda names: footprint(elf, [(at[n][1], at[n][1] + at[n][2]) for n in names])
    sec_rows = {at[n][0].row: at[n][0] for n in startup}.values()
    layout[group] = {
        "orderable_names_exact_et_rel_map_elf": len(at),
        "unique_ranked_sections": len(ranks),
        "counterfactual": group == "R-A1",
        "same_default_isd_pair_counts": pair_counts(ordered),
        "first_ranked_prefix_count": next((idx for idx, (_, row) in enumerate(code_rows)
                                           if row not in ranks), len(code_rows)),
        "startup_functions": functions(startup),
        "startup_sections": prior.pages_for(elf, sec_rows),
        "all_ordered_functions": functions(order),
        "validator": validator(group, at),
    }
write_json(audit / "layout.json", layout)

edges = list(csv.DictReader((evidence / "audit/weighted-edges.tsv").open(), delimiter="\t"))
assert len(edges) == 87 and sum(int(edge["weight"]) for edge in edges) == 1306
weights = [int(e["weight"]) for e in edges]
graph_rows = []
for expected in edges:
    source, sink, weight = (expected[key] for key in ("caller_input", "callee_input", "weight"))
    row = {"caller_input": source, "callee_input": sink, "weight": int(weight)}
    for group, (_, _, by_input) in targets.items():
        f, t = prior.one_row(by_input, source), prior.one_row(by_input, sink)
        assert f.output == t.output == ".text"
        row.update({f"{group}_{key}": val for key, val in {
            "caller_va": f.address, "callee_va": t.address, "start_distance": abs(f.address-t.address),
            # Preserve the published 3.1 metric and report actual center-to-center separately.
            "midpoint_distance": abs(f.address + (f.size+1)//2-t.address),
            "both_centers_distance": abs((f.address*2+f.size)-(t.address*2+t.size))/2,
            "gap": max(0, t.address-f.address-f.size, f.address-t.address-t.size),
        }.items()})
    for key in ("caller_va", "callee_va", "start_distance", "midpoint_distance", "gap"):
        assert row[f"R-A1_{key}"] == int(expected[f"R-A1_{key}"])
    graph_rows.append(row)
prior.tsv(audit / "fixed-87-edges.tsv", graph_rows)
graph = {}
for group, (elf, _, by_input) in targets.items():
    stats = {f"weighted_{key}_mean": sum(row[f"{group}_{key}"] * row["weight"] for row in graph_rows)/sum(weights)
             for key in ("midpoint_distance", "both_centers_distance", "start_distance")}
    stats["adjacent_edges"] = sum(row[f"{group}_gap"] == 0 for row in graph_rows)
    for key, subset in (("original_hot_80pct", graph_rows[:12]), ("all", graph_rows)):
        labels = {edge[endpoint] for edge in subset for endpoint in ("caller_input", "callee_input")}
        stats[f"{key}_endpoint_pages"] = prior.pages_for(elf, [prior.one_row(by_input, l) for l in labels])
    graph[group] = stats
assert sum(weights[:12]) == 1060
write_json(audit / "fixed-graph.json", {"edges": 87, "weight": 1306,
             "source_sha256": sha256(evidence / "audit/weighted-edges.tsv"),
             "legacy_distance": "caller input section midpoint to callee section start",
             "top_CABAC": graph_rows[0], "groups": graph})

for member in read_json(evidence / "audit/archive-members.json"):
    item = member["member"]
    assert sha256(Path(item["path"])) == item["sha256"]
    inputs[member["label"]] = Path(item["path"])
size = {group: prior.size_metrics(group, result) for group, result in targets.items()}
branch = {}
for group in groups:
    try:
        branch[group] = arm.branch_receipts(group, targets[group], inputs)
    except (AssertionError, KeyError, IndexError) as failure:
        branch[group] = {"status": "UNKNOWN", "reason": f"{type(failure).__name__}: {failure}"}
abi = {key: prior.abi(key) for key in groups}
for group in groups:
    here = prior.read_run(group) / "result.elf"
    data = subprocess.check_output(["/usr/bin/readelf", "-Wl", here], text=True)
    (audit / group / "program-headers.txt").write_text(data)
    relocs = subprocess.check_output(["/usr/bin/readelf", "-Wr", here], text=True)
    abi[group]["relocations"] = dict(Counter(re.findall(r"\bR_ARM_\w+\b", relocs)))
    abi[group]["exec_layout_flags"] = [line.split()[0:1] + line.split()[6:]
        for line in data.splitlines() if line.lstrip().startswith(("LOAD ", "GNU_RELRO", "EXIDX"))]
abi_diff = [key for key in abi["R-A1"] if abi["R-A1"][key] != abi["R-E0"][key]]
write_json(audit / "abi-contract.json", {"difference_fields": abi_diff, "groups": abi})
tables, per_section = {}, {}
for group, target in targets.items():
    tables[group], per_section[group] = arm.unwind_rows(target)
    prior.tsv(audit / group / "exidx.tsv",
              [{"address": hex(addr), "descriptor": desc} for addr, desc in tables[group].items()])
assert per_section["R-A1"].keys() == per_section["R-E0"].keys()
mismatch = {key: {group: per_section[group][key] for group in groups}
            for key in per_section["R-A1"] if per_section["R-A1"][key] != per_section["R-E0"][key]}
write_json(audit / "size-unwind.json", {"sizes": size, "branch": branch, "unwind": {
    "entries": {group: len(tables[group]) for group in groups},
    "matched_sections": len(per_section["R-A1"]), "descriptor_diffs": mismatch,
}})
print(json.dumps({
    "abi_difference_fields": abi_diff, "unwind_descriptor_diffs": len(mismatch),
    "placement": {k: v["same_default_isd_pair_counts"] for k, v in layout.items()},
    "startup": {k: v["startup_functions"]["sizes"] for k, v in layout.items()},
}, indent=2))
