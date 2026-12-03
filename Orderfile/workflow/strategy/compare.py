#!/usr/bin/env python3
"""Compare new Orderfiles on the frozen FFmpeg Release and measure one held-out trace."""
import argparse
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys

from generate import first_frame, generate, name_of, parse_trace, show, source_key
from release import (ARCHIVE, ELF, Fixture, UTIL_SHA, abi_extra, audit, check, codec_path, context,
                     link, load_layout, oracle, ordered_names, original_objects, rank_evidence,
                     read, sha, verify_frozen_layout, write_json, write_tsv)
from simulate import PAGE_SIZES, footprint

HERE = Path(__file__).resolve().parent
WORKFLOW = HERE.parent
POLICY = HERE/"policy.json"
ORACLE = ARCHIVE/"3.2b2b/oracle"
CONTROLS = {"A1": "baseline", "A2": "cdsort_control", "E0": "orderfile", "E1": "orderfile_cdsort"}
CANDIDATES = {"G0": ("G", False), "G1": ("G", True), "S0": ("S", False), "S1": ("S", True),
              "S2": ("S2", True)}
STATIC_ORDERFILE = "static-recommended.order"


def holdout(args, policy, work, base_elf, rows, inputs):
    """Collect a new CABAC phase trace from the unchanged v0.1 Temporal DSO."""
    root = work/"holdout"
    root.mkdir()
    spec = read(ORACLE/"oracle-results.json")["groups"]["R-E1"]["cases"][policy["holdout_sample"]]
    sample = args.held_out/policy["holdout_sample"]
    check(sha(sample) == spec["input_sha256"], "changed independent CABAC stream")
    source = ORACLE/"decode_release.c"
    check(sha(source) == policy["harness_source_sha256"], "changed oracle C source")
    source_text = source.read_text()
    declarations = "\n".join(f"void {marker}(void);" for marker in
                             ("av_poc_phase_open", "av_poc_phase_first_frame",
                              "av_poc_phase_flush", "av_poc_phase_end"))
    edits = {
        "static void check(": declarations + "\n\nstatic void check(",
        "    while ((rc = avcodec_receive_frame(decoder, frame)) >= 0) {":
            "    while ((rc = avcodec_receive_frame(decoder, frame)) >= 0) {\n"
            "        if (*frames == 0) av_poc_phase_first_frame();",
        "    const AVCodec *codec = avcodec_find_decoder": "    av_poc_phase_open();\n    const AVCodec *codec = avcodec_find_decoder",
        "    AVPacket packet = {0};\n    check(av_parser_parse2": "    av_poc_phase_flush();\n    AVPacket packet = {0};\n    check(av_parser_parse2",
        "    av_free(data);\n    return 0;": "    av_free(data);\n    av_poc_phase_end();\n    return 0;",
    }
    for old, new in edits.items():
        check(source_text.count(old) == 1, f"oracle harness edit changed: {old.strip()}")
        source_text = source_text.replace(old, new)
    harness_source, harness = root/"holdout.c", root/"decode_holdout"
    harness_source.write_text(source_text)
    build = args.v01/"build"
    codec = build/"libavcodec/libavcodec.so.62"
    libraries = f"{build/'libavcodec'}:{build/'libavutil'}"
    cc = ARCHIVE/"3.2b1/bin/cc"
    tools = read(WORKFLOW/"llvm/evidence/g0.json")["tool_hashes"]
    check(sha(codec) == policy["training_DSO_sha256"] and sha(cc) == tools["cc"], "changed holdout harness inputs")
    compiler = [cc, "-O2", f"-I{build/'src'}", f"-I{build}", harness_source, f"-L{build/'libavcodec'}", f"-L{build/'libavutil'}",
                f"-Wl,-rpath-link,{libraries}", "-Wl,--build-id=sha1", "-lavcodec", "-lavutil", "-ldl", "-o", harness]
    with (root/"build.log").open("xb") as log:
        subprocess.run(compiler, cwd=root, env=os.environ | {"TEMPORAL_SDK": str(args.sdk), "TMPDIR": str(root)},
                       stdout=log, stderr=log, check=True, timeout=policy["max_holdout_compile_seconds"])

    qemu = ["qemu-arm-static", "-cpu", "cortex-a15", "-L", args.sdk/"sysroot"]
    attempts, traces = [], []
    build_id = ELF(codec).build_id
    for i in range(1, policy["holdout_runs"] + 1):
        raw, decoded, report = (root/f"cabac{i}.{ext}" for ext in ("profraw", "yuv", "trace"))
        stdout = subprocess.check_output([*qemu, harness, sample, decoded, "1", *map(str, spec["dimensions"]),
                                          str(spec["stream_video_delay"])], text=True, timeout=45,
                                         env=os.environ | {"QEMU_SET_ENV": f"LD_LIBRARY_PATH={libraries},LLVM_PROFILE_FILE={raw}"})
        (root/f"cabac{i}.stdout").write_text(stdout)
        check(stdout.splitlines() == [f"libavcodec={codec}", f"frames={spec['frames']} requested_threads=1 active_thread_type=0"]
              and sha(decoded) == spec["raw_i420_sha256"], "wrong loaded training DSO or CABAC output")
        show(args.sdk, raw, report)
        seqs, seen = parse_trace(report)
        check(len(seqs) == seen == 1 and build_id in report.read_text(), "holdout trace Build ID or boundary mismatch")
        traces.append(seqs[0])
        attempts.append({"raw_sha256": sha(raw), "trace_sha256": sha(report), "I420_sha256": sha(decoded)})
    check(all(t == traces[0] for t in traces) and all(a == attempts[0] for a in attempts),
          "inconsistent repeated holdout collection")
    early = set(first_frame(traces[0]))
    observed = [item for item in traces[0] if not item.startswith("av_poc_phase_")]
    bindings = rank_evidence(inputs, base_elf, rows, {name_of(item) for item in observed})
    selected = {"startup": {}, "full": {}}
    entries = [("profile_identity", "first_frame_prefix", "match_reason")]
    for item in observed:
        name = name_of(item)
        matches = bindings[name]
        if len(matches) != 1:
            reason = "NO_EXACT_RELEASE_DEFINITION" if not matches else "AMBIGUOUS_RELEASE_BINDING"
        else:
            obj = matches[0][0].split(":(", 1)[0]
            source, sep, _ = item.partition(";")
            reason = "MATCH" if not sep or Path(source_key(source)).with_suffix(".o").as_posix() == obj else "TU_MISMATCH"
        if reason == "MATCH":
            check(name not in selected["full"], "duplicated holdout linkage name")
            selected["full"][name] = matches[0]
            if item in early:
                selected["startup"][name] = matches[0]
        entries.append((item, int(item in early), reason))
    write_tsv(work/"holdout-identity.tsv", entries)
    write_json(work/"holdout.json", {"sample": sample.name, "input_sha256": sha(sample), "frames": spec["frames"],
               "temporal_dso_build_id": build_id, "harness_sha256": sha(harness), "runs": attempts,
               "used_for_generation": False, "counts": {"full_observed": len(observed),
               "full_exact": len(selected["full"]), "startup_observed": sum(item in early for item in observed),
               "startup_exact": len(selected["startup"])}})
    return selected


