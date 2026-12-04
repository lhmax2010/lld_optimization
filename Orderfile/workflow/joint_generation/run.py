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
from real_inputs import ROLE, entry_specs, native_specs, real_assets, source_roots
from deployment import validate_release
from dwarf_identity import VERIFIED, inline_proof, profile_namespaces, training_catalog, verified_inline_instances
from layout import combine_ranges
from profile import Profdata, checked_order, native_profile_inputs, synthetic_bp
from shared import (ARMS, ASSET_INDEX, DSOS, FIXTURE, HERE, M6_COMMIT, WORKFLOW, artifact, file_sha,
                    git_bytes, m6_parser, protected_output, providers, read_json, require, token, write_json)
from trace import TEMPORAL, entry_traces, trace_header

REAL = "REAL_SHARED_INPUT"
GOOD = ("EXACT_TU_BINDING", "ALIAS_EXTENT_PROVEN", "VERIFIED_INLINE_ONLY")
SOURCE_FILES = ("run.py", "identity.py", "profile.py", "trace.py", "shared.py", "SHARED_ASSET_INDEX.json",
                "deployment.py", "dwarf_identity.py", "real_inputs.py", "admission/audit.py")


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
                            "provenance": {"input_sha256": origin["input_sha256"], "source_format": "LLVM_PROFILE",
                                           "asset_member": origin.get("asset_member", "NOT_RECORDED")},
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
              "status", "selected", "training_identity", "source_names", "llvm_endpoints", "training_candidates",
              "release_candidates", "inline_instances", "training_inline_instances")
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
                              identity["selected"] or "NOT_APPLICABLE", identity["training_identity"] or "UNKNOWN"]
                    writer.writerow(values + [json.dumps(source_names(event))] +
                                    [json.dumps(identity[k], sort_keys=True) for k in fields[10:]])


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


def generator_inputs(traces, dso):
    output = []
    for trace in traces:
        if trace["dso"] != dso:
            continue
        require(type(trace["weight"]) is int and trace["weight"] > 0, "trace weight has not been confirmed")
        entries = [e["identity"]["training_identity"] for e in trace["events"]]
        require(all(entries), "unverified identity in generator input")
        seq = list(dict.fromkeys(entries))
        require(seq, "no ranked identities in process DSO trace")
        output.append((trace["weight"], seq))
    require(output, "DSO missing from the generator input")
    return output


def release_projection(traces, dso, native):
    mapping = {}
    for trace in traces:
        if trace["dso"] != dso:
            continue
        for event in trace["events"]:
            identity = event["identity"]
            key = identity["training_identity"]
            require(key and (identity["selected"] or identity["status"] == "VERIFIED_INLINE_ONLY"),
                    "cannot project an unverified identity")
            status = identity["selected"], identity["status"]
            require(key not in mapping or mapping[key] == status, "unstable Release projection across traces")
            mapping[key] = status
    require(len(native) == len(set(native)) and set(native) == set(mapping), "generator changed the Training identity set")
    order, changes, ranks = [], [], {}
    for index, name in enumerate(native):
        target, status = mapping[name]
        if target is None:
            reason = status
        elif target in ranks:
            reason = "VERIFIED_DUPLICATE_RELEASE_SYMBOL"
        else:
            reason = "SELECTED"
            order.append(target)
            ranks[target] = len(order)
        changes.append({"native_rank": index + 1, "training_identity": name, "release_symbol": target,
                        "release_rank": ranks.get(target), "reason": reason})
    require(order, f"{dso}: no safe Release ranks")
    return order, changes


