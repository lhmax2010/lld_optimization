#!/usr/bin/env python3
"""Prepare J3–J7 Orderfiles from user-supplied joint manifests; never invoke LLD."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from identity import bind, catalog, source_names
from layout import combine_ranges
from profile import Profdata, checked_order, native_profile_inputs, synthetic_bp
from shared import (ARMS, ASSET_INDEX, DSOS, FIXTURE, HERE, M6_COMMIT, WORKFLOW, artifact, file_sha,
                    git_bytes, m6_parser, protected_output, providers, read_json, require, token, write_json)
from trace import TEMPORAL, entry_traces, trace_header

REAL = "REAL_SHARED_INPUT"
GOOD = ("EXACT_TU_BINDING", "ALIAS_EXTENT_PROVEN", "VERIFIED_INLINE_ONLY")
SOURCE_FILES = ("run.py", "identity.py", "profile.py", "trace.py", "shared.py", "SHARED_ASSET_INDEX.json")


def chromium(traces):
    require(all(weight == 1 for weight, _ in traces), "Chromium M6 mode accepts only unit-weight process lists")
    vendor = WORKFLOW/"vendor/chromium"
    require(file_sha(vendor/"cluster.py") == ASSET_INDEX["chromium"]["sha256"] and
            file_sha(vendor/"LICENSE") == ASSET_INDEX["chromium"]["license_sha256"],
            "Chromium source or license hash mismatch")
    lists = [names for _, names in traces]
    # An independent interpreter for each replay also checks upstream tie-order stability.
    command = ("import json,sys; sys.path.insert(0,sys.argv[1]); from cluster import Clustering; "
               "print(json.dumps(Clustering.ClusteredSymbolLists(json.load(sys.stdin), None)))")
    result = json.loads(subprocess.check_output([sys.executable, "-B", "-c", command, str(vendor)],
                                               input=json.dumps(lists), text=True, timeout=120))
    require(len(result) == len(set(result)) and set(result) == {name for names in lists for name in names},
            "Chromium order unexpectedly lost or duplicated an identity")
    return result, {"profile_semantic": "ENTRY_FIRST_OBSERVED_RETURN_PC", "size_map": None,
                   "source_commit": ASSET_INDEX["chromium"]["source_commit"], "trace_weight": "UNIT_ONLY"}


def native_traces(profdata, base, specs, training, classification):
    records, contexts = [], {}
    require(set(specs) == set(DSOS), "native profiles missing for one or more DSOs")
    for dso in DSOS:
        paths, traces, origins = native_profile_inputs(profdata, specs[dso], base, training[dso]["build_id"], classification)
        ids = set()
        for origin, (weight, names) in zip(origins, traces, strict=True):
            require(origin["id"] not in ids, "ambiguous native trace origin")
            ids.add(origin["id"])
            header = trace_header({**origin, "classification": classification, "weight": weight,
                                   "weight_provenance": "LLVM_PROFILE_RECORDED"}, "NATIVE_TEMPORAL", dso,
                                  training[dso], "LLVM_TEMPORAL", TEMPORAL)
            events = [{"seq": i, "profile_identity": name, "return_pc_elf": "NOT_RECORDED",
                       "callsite_probe_va": "NOT_RECORDED", "file_offset": "NOT_RECORDED",
                       "thread": "NOT_RECORDED", "mapping_evidence": "NATIVE_PROFILE_IRPGO_NAME"}
                      for i, name in enumerate(names)]
            records.append({**header, "load_bias": "NOT_RECORDED", "completeness": {"state": "COMPLETE_IN_PROFILE",
                            "dropped": "NOT_RECORDED", "unresolved": "NOT_RECORDED", "late": "NOT_RECORDED"},
                            "provenance": {"input_sha256": origin["input_sha256"], "source_format": "LLVM_PROFILE"},
                            "events": events})
        contexts[dso] = (paths, traces)
    return records, contexts


def inline_receipts(base, manifests, training, release):
    """Admit external inline proofs only after anchoring the cited caller in the frozen Release."""
    receipts = {dso: {} for dso in DSOS}
    for entry in manifests:
        proof = read_json(artifact(base, entry))
        dso = proof["dso"]
        require(proof["schema"] == "validator-inline-only-v1" and proof["verdict"] == "VERIFIED_INLINE_ONLY"
                and proof["training_build_id"] == training[dso]["build_id"]
                and proof["release_build_id"] == release[dso]["build_id"]
                and proof["release_map_sha256"] == file_sha(release[dso]["map"])
                and proof["release_elf_sha256"] == file_sha(release[dso]["elf"]), "unbound inline proof")
        artifact(base, proof["dwarf_evidence"])
        name, caller = proof["linkage_name"], proof["release_caller"]
        candidates = catalog(release[dso], {name, caller})
        ranges = candidates.get(caller, [])
        key = name, proof["origin_tu"]
        require(len(ranges) == 1 and not candidates.get(name) and key not in receipts[dso], "ambiguous inline proof")
        site = ranges[0]
        require(site["section"] == proof["caller_map_section"]
                and site["address"] <= proof["inline_start_va"] < proof["inline_end_va"]
                <= site["address"] + site["size"], "inline range outside proven caller")
        receipts[dso][key] = {"proof_sha256": entry["sha256"], "origin_tu": proof["origin_tu"],
                              "profile_identity": proof.get("profile_identity", "NOT_RECORDED"),
                              "caller": site, "status": "VERIFIED_INLINE_ONLY"}
    return receipts


def private_identity_tsv(out, traces):
    fields = ("trace_id", "dso", "seq", "return_pc_elf", "file_offset", "profile_identity",
              "status", "selected", "source_names", "llvm_endpoints", "training_candidates",
              "release_candidates", "inline_instances")
    for name, only_unmatched in (("Identity_Mapping.tsv", False), ("Unmatched_And_Ambiguous.tsv", True)):
        with (out/name).open("w", newline="") as file:
            writer = csv.writer(file, delimiter="\t", lineterminator="\n")
            writer.writerow(fields)
            for trace in traces:
                for event in trace["events"]:
                    identity = event["identity"]
                    if only_unmatched and identity["status"] in GOOD:
                        continue
                    values = [trace["trace_id"], trace["dso"], event["seq"], event["return_pc_elf"], event["file_offset"],
                              event.get("profile_identity", "NOT_RECORDED"), identity["status"],
                              identity["selected"] or "NOT_APPLICABLE"]
                    writer.writerow(values + [json.dumps(source_names(event))] +
                                    [json.dumps(identity[k], sort_keys=True) for k in fields[9:]])


def coverage(traces):
    measures = {}
    for dso in DSOS:
        events = [e for trace in traces if trace["dso"] == dso for e in trace["events"]]
        matches = Counter(e["identity"]["status"] for e in events)
        extents, selected = set(), set()
        release_sections = {}
        unknown = 0
        for e in events:
            identity = e["identity"]
            spans = {(r["address"], r["address"] + r["size"]) for r in identity["training_candidates"]}
            if len(spans) == 1:
                extents.update(spans)
                if identity["selected"]:
                    selected.update(spans)
            else:
                unknown += 1
            for row in identity["release_candidates"]:
                if row["name"] == identity["selected"]:
                    release_sections.setdefault(row["section"], set()).add(row["name"])
        measures[dso] = {"events": len(events), "status_counts": dict(matches),
                         "known_training_bytes": sum(b-a for a,b in combine_ranges(extents)),
                         "selected_training_bytes": sum(b-a for a,b in combine_ranges(selected)),
                         "events_unknown_training_size": unknown,
                         "selected_release_sections": len(release_sections),
                         "selected_names_sharing_release_section": [
                             sorted(names) for names in release_sections.values() if len(names) > 1]}
    return measures


def projects(traces, dso):
    output = []
    for trace in traces:
        if trace["dso"] != dso:
            continue
        require(type(trace["weight"]) is int and trace["weight"] > 0, "trace weight has not been confirmed")
        entries = [e["identity"]["selected"] for e in trace["events"] if e["identity"]["selected"]]
        seq = list(dict.fromkeys(entries))
        require(seq, "no ranked identities in process DSO trace")
        output.append((trace["weight"], seq))
    require(output, "DSO missing from the generator input")
    return output


def generate_orders(method, profdata, traces, contexts, scratch):
    orders, receipts = {}, {}
    for dso in DSOS:
        work = scratch/dso
        work.mkdir()
        if method == "native":
            paths, exact = contexts[dso]
            index = work/"native.profdata"
            profdata.merge(paths, index, exact)
            expected_id = next(trace["build_id"] for trace in traces if trace["dso"] == dso)
            actual_ids, merged = profdata.show(index)
            fixture = traces[0]["classification"] == FIXTURE
            require((actual_ids == [expected_id] or fixture and not actual_ids) and merged == exact,
                    "native merge changed Build IDs, sequence, or the independent trace boundaries")
            raw = checked_order(profdata, index, exact, work)
            mapping = {e["profile_identity"]: e["identity"]["selected"]
                       for trace in traces if trace["dso"] == dso for e in trace["events"]}
            orders[dso] = list(dict.fromkeys(mapping[name] for name in raw if mapping[name]))
            receipts[dso] = {"profile_semantic": "NATIVE_LLVM_TEMPORAL" if not fixture else FIXTURE,
                             "build_id_preserved": not fixture or bool(actual_ids), "trace_boundary_check": "EXACT",
                             "merged_profile_sha256": file_sha(index), "raw_order_count": len(raw)}
        else:
            inputs = projects(traces, dso)
            if method == "bp":
                orders[dso], receipts[dso] = synthetic_bp(profdata, inputs, work)
            else:
                orders[dso], receipts[dso] = chromium(inputs)
            receipts[dso]["generator_input_traces"] = len(inputs)
            receipts[dso]["generator_input_weights"] = [weight for weight, _ in inputs]
        require(orders[dso], f"{dso}: no safe Release ranks")
    return orders, receipts


def generator_source(classification):
    hashes = {name: file_sha(HERE/name) for name in SOURCE_FILES}
    if classification == FIXTURE:
        return {"commit": "SYNTHETIC_TEST_FIXTURE", "source_sha256": hashes}
    head = git_bytes(HERE, "rev-parse", "HEAD").decode().strip()
    for name in SOURCE_FILES:
        require(git_bytes(HERE, "show", f"{head}:Orderfile/workflow/joint_generation/{name}") == (HERE/name).read_bytes(),
                "run from a committed Generation checkout")
    return {"commit": head, "source_sha256": hashes}


def run(manifest, repo, out, fixtures):
    config = read_json(manifest)
    family, method = ARMS[config["arm"]]
    classification = FIXTURE if fixtures else REAL
    require(config["schema"] == "joint-manifest-v1" and config["classification"] == classification
            and config["m6_commit"] == M6_COMMIT, "wrong manifest identity or fixture mode")
    for role, build in (("training", config["training"]), ("release", config["release"])):
        token(build["configuration_id"])
        token(build["target"])
        token(build["abi"])
        require(re.fullmatch(r"[0-9a-f]{40}", build["source_commit"]) and all(
            re.fullmatch(r"[0-9a-f]{64}", build[key]) for key in ("build_recipe_sha256", "toolchain_sha256"))
                and (build["compile_profile_sha256"] in ("NOT_APPLICABLE", "UNKNOWN")
                     or re.fullmatch(r"[0-9a-f]{64}", build["compile_profile_sha256"])),
                f"{role} build manifest provenance absent")
    require(config["training"]["family"] == family, "capture configuration does not match requested arm")
    require(config["training"]["source_commit"] == config["release"]["source_commit"], "training and Release source revisions differ")
    require(all(config["training"][key] == config["release"][key] for key in ("target", "abi")),
            "training and Release target ABI differ")
    require(family != "ENTRY_AUTOFDO" or re.fullmatch(r"[0-9a-f]{64}", config["training"]["compile_profile_sha256"]),
            "AutoFDO Entry requires its actual compile-profile hash")
    if family == "ENTRY_AUTOFDO":
        require(config["training"]["compile_profile_sha256"] == config["release"]["compile_profile_sha256"],
                "AutoFDO Entry and Release compile-profile hashes differ")
    elif family == "ENTRY_NON_AUTOFDO":
        require(config["training"]["compile_profile_sha256"] == "NOT_APPLICABLE",
                "non-AutoFDO Entry must explicitly report no compile profile")
    base = manifest.parent
    training = providers(base, config["training"])
    release = providers(base, config["release"])
    parser = m6_parser(repo) if method != "native" else None
    tool = Profdata(base, config["profdata"]) if method in ("bp", "native") else None
    if method == "native":
        traces, contexts = native_traces(tool, base, config["native_inputs"], training, classification)
    else:
        traces = entry_traces(parser, training, config["runs"], base, family, classification)
        require(all(trace["weight"] == 1 and trace["weight_provenance"] ==
                    ("FIXTURE_DECLARED" if fixtures else "DECLARED_EXPERIMENT_WEIGHT") for trace in traces),
                "matched Entry arms require an explicit unit-weight experiment policy")
        contexts = {}
    inline = inline_receipts(base, config.get("inline_receipts", []), training, release)
    bind(traces, training, release, config["training"].get("profile_tus", {}), inline)
    report = {"classification": classification, "arm": config["arm"], "generator": generator_source(classification),
              "training_family": family, "algorithm": method, "m6_commit": M6_COMMIT, "input_manifest_sha256": file_sha(manifest),
              "training_configuration_id": config["training"]["configuration_id"], "release_configuration_id": config["release"]["configuration_id"],
              "release_ids": {name: {"build_id": dso["build_id"], "elf_sha256": file_sha(dso["elf"]),
                                     "map_sha256": file_sha(dso["map"])} for name, dso in release.items()},
              "trace_input_sha256": sorted({digest for trace in traces
                                            for key, digest in trace["provenance"].items()
                                            if key in ("input_sha256", "shared_jsonl_sha256")}),
              "tool": {"version": tool.version, "sha256": tool.receipt["sha256"]} if tool else None,
              "coverage": coverage(traces), "link_execution": "NOT_PERFORMED"}
    out.mkdir(mode=0o700)
    write_json(out/"Build_Manifest.json", {
        "classification": classification, "source_manifest_sha256": report["input_manifest_sha256"],
        **{role: {**{key: config[role][key] for key in ("configuration_id", "source_commit", "target", "abi",
                                                       "build_recipe_sha256", "toolchain_sha256", "compile_profile_sha256")},
                  "providers": {dso: {"elf_sha256": file_sha(image["elf"]), "map_sha256": file_sha(image["map"]),
                                      "build_id": image["build_id"], "et_rel_files": len(image["objects"]),
                                      "et_rel_manifest_sha256": sha256(json.dumps(
                                          sorted((label, obj_hash, tu) for label, (_, obj_hash, tu) in image["objects"].items()),
                                          separators=(",", ":")).encode()).hexdigest()}
                                for dso, image in images.items()}}
           for role, images in (("training", training), ("release", release))},
    })
    with (out/"traces.jsonl").open("w") as file:
        for row in traces:
            file.write(json.dumps(row, sort_keys=True) + "\n")
    private_identity_tsv(out, traces)
    report["normalized_trace_sha256"] = file_sha(out/"traces.jsonl")
    if any(event["identity"]["status"] not in GOOD for trace in traces for event in trace["events"]):
        write_json(out/"generation.json", {**report, "status": "BLOCKED_IDENTITY_REVIEW"})
        return False
    try:
        with TemporaryDirectory(dir=out) as first, TemporaryDirectory(dir=out) as second:
            orders, receipts = generate_orders(method, tool, traces, contexts, Path(first))
            repeat, repeated_receipts = generate_orders(method, tool, traces, contexts, Path(second))
        require(orders == repeat and receipts == repeated_receipts, "generator replay changed order or receipt")
    except (ValueError, subprocess.SubprocessError) as exc:
        write_json(out/"generation.json", {**report, "status": "BLOCKED_GENERATOR", "failure": str(exc)})
        return False
    for dso, names in orders.items():
        dest = out/(f"{dso}.fixture-order.txt" if fixtures else f"{dso}.order")
        prefix = f"# {FIXTURE}\n" if fixtures else ""
        payload = (prefix + "\n".join(names) + "\n").encode()
        second_payload = (prefix + "\n".join(repeat[dso]) + "\n").encode()
        dest.write_bytes(payload)
        receipts[dso].update(file=dest.name, ranks=len(names), order_sha256=sha256(payload).hexdigest(),
                             repeat_order_sha256=sha256(second_payload).hexdigest(),
                             lld_argument=None if fixtures else f"--symbol-ordering-file={dest.name}")
    write_json(out/"generation.json", {**report, "status": "FIXTURE_PASS" if fixtures else "READY_FOR_JOINT_REVIEW",
                                       "orders": receipts, "link_config": "JOINT_G0_CONFIRMATION_REQUIRED"})
    return True


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--autofdo-repo", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--synthetic-test-fixture", action="store_true")
    args = p.parse_args()
    try:
        ok = run(args.manifest.resolve(), args.autofdo_repo.resolve(), protected_output(args.out), args.synthetic_test_fixture)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"BLOCKED: {exc}") from exc
    raise SystemExit(0 if ok else 2)