def heldout_pages(target, rows, bindings):
    by_label = {row.input: row for row in rows}
    elf, _, _ = target
    start, file_offset, _ = elf.exec_segments[0]
    result = {}
    for phase, names in bindings.items():
        spans = [(by_label[label].address + off, by_label[label].address + off + width)
                 for label, off, width in names.values()]
        file = [(a - start + file_offset, b - start + file_offset) for a, b in spans]
        result[phase] = {f"{size}_{axis}": footprint(data, size) for size in PAGE_SIZES
                         for axis, data in (("va", spans), ("file", file))}
    return result


def clean_output_slots(argv, work):
    stage = work/"link-stage"
    stage.mkdir(exist_ok=True)
    result = argv.copy()
    slots = [stage/s for s in ("result.elf", "layout.map", "link.d")]
    result[result.index("-o") + 1] = str(slots[0])
    for option, slot in zip(("--Map=", "--dependency-file="), slots[1:], strict=True):
        index = next(i for i, arg in enumerate(result) if arg.startswith(option))
        result[index] = f"{option}{slot}"
    return result, slots


def recommend(rows, policy, objective):
    criteria = policy["selectors"]["ranking"][objective]
    admitted = [row for row in rows if row["size_gate"] == "PASS"]
    pareto_fields = policy["selectors"]["pareto"]
    front = []
    for row in admitted:
        values = tuple(row[k] for k in pareto_fields)
        if not any(tuple(r[k] for k in pareto_fields) != values
                   and all(r[k] <= row[k] for k in pareto_fields) for r in admitted):
            front.append(row["case"])
    eligible = [r for r in admitted if r["explicit_ranks"]]
    if objective == "balanced":
        limits = policy["selectors"]["balanced_startup_ceiling"]
        eligible = [r for r in eligible if all(r[k] <= limit for k, limit in limits.items())]
    ranked = sorted(eligible, key=lambda r: (*(r[k] for k in criteria), r["case"]))
    check(bool(ranked), "no admissible Orderfile")
    return {"objective": objective, "criteria": criteria, "pareto_includes_controls": front,
            "pareto_axes": pareto_fields, "holdout_used_for_selection": False,
            "orderfile_candidates_in_objective_order": [r["case"] for r in ranked],
            "static_orderfile_candidate": ranked[0]["case"], "orderfile": STATIC_ORDERFILE,
            "selection_scope": "FROZEN_FFMPEG_STATIC_LAYOUT", "board_validated": False,
            "runtime_performance": "UNKNOWN",
            "board_candidate": {"case": "E1", "orderfile": "ffmpeg.order", "cdsort": "cdsort",
                                "board_validated": True, "runtime_performance": "SOFTWARE_ONLY_MEASURED",
                                "order_sha256": sha(WORKFLOW/"ffmpeg.order")},
            "board_disposition": {"G1": "INSUFFICIENT_EVIDENCE_TO_REPLACE_E1", "S1": "REJECTED_HOLDOUT_REGRESSION"},
            "H1_graph_evaluation": "SAME_FIXED_GRAPH_USED_FOR_OPTIMIZATION_AND_EVALUATION"}