def canonical_sha(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def generate_orders(method, profdata, traces, contexts, scratch, native_lock):
    results, receipts = {}, {}
    for dso in DSOS:
        work = scratch/dso
        work.mkdir()
        inputs = generator_inputs(traces, dso)
        if method == "native":
            paths, exact = contexts[dso]
            require(inputs == exact, "native generator input changed the genuine Temporal traces")
            index = work/"native.profdata"
            frozen = native_lock.get(dso)
            profdata.merge(paths, index, exact, frozen_options=frozen["merge_options"] if frozen else None)
            require(not frozen or file_sha(index) == frozen["sha256"], "fresh native merge differs from the shared profile")
            expected_id = next(trace["build_id"] for trace in traces if trace["dso"] == dso)
            actual_ids, merged = profdata.show(index)
            fixture = traces[0]["classification"] == FIXTURE
            require((actual_ids == [expected_id] or fixture and not actual_ids) and merged == exact,
                    "native merge changed Build IDs, sequence or independent trace boundaries")
            native = checked_order(profdata, index, exact, work)
            notes = {"profile_semantic": "NATIVE_LLVM_TEMPORAL" if not fixture else FIXTURE,
                     "build_id_preserved": not fixture or bool(actual_ids), "trace_boundary_check": "EXACT",
                     "merged_profile_sha256": file_sha(index)}
        elif method == "bp":
            native, notes = synthetic_bp(profdata, inputs, work)
        else:
            native, notes = chromium(inputs)
        order, projection = release_projection(traces, dso, native)
        identity_policy = sorted((row["training_identity"], row["release_symbol"] or "", row["reason"] if
                                  row["release_symbol"] is None else "BOUND") for row in projection)
        receipts[dso] = {**notes, "generator_input_sha256": canonical_sha(inputs),
                         "projection_policy_sha256": canonical_sha(identity_policy),
                         "generator_input_traces": len(inputs), "projection": projection,
                         "generator_input_weights": [weight for weight, _ in inputs]}
        results[dso] = native, order
    return results, receipts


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
    if fixtures:
        return execute(manifest, repo, out, fixtures, None, None)
    require(read_json(manifest)["classification"] == REAL, "wrong manifest identity or fixture mode")
    files, published, locked = real_assets(repo)
    with TemporaryDirectory(dir=out.parent, prefix=".joint-real-assets-") as work:
        try:
            return execute(manifest, repo, out, fixtures, (files, published, locked), Path(work))
        except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
            out.mkdir(mode=0o700, exist_ok=True)
            write_json(out/"generation.json", {"status": "BLOCKED_REAL_ADMISSION", "orderfiles_generated": 0,
                                               "failure": str(exc), "input_manifest_sha256": file_sha(manifest)})
            return False


def execute(manifest, repo, out, fixtures, upstream, work):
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
    training = providers(base, config["training"], allow_training_dwarf=not fixtures and method != "native")
    release = providers(base, config["release"])
    if not fixtures:
        from admission.audit import rd
        files, published, locked = upstream
        role = ROLE[family]
        require(config["training"]["configuration_id"] == role, "wrong locked training configuration")
        require(config["training"]["source_commit"] == locked[role]["source_commit"]
                and config["training"]["build_recipe_sha256"] == locked[role]["build_lock_sha256"]
                and config["release"]["build_recipe_sha256"] == locked["A-DEF"]["build_lock_sha256"],
                "shared M6 source or build lock differs")
        require(not any(key in config for key in ("runs", "native_inputs", "inline_receipts"))
                and "profile_tus" not in config["training"], "REAL inputs and identities are derived from fixed assets")
        for dso, provider in training.items():
            source = published[role]["elf"][dso.removeprefix("lib")]
            require(source["build_id"] == provider["build_id"] and source["sha256"] == file_sha(provider["elf"])
                    and provider["symbols"] and source["debug_sha256"] == file_sha(provider["symbols"]),
                    f"{dso}: training ELF or debug lock mismatch")
        sealed = {dso.removeprefix("lib"): rd(files, f"objects/A-DEF/{dso.removeprefix('lib')}.json") for dso in DSOS}
        for provider in [*training.values(), *release.values()]:
            require(provider["source_roots"] == source_roots(sealed), "DWARF CU root differs from the fixed FFmpeg build")
            provider["verify_tu"] = provider["mode"] != VERIFIED
        for short, record in sealed.items():
            require(record["compile_profile_sha256"] == config["release"]["compile_profile_sha256"],
                    f"{short}: A-DEF compile Profile differs")
            if role == "C_U":
                captured = rd(files, f"objects/C_U/{short}.json")
                from deployment import validate_objects
                validate_objects(training["lib" + short], captured, "C_U/" + short)
        closure, deployment = validate_release(base, config["release"], release, published["A-DEF"]["elf"], sealed)
    else:
        closure, deployment = "SYNTHETIC_TEST_FIXTURE", {}
    parser = m6_parser(repo) if method != "native" else None
    tool = Profdata(base, config["profdata"]) if method in ("bp", "native") else None
    native_lock = {}
    if method == "native":
        if not fixtures:
            from admission.audit import TOOL_SHA
            require(tool.receipt["sha256"] == TOOL_SHA, "native Temporal requires the fixed M6 profdata binary")
            native_lock = {"lib" + row["dso"]: row for row in rd(files, "temporal/manifest.json")["merged"]}
        specs = config["native_inputs"] if fixtures else native_specs(files, work, training, classification)
        traces, contexts = native_traces(tool, base, specs, training, classification)
    else:
        inputs = config["runs"] if fixtures else entry_specs(files, work, role, training, classification)
        traces = entry_traces(parser, training, inputs, base, family, classification)
        require(all(trace["weight"] == 1 and trace["weight_provenance"] ==
                    ("FIXTURE_DECLARED" if fixtures else "DECLARED_EXPERIMENT_WEIGHT") for trace in traces),
                "matched Entry arms require an explicit unit-weight experiment policy")
        contexts = {}
    tus = config["training"].get("profile_tus", {})
    if fixtures:
        inline = inline_receipts(base, config.get("inline_receipts", []), training, release)
    else:
        inline = {}
        for dso in DSOS:
            events = [event for trace in traces if trace["dso"] == dso for event in trace["events"]]
            names = {name for event in events for name in source_names(event)}
            release_defs = catalog(release[dso], names)
            if method == "native":
                tus[dso] = profile_namespaces(training[dso], {e["profile_identity"] for e in events})
                for event in events:
                    event["validated_profile_tu"] = tus[dso].get(event["profile_identity"], "UNKNOWN")
                qualified = {(full.rsplit(";", 1)[1], tu) for full, tu in tus[dso].items()}
                wanted = {key for key in qualified if not release_defs.get(key[0])}
                possible_native_inline = qualified - wanted
                proofs = verified_inline_instances(training[dso], possible_native_inline) if possible_native_inline else {}
                for event in events:
                    key = source_names(event)[0], event["validated_profile_tu"]
                    if key in proofs:
                        event["verified_training_inline"] = proofs[key]
            else:
                need = names - release_defs.keys()
                training_defs = (training_catalog if training[dso]["mode"] == VERIFIED else catalog)(training[dso], need)
                wanted = {(name, row["tu"]) for name, rows in training_defs.items() for row in rows}
            inline[dso] = inline_proof(dso, training[dso], release[dso], wanted) if wanted else {}
    bind(traces, training, release, tus, inline)
    report = {"classification": classification, "arm": config["arm"], "generator": generator_source(classification),
              "training_family": family, "algorithm": method, "m6_commit": M6_COMMIT, "input_manifest_sha256": file_sha(manifest),
              "joint_closure_sha256": closure, "deployment_equivalence": deployment,
              "training_configuration_id": config["training"]["configuration_id"], "release_configuration_id": config["release"]["configuration_id"],
              "release_ids": {name: {"build_id": dso["build_id"], "elf_sha256": file_sha(dso["elf"]),
                                     "map_sha256": file_sha(dso["map"])} for name, dso in release.items()},
              "trace_sources": [{"dso": trace["dso"], "run": trace["run"], "process": trace["process"],
                                 "sha256": trace["provenance"]["input_sha256"]} for trace in traces],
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
                  "providers": {dso: {"elf_sha256": file_sha(image["elf"]), "map_sha256": file_sha(image["map"]) if image["map"] else "NOT_AVAILABLE",
                                      "identity_evidence": image["mode"],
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
    write_json(out/"Inline_Only_Proof.json", {dso: list(items.values()) for dso, items in inline.items()})
    with (out/"Coverage.tsv").open("w") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        keys = ("events", "known_training_bytes", "selected_training_bytes",
                "events_unknown_training_size", "selected_release_sections")
        writer.writerow(("dso", *keys, "status_counts"))
        for dso, row in report["coverage"].items():
            writer.writerow((dso, *(row[key] for key in keys), json.dumps(row["status_counts"], sort_keys=True)))

    if any(event["identity"]["status"] not in GOOD for trace in traces for event in trace["events"]):
        write_json(out/"generation.json", {**report, "status": "BLOCKED_IDENTITY_REVIEW"})
        return False
    corpora = {dso: generator_inputs(traces, dso) for dso in DSOS}
    write_json(out/"Training_Generator_Input.json", {
        "schema": "joint-training-generator-input-v1", "classification": classification,
        "mode": family, "joint_closure_sha256": closure,
        "dsos": {dso: {"sha256": canonical_sha(inputs), "weighted_processes": inputs} for dso, inputs in corpora.items()},
    })
    try:
        with TemporaryDirectory(dir=out) as first, TemporaryDirectory(dir=out) as second:
            orders, receipts = generate_orders(method, tool, traces, contexts, Path(first), native_lock)
            repeat, repeated_receipts = generate_orders(method, tool, traces, contexts, Path(second), native_lock)
        require(orders == repeat and receipts == repeated_receipts, "generator replay changed order or receipt")
    except (ValueError, subprocess.SubprocessError) as exc:
        write_json(out/"generation.json", {**report, "status": "BLOCKED_GENERATOR", "failure": str(exc)})
        return False
    for dso, (native, order) in orders.items():
        prefix = f"# {FIXTURE}\n" if fixtures else ""
        for index, (label, names) in enumerate((("native", native), ("release", order))):
            if fixtures:
                suffix = ".native-fixture.txt" if label == "native" else ".fixture-order.txt"
                dest = out/(dso + suffix)
            else:
                folder = out/dso
                folder.mkdir(exist_ok=True)
                dest = folder/(label + ".order")
            payload = (prefix + "\n".join(names) + "\n").encode()
            replay_payload = (prefix + "\n".join(repeat[dso][index]) + "\n").encode()
            dest.write_bytes(payload)
            receipts[dso][label] = {"file": str(dest.relative_to(out)), "ranks": len(names),
                                     "sha256": sha256(payload).hexdigest(), "repeat_sha256": sha256(replay_payload).hexdigest()}
            if label == "release" and not fixtures:
                receipts[dso]["lld_argument"] = f"--symbol-ordering-file={dest.relative_to(out)}"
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
