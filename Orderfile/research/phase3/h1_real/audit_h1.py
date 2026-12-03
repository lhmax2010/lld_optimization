#!/usr/bin/env python3
"""Compare R-H1 Map, ELF, graph, CRT and normalized ARM EHABI with E1 and the H1 model."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import subprocess
import sys

from run_h1 import PHASE3, write_json
from audit_rank_names import original_objects
from freeze_inputs import ELF, hash_file, parse_map, require
from simulate import DISTANCES, Fixture, Placement, distances, gate_results, read_tsv, write_tsv


def load_layout(path):
    elf = ELF(path / "result.elf")
    sections = parse_map((path / "layout.map").read_text())
    by_input = defaultdict(list)
    for row in sections.values():
        by_input[row.input].append(row)
    ordinary = sorted((r for r in sections.values() if r.output == ".text" and r.size
                       and not r.input.startswith("<internal>")), key=lambda r: r.address)
    text = next(s for s in elf.sections if s.name == ".text")
    return (elf, sections, by_input), ordinary, text


def run_readelf(file, *args):
    return subprocess.check_output(["/usr/bin/readelf", *args, file], text=True)


def abi_extra(file):
    relocs = run_readelf(file, "-Wr")
    layout = run_readelf(file, "-Wl")
    return {
        "relocations": dict(Counter(re.findall(r"\bR_ARM_\w+\b", relocs))),
        "segment_flags_align": [line.split()[0:1] + line.split()[6:] for line in layout.splitlines()
                                if line.lstrip().startswith(("LOAD ", "GNU_RELRO", "EXIDX"))],
    }


def crt_check(file, elf, config):
    pg = {s.name: s for s in elf.sections}
    required = {"_init", "_fini", "call_weak_fn", "deregister_tm_clones", "register_tm_clones",
                "frame_dummy", "__do_global_dtors_aux"}
    syms = {}
    for name in required:
        matching = elf.symbols(wanted={name})
        require(len(matching) == 1 and matching[0].type == 2, f"CRT identity mismatch: {name}")
        syms[name] = matching[0]
    dynamic = run_readelf(file, "-Wd")
    relocs = run_readelf(file, "-Wr")
    arrays = {}
    checks = {}
    for tag, name in (("INIT", "_init"), ("FINI", "_fini")):
        target = re.search(rf"\({tag}\)\s+(0x[0-9a-f]+)", dynamic)
        checks[f"DT_{tag}"] = target is not None and int(target[1], 16) == syms[name].value
    for tag, name in (("INIT", "frame_dummy"), ("FINI", "__do_global_dtors_aux")):
        section = pg[f".{tag.lower()}_array"]
        ptr = elf.unpack("I", section.offset)[0]
        dynamic_addr = re.search(rf"\({tag}_ARRAY\)\s+(0x[0-9a-f]+)", dynamic)
        dynamic_size = re.search(rf"\({tag}_ARRAYSZ\)\s+(\d+)", dynamic)
        rel = re.search(rf"^\s*{section.address:08x}\s+\S+\s+R_ARM_RELATIVE\b", relocs, re.M)
        checks[f"DT_{tag}_ARRAY"] = (dynamic_addr is not None and int(dynamic_addr[1], 16) == section.address
                                    and dynamic_size is not None and int(dynamic_size[1]) == section.size == 4
                                    and ptr == syms[name].value and rel is not None)
        arrays[tag] = {"VA": section.address, "bytes": section.size, "entry_value_with_thumb_bit": ptr,
                       "entry_symbol": name, "ARM_RELATIVE": rel is not None}

    wrap = config["tool_wrapper"].copy()
    wrap[-1] = str(Path(wrap[-1]).with_name("llvm-objdump"))
    code = subprocess.check_output([*wrap, "-d", "-j", ".init", "-j", ".fini", file], text=True)
    markers = {}
    for owner, target, stop, mnemonic in (
            ("_init", "call_weak_fn", None, "bl"),
            ("__do_global_dtors_aux", "deregister_tm_clones", "frame_dummy", "bl"),
            ("frame_dummy", "register_tm_clones", None, "b")):
        if owner == "_init":
            listing = code.split("Disassembly of section .fini:", 1)[0]
        else:
            start = elf.code_address(syms[owner])
            end = elf.code_address(syms[stop]) if stop else start + 4
            listing = subprocess.check_output([*wrap, "-d", f"--start-address={start}",
                                               f"--stop-address={end}", file], text=True)
        target_va = elf.code_address(syms[target])
        match = re.search(rf"\b{mnemonic}\s+0x{target_va:x}\s+<{target}>", listing)
        checks[f"{owner}_to_{target}"] = match is not None
        markers[f"{owner}_to_{target}"] = target_va
    return {"checks": checks, "arrays": arrays, "branch_targets": markers,
            "symbols": {name: {"VA": elf.code_address(sym), "size": sym.size, "thumb": bool(sym.value & 1)}
                        for name, sym in sorted(syms.items())}}


def comparisons(work, scored, by_case, sizes, errors, reverse_edges):
    rows = [("scope", "metric", "unit", "R-E1", "H1_model", "R-H1", "actual_minus_model")]

    def add(scope, name, unit, old, model, actual):
        difference = actual - model if isinstance(model, (int, float)) else "UNKNOWN"
        entries = [f"{x:.6f}" if isinstance(x, float) else x for x in (old, model, actual, difference)]
        rows.append((scope, name, unit, *entries))

    e1, model, h1 = by_case
    for tag, spec in h1["classes"].items():
        for index, name in enumerate(DISTANCES):
            add(tag, name, "B", e1["classes"][tag]["means_bytes"][index],
                model["classes"][tag]["means_bytes"][index], spec["means_bytes"][index])
    for name in h1["cabac"]:
        add("CABAC", name, "B", e1["cabac"][name], model["cabac"][name], h1["cabac"][name])
    for scope, pages in h1["pages"].items():
        for coord, count in pages.items():
            add(scope, f"pages_{coord}", "pages", e1["pages"][scope][coord], model["pages"][scope][coord], count)
    add(".text", "section_bytes", "B", e1["text_bytes"], model["text_bytes"], h1["text_bytes"])
    add(".text", "padding_bytes", "B", e1["padding_bytes"], model["padding_bytes"], h1["padding_bytes"])
    for name, unit in (("thunks", "count"), ("thunk_bytes", "B"), ("arm_exidx_entries", "count"),
                       ("arm_exidx_bytes", "B"), ("arm_extab_bytes", "B"), ("elf_bytes", "B"),
                       ("exec_segment_file_bytes", "B")):
        projected = sizes[0][name] if name == "thunk_bytes" else "UNKNOWN"
        add("ELF", name, unit, sizes[0][name], projected, sizes[1][name])
    for i, edge in enumerate(reverse_edges, 1):
        label = f"R-O_edge_{i}"
        add(label, "weight", "weight", edge["weight"], edge["weight"], edge["weight"])
        for name, metric in edge["metrics"].items():
            add(label, name, "B", metric["R-E1"], metric["H1_model"], metric["R-H1"])
    for label, passed in scored.items():
        rows.append(("gate", label, "bool", "REFERENCE", "FROZEN", str(passed).lower(), "N/A"))
    for label, result in errors.items():
        rows.append(("prediction_error", label, "count" if label.endswith("count") else "B",
                     "N/A", 0, result, result))
    write_tsv(work / "H1_REAL_LINK_COMPARISON.tsv", rows)


def summarize_size(target, text, branch, exidx, path):
    elf, sections, _ = target
    synthetic = [r for r in sections.values() if r.output == ".text" and r.input == "<internal>:(.text.thunk)"]
    return {
        "thunks": branch["verified_interworking_thunks"] + branch["known_range_only_thunks"],
        "thunk_bytes": sum(r.size for r in synthetic),
        "arm_exidx_entries": len(exidx),
        "arm_exidx_bytes": next(s.size for s in elf.sections if s.name == ".ARM.exidx"),
        "arm_extab_bytes": next(s.size for s in elf.sections if s.name == ".ARM.extab"),
        "elf_bytes": (path / "result.elf").stat().st_size,
        "elf_sha256": hash_file(path / "result.elf"), "build_id": elf.build_id,
        "exec_segment_file_bytes": elf.exec_segments[0][2],
        "text_base": text.address,
    }


def audit(retained, baseline, work):
    sys.path.insert(0, str(retained))
    import audit_pair as prior
    import audit_arm as arm

    old_path, new_path = baseline / "r1", work / "r1"
    locations = {"R-E1": old_path, "R-H1": new_path}
    prior.read_run = arm.read_run = locations.__getitem__
    prior.AUDIT = arm.AUDIT = work / "arm"
    for group in locations:
        (prior.AUDIT / group).mkdir(parents=True, exist_ok=True)
    study = PHASE3 / "evidence/3.3b"
    fixture = Fixture(study)
    predicted = tuple(int(r["H1_BOUNDARY"]) for r in read_tsv(study / "modeled-orders.tsv"))
    source, e1_rows, e1_text = load_layout(old_path)
    candidate, h1_rows, h1_text = load_layout(new_path)
    e1_parts = {r.input: (r.size, r.alignment) for r in e1_rows}
    ids = {r.input: i for i, r in enumerate(e1_rows)}
    require(len(e1_rows) == len(h1_rows) == len(ids) == len(fixture.sections), "section count or identity differs")
    require(e1_parts == {r.input: (r.size, r.alignment) for r in h1_rows}, "input sections changed")
    h1_order = tuple(ids[r.input] for r in h1_rows)
    actual = {ids[r.input]: (rank, r) for rank, r in enumerate(h1_rows)}
    model_placement = fixture.place(predicted, "R-E1")
    addresses = tuple(actual[i][1].address for i in range(len(ids)))
    from_e1 = [addresses[i] - e1_rows[i].address for i in range(len(ids))]
    errors = [address - target for address, target in zip(addresses, model_placement.addresses)]
    rank_error_count = sum(a != b for a, b in zip(h1_order, predicted))
    model_rank = {i: r for r, i in enumerate(predicted)}
    write_tsv(work / "placement.tsv", [
        ("section_id", "E1_va", "model_rank_zero_based", "model_va", "H1_rank_zero_based", "H1_va",
         "H1_minus_model_bytes", "H1_minus_E1_bytes"),
        *((i, e1_rows[i].address, model_rank[i], model_placement.addresses[i], actual[i][0], addresses[i], error,
           addresses[i] - e1_rows[i].address) for i, error in enumerate(errors)),
    ])
    def packed(target, code, text):
        synthetic = [r for r in target[1].values() if r.output == ".text" and r.size and r.input.startswith("<internal>")]
        pad = text.size - sum(r.size for r in code + synthetic)
        require(pad >= 0 and len(synthetic) == 1 and synthetic[0].input == "<internal>:(.text.thunk)",
                "synthetic regions differ from the modeled tail")
        va, _, size = target[0].exec_segments[0]
        require(len(target[0].exec_segments) == 1 and va <= text.address <= text.address + text.size <= va + size,
                "text does not map to the expected file-backed segment")
        return pad, synthetic[0].address

    old_pad, old_synth = packed(source, e1_rows, e1_text)
    new_pad, new_synth = packed(candidate, h1_rows, h1_text)
    fixture.meta["R-H1"] = {"exec_segment": candidate[0].exec_segments[0]}
    m0 = fixture.metrics(Placement(tuple(r.address for r in e1_rows), old_pad, old_synth, e1_text.size), "R-E1",
                         retain_edge_rows=True)
    model = fixture.metrics(model_placement, "R-E1", retain_edge_rows=True)
    m1 = fixture.metrics(Placement(addresses, new_pad, new_synth, h1_text.size), "R-H1", retain_edge_rows=True)
    scores = gate_results(m1, m0, fixture.freeze["acceptance"])
    scores.update({
        "full_4564_order": rank_error_count == 0,
        "exact_199_prefix_addresses": addresses[:199] == tuple(r.address for r in e1_rows[:199]),
        "text_no_growth": h1_text.size <= e1_text.size,
    })
    directions = read_tsv(PHASE3 / "evidence/3.2b2b/fixed-87-edges.tsv")
    ro = []
    for i, edge in enumerate(fixture.edges):
        if edge.direction == "R-O":
            ro.append({
                "source": directions[i]["caller_input"], "target": directions[i]["callee_input"],
                "weight": edge.weight, "metrics": {
                    kind: {variant: stats["edge_values_x2_centers"][i][j] / (2 if j == 2 else 1)
                           for variant, stats in (("R-E1", m0), ("H1_model", model), ("R-H1", m1))}
                    for j, kind in enumerate(DISTANCES)
                },
            })
    require(len(ro) == 3, "R-to-O edge count changed")

    frozen_ranks = read_tsv(study / "explicit.tsv")
    selected_names = (work / "H1.order").read_text().splitlines()
    elf = candidate[0]
    definitions = defaultdict(list)
    for sym in elf.symbols(wanted=set(selected_names)):
        if sym.section > 0:
            definitions[sym.name].append(sym)
    name_errors = []
    crt_ranks = {}
    for rank, (identity, name) in enumerate(zip(predicted[:231], selected_names), 1):
        found = definitions[name]
        offset = int(frozen_ranks[rank - 1]["offset"]) if rank <= 199 else 0
        if len(found) != 1 or found[0].type != 2 or elf.code_address(found[0]) != addresses[identity] + offset:
            name_errors.append(rank)
        if name in ("call_weak_fn", "deregister_tm_clones") and len(found) == 1:
            crt_ranks[name] = {"order_rank_one_based": rank, "section_id": identity, "size": found[0].size,
                               "actual_rank_one_based": actual[identity][0] + 1}
    scores["231_exact_names_in_order"] = len(selected_names) == 231 and not name_errors
    scores["zero_size_CRT_ranks"] = len(crt_ranks) == 2 and all(row["size"] == 0 and
        row["order_rank_one_based"] == row["actual_rank_one_based"] for row in crt_ranks.values())

    source_proof = original_objects(retained)
    all_inputs = {label: path for label, (path, expected) in source_proof.items() if hash_file(path) == expected}
    require(len(all_inputs) == len(source_proof), "original ARM relocation inputs changed")
    config = prior.read_json(retained / "g0/experiment.json")
    targets = {"R-E1": source, "R-H1": candidate}
    crt, arm_data, coverage, exidx_counts, abi, sizes = {}, {}, {}, {}, {}, []
    for group, path in locations.items():
        target = targets[group]
        crt[group] = crt_check(path / "result.elf", target[0], config)
        tail = next(row for row in target[1].values()
                    if row.output == ".text" and row.input == "<internal>:(.text.thunk)")
        linked_elf = target[0]
        tail_symbols = [(sym.name, linked_elf.code_address(sym), sym.size, bool(sym.value & 1))
                        for sym in linked_elf.symbols() if sym.type == 2
                        and tail.address <= linked_elf.code_address(sym) < tail.address + tail.size]
        require(sum(row[2] for row in tail_symbols) == tail.size, "unaccounted thunk bytes")
        write_tsv(prior.AUDIT / group / "thunks.tsv",
                  [("name", "address", "size", "thumb"), *sorted(tail_symbols, key=lambda row: row[1])])
        arm_data[group] = arm.branch_receipts(group, target, all_inputs)
        exidx, coverage[group] = arm.unwind_rows(target)
        exidx_counts[group] = len(exidx)
        abi[group] = {**prior.abi(group), **abi_extra(path / "result.elf")}
        sizes.append(summarize_size(target, e1_text if group == "R-E1" else h1_text,
                                    arm_data[group], exidx, path))
    unwind_bad = sum(coverage["R-E1"].get(k) != coverage["R-H1"].get(k)
                     for k in coverage["R-E1"].keys() | coverage["R-H1"].keys())
    abi_diff = [k for k in abi["R-E1"] if abi["R-E1"][k] != abi["R-H1"][k]]
    scores.update({
        "thunk_no_growth": sizes[1]["thunks"] <= sizes[0]["thunks"]
            and sizes[1]["thunk_bytes"] <= sizes[0]["thunk_bytes"],
        "no_new_range_thunk": arm_data["R-H1"]["known_range_only_thunks"] == 0,
        "equivalent_EHABI": unwind_bad == 0 and len(coverage["R-H1"]) == 4564,
        "ABI_contract_equal": not abi_diff,
        "CRT_static_chain": all(all(data["checks"].values()) for data in crt.values()),
    })

    prediction = {
        "wrong_rank_count": rank_error_count, "wrong_address_count": sum(v != 0 for v in errors),
        "max_abs_address_error": max(abs(x) for x in errors),
        "text_base_error": h1_text.address - fixture.meta["R-E1"]["text_base"],
        "padding_error": new_pad - model_placement.padding,
        "text_size_error": h1_text.size - model_placement.text_size,
        "synthetic_tail_start_error": new_synth - model_placement.synthetic_address,
        "max_abs_per_edge_distance_error": max(abs(b - a) / (2 if j == 2 else 1)
            for first, second in zip(model["edge_values_x2_centers"], m1["edge_values_x2_centers"])
            for j, (a, b) in enumerate(zip(first, second))),
        "max_abs_page_count": max(abs(m1["pages"][k][p] - m)
            for k, pages in model["pages"].items() for p, m in pages.items()),
    }
    status = "PASS" if all(scores.values()) else "FAIL"
    write_json(work / "static.json", {
        "status": status, "gates": scores, "prediction_error": prediction, "CRT_ranks": crt_ranks,
        "CRT_static": crt, "size": dict(zip(locations, sizes)), "thunk_attribution": arm_data,
        "unwind": {"exidx_entries": exidx_counts, "compared_sections": len(coverage["R-H1"]),
                   "mismatched_sections": unwind_bad},
        "ABI_difference_fields": abi_diff,
        "sections_moved_relative_to_E1": sum(x != 0 for x in from_e1),
        "maximum_address_movement_from_E1_bytes": max(abs(x) for x in from_e1),
        "R_to_O_edges": ro,
        "metrics": dict(zip(("R-E1", "H1_model", "R-H1"), (m0, model, m1))),
    })
    comparisons(work, scores, (m0, model, m1), sizes, prediction, ro)
    print(f"R-H1 static gates {status}; wrong modeled ranks {rank_error_count}/4564, "
          f"wrong VAs {prediction['wrong_address_count']}/4564, EHABI mismatch {unwind_bad}", flush=True)
    require(status == "PASS", "H1 did not meet frozen gates; stop")

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("retained", "baseline", "work"):
        cli.add_argument("--" + key, required=True, type=Path)
    args = cli.parse_args()
    audit(args.retained.resolve(), args.baseline.resolve(), args.work.resolve())


if __name__ == "__main__":
    main()