def row_for(name, metrics, size, held, contract, receipt, oracle_data, policy, size_base):
    def pages(registry, prefix):
        return {f"{prefix}_{key}{kind}": registry[f"{page}_{kind}"]
                for page, key in ((4096, "4K_"), (65536, "64K_")) for kind in ("va", "file")}
    limits = policy["selectors"]["optimization_gate"]
    guard = (metrics["text_bytes"] <= size_base["text"] + limits["max_text_delta_vs_A1"]
             and size["thunks"] <= size_base["thunks"] + limits["max_thunk_count_delta_vs_A1"]
             and size["thunk_bytes"] <= size_base["thunk_bytes"] + limits["max_thunk_bytes_delta_vs_A1"])
    distances = metrics["classes"]["all"]["means_bytes"]
    return {"case": name, "release": "NEW" if name in CANDIDATES else "FROZEN",
            "cdsort": "on" if contract["cdsort_on"] else "off", "explicit_ranks": contract["applied_ranks"],
            **pages(metrics["pages"]["startup"], "startup"), **pages(held["startup"], "holdout"),
            **pages(held["full"], "holdout_full"), **pages(metrics["pages"]["hot80"], "hot80"),
            "weighted_start_B": round(distances[0], 6), "weighted_midpoint_B": round(distances[1], 6),
            "weighted_both_centers_B": round(distances[2], 6), "CABAC_midpoint_B": metrics["cabac"]["midpoint"],
            "text_B": metrics["text_bytes"], "padding_B": metrics["padding_bytes"],
            "thunks": size["thunks"], "thunk_B": size["thunk_bytes"], "range_only_thunks": contract["range_only_thunks"],
            "ELF_B": size["elf_bytes"], "unwind_sections": contract["unwind_equal_sections"],
            "ABI": "PASS" if contract["abi_equal"] else "FAIL", "I420_frames": oracle_data["total_frames"],
            "size_gate": "PASS" if guard else "FAIL", "ELF_sha256": receipt["result.elf"],
            "Map_sha256": receipt["layout.map"], "Build_ID": size["build_id"]}


def compare(args):
    policy = read(POLICY)
    work = args.out
    check(any(p.name == "Orderfile" for p in work.parents), "run outputs must be inside Orderfile/")
    work.mkdir(mode=0o700)
    cfg, files, e1_argv, order_idx, e1_order, _ = context(args.retained, args.e1)
    a1 = args.retained/"links/R-A1/r1"
    baseline = read(a1/"ld.argv.json")
    a2 = args.retained/"links/R-A2/r1"
    check(e1_argv[:order_idx] + e1_argv[order_idx + 1:] == read(a2/"ld.argv.json"), "E1 not comparable to A2")
    check(baseline == ["--call-graph-profile-sort=none" if i == "--call-graph-profile-sort=cdsort" else i
                      for i in read(a2/"ld.argv.json")], "A1/A2 differ beyond CDSort")
    fixture = Fixture(ARCHIVE/"3.3b")
    expectation = policy["scope"]
    check(len(fixture.sections) == expectation["sections"] and len(fixture.functions) == expectation["full_order"]
          and sum(fn[1] for fn in fixture.functions) == expectation["startup_functions"]
          and len(fixture.edges) == expectation["edges"] and sum(e.weight for e in fixture.edges) == expectation["edge_weight"],
          "changed evaluation denominators")
    tools = read(WORKFLOW/"llvm/evidence/g0.json")["tool_hashes"]
    for name, tool in (("clang-22", args.sdk/"sysroot/usr/bin/clang-22"), ("ld.lld", args.sdk/"sysroot/usr/bin/ld.lld"),
                       ("llvm-profdata", args.sdk/"sysroot/usr/bin/llvm-profdata"),
                       ("libclang_rt.profile-arm.a", args.sdk/"resource/lib/linux/libclang_rt.profile-arm.a"),
                       ("qemu-arm-static", Path(shutil.which("qemu-arm-static")))):
        check(sha(tool) == tools[name], f"tool changed: {name}")
    util = Path(cfg["cwd"])/"libavutil/libavutil.so.60"
    check(sha(util) == UTIL_SHA, "frozen Release libavutil changed")

    prior_receipts = read(ARCHIVE/"3.2b2b/repeatability.json")
    historical = read(WORKFLOW/"llvm/evidence/release-results.json")
    sources = {name: args.v01/"release"/role/"r1" for name, role in CONTROLS.items()}
    sources.update({"A2": a2, "H1": args.h1/"r1"})
    hashes = {name: prior_receipts[f"R-{name}"][0]["hashes"] for name in CONTROLS}
    h1_proof = read(ARCHIVE/"3.3c/repeatability.json")
    hashes["H1"] = h1_proof["runs"][0]["hashes"]
    for name, dest in sources.items():
        verify_frozen_layout(name, {f: sha(dest/f) for f in ("result.elf", "layout.map")}, hashes[name])
    verify_frozen_layout("original-A1", {f: sha(a1/f) for f in ("result.elf", "layout.map")}, hashes["A1"])
    check(sha(e1_order) == sha(WORKFLOW/"ffmpeg.order"), "v0.1 and E1 orders differ")

    written = generate(args.sdk, args.v01, policy, work)
    second = work/"generation-repeat"
    second.mkdir()
    repeat = generate(args.sdk, args.v01, policy, second)
    check(all(sha(path) == sha(repeat[key]) for key, path in written.items())
          and sha(work/"generation.json") == sha(second/"generation.json"), "generator replay changed bytes")
    write_json(work/"candidate-freeze.json", {"policy_sha256": sha(POLICY), "selector_policy": policy["selectors"],
               "order_sha256": {name: sha(order) for name, order in written.items()},
               "replayed_generation": "BYTE_IDENTICAL", "holdout_available_to_generator_or_selection": False})
    original, a1_rows, _ = load_layout(a1)
    _, e1_rows, _ = load_layout(args.e1/"r1")
    inputs = original_objects(args.retained)
    holdout_inputs = holdout(args, policy, work, original[0], a1_rows, inputs)
    bindings = rank_evidence(inputs, original[0], a1_rows, set(ordered_names(e1_order)))
    check(all(len(items) == 1 for items in bindings.values()) and len(bindings) == expectation["full_order"],
          "original exact Release definitions no longer unique")
    if list(CANDIDATES) != policy["new_candidates"] or len(CANDIDATES) * 2 > policy["max_candidate_links"]:
        raise ValueError("candidate link budget exceeded")
    write_json(work/"g0.json", {"status": "PASS", "policy_sha256": sha(POLICY), "scope": expectation,
               "input_lock_sha256": sha(args.retained/"g0/link-input-lock.json"), "locked_input_files": len(files),
               "release_lld_sha256": sha(Path(cfg["tool_wrapper"][-1])), "limits": cfg["limits"],
               "tool_hashes": tools, "ffmpeg_source_commit": policy["ffmpeg_source_commit"],
               "training_compile_recipe_sha256": read(WORKFLOW/"llvm/evidence/g0.json")["compile_recipe_sha256"],
               "training_rebuild_receipt_sha256": sha(ARCHIVE/"3.2b1r/rebuild-receipt.json"),
               "reference_E1_argv_sha256": prior_receipts["R-E1"][0]["raw_argv_sha256"],
               "baseline_ELF_Map_sha256": {name: {f: rec[f] for f in ("result.elf", "layout.map")}
                                           for name, rec in hashes.items()},
               "orders_sha256": {key: sha(path) for key, path in written.items()},
               "holdout_population_sha256": sha(work/"holdout-identity.tsv"), "new_link_limit": policy["max_candidate_links"],
               "heldout_generation_input": False, "board_in_this_runner": False})
    print("G0 PASS: verified inputs, generated ranks, fixed startup/graph, and independent holdout", flush=True)

    sys.path.insert(0, str(args.retained))
    import audit_arm as arm
    import audit_pair as prior
    prior.AUDIT = work
    (work/"original-A1").mkdir()
    prior.read_run = lambda _: a1
    _, unwind = arm.unwind_rows(original)
    reference = (e1_rows, unwind, {**prior.abi("original-A1"), **abi_extra(a1/"result.elf")})
    src = {name: path for name, (path, _) in inputs.items()}
    base_metrics, base_size = historical["baseline"]["metrics"], historical["baseline"]["size"]
    size_base = {"text": base_metrics["text_bytes"], "thunks": base_size["thunks"], "thunk_bytes": base_size["thunk_bytes"]}
    results, receipts = [], {}
    frame_rows = [("case", "sample", "frame", "I420_B", "expected_sha256", "actual_sha256")]
    for name in (*CONTROLS, "H1", *CANDIDATES):
        lane = work/name
        lane.mkdir()
        if name in CANDIDATES:
            variant, cdsort = CANDIDATES[name]
            order = written[variant]
            argv, slots = clean_output_slots(baseline, work)
            if cdsort:
                argv[argv.index("--call-graph-profile-sort=none")] = "--call-graph-profile-sort=cdsort"
            argv.append(f"--symbol-ordering-file={order}")
            links = [link(cfg, files, a1, argv, slots, lane/f"r{i}", order) for i in (1, 2)]
            check(links[0]["hashes"] == links[1]["hashes"], f"{name}: fixed-output repeatability failed")
            dest = lane/"r1"
            ranked = {symbol: bindings[symbol][0] for symbol in ordered_names(order)}
            contract = audit(name, dest, args.retained, cfg, argv, order, ranked, reference, fixture, src, prior, arm)
            cdsort_value = "cdsort" if cdsort else "none"
            check(contract["validator"]["cdsort_configuration"]["value"] == cdsort_value,
                  f"{name}: link and Validator CDSort mismatch")
            contract["cdsort_on"] = cdsort
            metrics, size = contract["metrics"], contract["size"]
            hashes[name] = links[0]["hashes"]
        else:
            dest = sources[name]
            links = []
            if name == "H1":
                h1 = read(ARCHIVE/"3.3c/static.json")
                check(h1["status"] == h1_proof["status"] == "PASS", "H1 evidence not accepted")
                metrics, size = (h1[key]["R-H1"] for key in ("metrics", "size"))
                contract = {"cdsort_on": True, "applied_ranks": 231, "abi_equal": not h1["ABI_difference_fields"],
                            "range_only_thunks": h1["thunk_attribution"]["R-H1"]["known_range_only_thunks"],
                            "unwind_equal_sections": h1["unwind"]["compared_sections"]}
            else:
                contract = historical[CONTROLS[name]]
                metrics, size = contract["metrics"], contract["size"]
        target, rows, _ = load_layout(dest)
        check(len(rows) == expectation["sections"] and
              {(r.input, r.size, r.alignment) for r in rows} == {(r.input, r.size, r.alignment) for r in a1_rows},
              f"{name}: non-equivalent Release section scope")
        held = heldout_pages(target, rows, holdout_inputs)
        codec = codec_path(lane, name, (dest/"result.elf").resolve())
        oracle(Path(cfg["sysroot"]), util, args.harness, args.v01/"collection", args.held_out, codec, lane)
        qemu = read(lane/"qemu-oracle.json")
        check(qemu["loaded_dso_sha256"] == hashes[name]["result.elf"] and contract["abi_equal"]
              and contract["unwind_equal_sections"] == expectation["sections"] and contract["range_only_thunks"] == 0,
              f"{name}: ABI, oracle identity or unwind failure")
        with (lane/"oracle-frames.tsv").open() as f:
            frame_rows.extend((name, *r) for r in list(csv.reader(f, delimiter="\t"))[1:])
        results.append(row_for(name, metrics, size, held, contract, hashes[name], qemu, policy, size_base))
        receipts[name] = {"ELF_Map": {f: hashes[name][f] for f in ("result.elf", "layout.map")},
                          "metrics": metrics, "size": size, "links": links, "validator": contract.get("validator"),
                          "qemu": qemu}
        print(f"{name}: ABI/Unwind PASS; {qemu['total_frames']} fresh QEMU frames; static size gate {results[-1]['size_gate']}",
              flush=True)
    write_tsv(work/"STRATEGY_COMPARISON.tsv", [tuple(results[0]), *(tuple(row.values()) for row in results)])
    write_tsv(work/"oracle-frames.tsv", frame_rows)
    write_json(work/"results.json", receipts)
    chosen = recommend(results, policy, args.objective)
    source = {"E0": e1_order, "E1": e1_order, "H1": ARCHIVE/"3.3c/H1.order",
              **{name: written[key] for name, (key, _) in CANDIDATES.items()}}[chosen["static_orderfile_candidate"]]
    shutil.copyfile(source, work/STATIC_ORDERFILE)
    chosen["order_sha256"] = sha(source)
    write_json(work/"recommendation.json", chosen)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("v01", "sdk", "retained", "e1", "h1", "held-out", "harness", "out"):
        cli.add_argument("--"+key, type=lambda value: Path(value).resolve(), required=True)
    selectors = read(POLICY)["selectors"]
    cli.add_argument("--objective", choices=tuple(selectors["ranking"]), default=selectors["default"])
    compare(cli.parse_args())
