#!/usr/bin/env python3
"""Read-only M6 intake. Audit real identities without issuing or testing a linker list."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from identity import ELF
from layout import combine_ranges
from profile import parse_show
from shared import artifact, file_sha, m6_parser, protected_output, require, write_json
from trace import Executable

COMMIT = "f58bb869a6024fca5d92a901462e51fe119f8e5c"
PREFIX = "docs/shared/orderfile_joint"
DSOS = ("avcodec", "avformat", "avutil")
ROLES = ("C_E", "C_A", "C_U", "A-DEF")
TOOL_SHA = "1700cc8924ba608c773a73b7550025189e5e2af3a994ef58ddc6009933d0977e"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical_sha(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def load_assets(repo):
    archive = subprocess.check_output(["git", "-C", str(repo), "archive", COMMIT, PREFIX], timeout=40)
    with tarfile.open(fileobj=io.BytesIO(archive)) as src:
        files = {row.name.removeprefix(PREFIX + "/"): src.extractfile(row).read()
                 for row in src if row.isfile()}
    entries = {}
    for line in files["SHA256SUMS"].decode().splitlines():
        h, name = line.split(maxsplit=1)
        name = name.removeprefix("./")
        require(name not in entries and re.fullmatch(r"[a-f0-9]{64}", h), "malformed or repeated SHA256SUMS entry")
        entries[name] = h
    require(set(entries) == files.keys() - {"SHA256SUMS"}, "shared tree and SHA256SUMS differ")
    require(all(digest(files[name]) == expected for name, expected in entries.items()), "shared asset checksum mismatch")
    return files


def rd(files, name):
    return json.loads(files[name])


def local_image(repo, parser, elf, elf_sha, debug, debug_sha, build):
    image = {"elf": artifact(repo, {"path": elf, "sha256": elf_sha}),
             "symbols": artifact(repo, {"path": debug, "sha256": debug_sha}), "build_id": build}
    return image, Executable(parser, image)


def get_images(repo, parser, files):
    images = {}
    table = rd(files, "objects/publication-identity.json")
    for role in ROLES:
        images[role] = {}
        for name in DSOS:
            item = table[role]["elf"][name]
            images[role][name] = local_image(repo, parser, item["path"], item["sha256"], item["debug_path"],
                                                   item["debug_sha256"], item["build_id"])
    return images


def entry_sources(repo, parser, files, work, images):
    runs = rd(files, "entry/runs.json")
    providers = rd(files, "entry/providers.json")
    source, reports = {}, {}
    for role in ("C_E", "C_A"):
        modules = {}
        for bid, item in providers[role].items():
            if not item["observed"]:
                continue
            label = item["provider"].split(".so", 1)[0]
            dso = label.removeprefix("lib")
            if dso in DSOS:
                image, exe = images[role][dso]
                require(image["build_id"] == bid and file_sha(image["elf"]) == item["elf_sha256"] and
                        file_sha(image["symbols"]) == item["debug_sha256"], "Entry and publication locks differ")
            else:
                _, exe = local_image(repo, parser, item["elf"], item["elf_sha256"], item["debug"],
                                     item["debug_sha256"], bid)
            modules[bid] = (label, exe)
        require(len(modules) == 7, "seven captured providers required")
        with io.BytesIO(files[f"entry/{role}.jsonl"]) as stream:
            exported = iter(json.loads(line) for line in stream)
            counters, rows, run_hashes = Counter(), [], []
            late = 0
            for index, row in enumerate(runs[role], 1):
                require(row["run"] == index and row["pid"] is None, "Entry run boundary changed")
                raw = files[row["raw"]]
                require(digest(raw) == row["source_sha256"], "Entry raw hash mismatch")
                path = work/f"{role}-{index}.entry"
                path.write_bytes(raw)
                trace = parser.entry_trace(path)
                require(len(trace["records"]) == row["records"] and trace["late"] == row["late_callbacks"],
                        "Entry raw footer differs from run index")
                late += trace["late"]
                run_hashes.append(canonical_sha([index, row["process_ref"], 1, trace["records"]]))
                items = []
                for seq, (bid, pc) in enumerate(trace["records"]):
                    label, provider = modules[bid]
                    event = provider.entry_event(seq, pc)
                    j = next(exported, None)
                    require(j is not None, "JSONL missing a raw Entry event")
                    require((j["collector"], j["run"], j["process_ref"], j["pid"], j["scenario"],
                             j["dso_build_id"], j["load_bias"], j["first_entry_index"], j["return_pc_elf_relative"]) ==
                            (role, index, row["process_ref"], None, "BBB-720p-cold-60-frames",
                             bid, trace["load_bias"][bid], seq, pc), "JSONL and raw sequence/provider differ")
                    require(j["callsite_elf_vaddr"] == event["callsite_probe_va"] and
                            (j["file_offset"] if j["file_offset"] is not None else "UNKNOWN") == event["file_offset"],
                            "JSONL and PT_LOAD translation differ")
                    aliases = sorted({name for scope in event["candidates"] for name in scope["aliases"]})
                    require(sorted(j["symbols"]) == aliases, "JSONL and local ELF symbols differ")
                    counters[label] += 1
                    if label.removeprefix("lib") in DSOS:
                        items.append((label.removeprefix("lib"), event, len(j["dwarf_frames"])))
                rows.append(items)
            require(next(exported, None) is None and len(rows) == 10, "unexpected JSONL tail or run count")
        source[role] = rows
        reports[role] = {"runs": len(rows), "observations": sum(counters.values()), "provider_observations": dict(counters),
                         "raw_entry_hashes": [row["source_sha256"] for row in runs[role]],
                         "ordered_run_provider_trace_sha256": canonical_sha(run_hashes), "late_callbacks": late,
                         "jsonl_field_crosscheck": "EXACT_SEQUENCE_PROVIDER_ADDRESSES_AND_ELF_CANDIDATES",
                         "declared_experiment_weight": 1, "identity_projection": "DIAGNOSTIC_ONLY"}
    return source, reports


def temporal_sources(repo, files, work, images):
    setting = rd(files, "temporal/manifest.json")
    job = json.loads((repo/"temp/m1-ffmpeg-rpi4-thumb-01/attempt-11/job.json").read_text())
    pre = job["profdata"]
    require(len(pre) == 4 and Path(pre[0]).name == "ld-linux-x86-64.so.2" and pre[1] == "--library-path"
            and Path(pre[-1]).name == "llvm-profdata" and file_sha(Path(pre[-1])) == TOOL_SHA, "frozen profile tool differs")

    def llvm(*args):
        return subprocess.check_output([*pre, *map(str, args)], text=True, timeout=60)

    require("LLVM version 22.1.8" in llvm("--version"), "bad launcher version")
    raw_index, run_ids = {}, defaultdict(set)
    for record in setting["raw"]:
        data = files[record["file"]]
        require(digest(data) == record["sha256"] and len(data) == record["bytes"], "Temporal raw has changed")
        path = work/Path(record["file"]).name
        require(path.name not in raw_index, "repeated profraw filename")
        path.write_bytes(data)
        ids = re.search(r"^Binary IDs:[ \t]*\n((?:[a-f0-9]+\n)+)", llvm("show", "--binary-ids", path), re.M)
        require(ids and ids[1].splitlines() == [record["build_id"]], "wrong Temporal raw provider")
        require(record["build_id"] not in run_ids[record["run"]], "duplicate provider in Temporal run")
        run_ids[record["run"]].add(record["build_id"])
        raw_index[path.name] = (path, record)
    require(set(run_ids) == set(range(1, 11)) and all(len(ids) == 7 for ids in run_ids.values())
            and len({frozenset(x) for x in run_ids.values()}) == 1, "Temporal run/provider closure changed")
    result, reports = {}, {}
    for record in setting["merged"]:
        dso = record["dso"]
        expected = [images["C_U"][dso][0]["build_id"]]
        rows, paths = [], []
        for index, name in enumerate(record["input_files"], 1):
            path, row = raw_index[name]
            require(row["build_id"] == expected[0] and row["run"] == index, "mixed Temporal provider or run")
            bid, traces = parse_show(llvm("show", "--temporal-profile-traces", "--binary-ids", path))
            require(bid == expected and len(traces) == 1, "missing native trace boundary")
            paths.append(path)
            rows.extend(traces)
        require(len(rows) == record["trace_count"] == 10, "wrong native trace count")
        raw = files[record["file"]]
        require(digest(raw) == record["sha256"] and len(raw) == record["bytes"], "indexed profile has changed")
        frozen, replay = work/f"{dso}.profdata", work/f"{dso}-replay.profdata"
        frozen.write_bytes(raw)
        require(parse_show(llvm("show", "--temporal-profile-traces", "--binary-ids", frozen)) == (expected, rows),
                "shipped indexed trace sequence differs from raw")
        llvm("merge", *record["merge_options"], *paths, "-o", replay)
        require(file_sha(replay) == record["sha256"], "native merge bytes differ")
        result[dso] = rows
        reports[dso] = {"raw_profiles": len(rows), "weights": [weight for weight, _ in rows],
                        "observations": sum(len(names) for _, names in rows),
                        "merged_sha256": record["sha256"], "byte_replay": "PASS"}
    require(set(result) == set(DSOS), "Temporal target closure different")
    return result, {"raw_profiles": len(raw_index), "reads": "LLVM_22.1.8", "providers_per_run": 7, "targets": reports}


def local_closures(repo, files):
    """Verify retained inputs and historical worktrees; keep a Map absence distinct from a closed response."""
    locks = rd(files, "objects/build-settings.json")
    result, objects = {}, {}
    for role in ROLES:
        settings = locks[role]
        lock = artifact(repo, {"path": settings["build_lock_source"], "sha256": settings["build_lock_sha256"]})
        local = json.loads(lock.read_text())
        require(local["source_commit"] == settings["source_commit"] and local["macros"] == settings["macros"],
                "local historical build lock differs")
        kept = json.loads((lock.parent/"build-retention.json").read_text())
        tree = Path(kept["build_tree"])
        roots = (tree, lock.parent/"retained")
        results, proved = {}, {}
        for dso in DSOS:
            key = f"objects/{role}/{dso}.json"
            if key not in files:
                continue
            sealed = rd(files, key)
            original = artifact(repo, {"path": sealed["original_manifest"], "sha256": sealed["original_manifest_sha256"]})
            source = json.loads(original.read_text())
            root = (repo/sealed["original_asset_root"]).resolve(strict=True)
            require(root == original.parent and all(source[k] == sealed[k] for k in
                    ("archive_member_order", "reproduction_sha256", "compile_profile_sha256", "linker_sha256")), "wrong sealed closure")
            require({row["path"]: row["sha256"] for row in sealed["members"]} == source["members"],
                    "shared members differ from sealed original")
            actual = Counter()
            members = []
            cg_count = cg_bytes = 0
            for row in sealed["members"]:
                path = artifact(root, row)
                require(path.stat().st_size == row["bytes"], "sealed member length differs")
                role_type = row["elf_type"]
                actual[role_type] += 1
                if role_type == "ET_REL":
                    elf = ELF(path)
                    try:
                        require(elf.type == 1 and elf.machine == 40 and not elf.is_64, "frozen object target changed")
                        count = sum(sec.size for sec in elf.sections if sec.name == ".llvm.call-graph-profile")
                    finally:
                        elf.data.close()
                    cg_count += bool(count)
                    cg_bytes += count
                    members.append((path, row["path"]))
            require(actual == sealed["counts"], "closure file-type counts differ")
            if sealed["compile_profile_sha256"]:
                require(file_sha(root/"compile.profile") == sealed["compile_profile_sha256"], "compiler profile differs")
            require(file_sha(repo/"temp/m6-launch-layout-20261201/tool/usr/bin/ld.lld") == sealed["linker_sha256"],
                    "frozen LLD binary differs")
            response = root/source["root"]/"response.txt"
            require(file_sha(response) == source["members"][response.relative_to(root).as_posix()], "response not hash locked")
            argv = shlex.split(response.read_text())
            flags = [arg for arg in argv if arg.startswith("--call-graph-profile-sort=")
                     or arg in ("--call-graph-profile-sort", "--no-call-graph-profile-sort",
                                "--bp-compression-sort", "--no-bp-compression-sort", "--bp-startup-sort",
                                "--no-bp-startup-sort") or arg.startswith(("--bp-startup-sort=", "--irpgo-profile="))]
            results[dso] = {"seal_sha256": sealed["original_manifest_sha256"], "linker_sha256": sealed["linker_sha256"],
                            "response_sha256": file_sha(response), "compile_profile_sha256": sealed["compile_profile_sha256"],
                            "member_counts": dict(actual), "objects_with_cgprofile": cg_count, "cgprofile_section_bytes": cg_bytes,
                            "explicit_cdsort_options": flags, "map_option_in_response": any(
                                arg == "-Map" or arg.startswith(("-Map=", "--Map=")) for arg in argv)}
            proved[dso] = members
        result[role] = {"build_lock_sha256": settings["build_lock_sha256"], "source_commit": settings["source_commit"],
                        "original_gbs_build_tree_present": tree.is_dir(),
                        "archived_build_tree_deleted_bytes": kept["deleted_bytes"],
                        "retained_gbs_et_rel_files": sum(len(list(path.rglob("*.o"))) for path in roots if path.is_dir()),
                        "historical_map_candidates": sum(len(list(path.rglob(glob))) for path in (lock.parent, tree)
                                                         if path.is_dir() for glob in ("*.map", "*.map.txt", "*.map.gz")),
                        "target_seals": results}
        objects[role] = proved
    return result, objects


def name_index(executable):
    names = defaultdict(set)
    for fn in executable.functions:
        names[fn.name].add((fn.address, fn.size))
    return names


def addr_lines(image, addresses):
    if not addresses:
        return {}
    ordered = sorted(addresses)
    output = subprocess.check_output(["addr2line", "-a", "-f", "-i", "-e", str(image["symbols"])],
                                     input="".join(f"{a:x}\n" for a in ordered), text=True, timeout=90)
    result = {}
    for line in output.splitlines():
        if re.fullmatch(r"0x[0-9a-f]+", line):
            address = int(line, 16)
            result[address] = []
        else:
            result[address].append(line)
    require(list(result) == ordered and all(len(value) % 2 == 0 for value in result.values()),
            "addr2line response does not match observed addresses")
    return {address: list(zip(rows[::2], rows[1::2], strict=True)) for address, rows in result.items()}


def object_symbols(objects, names):
    evidence = defaultdict(set)
    for path, member in objects:
        elf = ELF(path)
        try:
            for fn in elf.symbols(wanted=names) or []:
                if fn.type == 2 and fn.size > 0 and 0 < fn.section < len(elf.sections) and elf.sections[fn.section].flags & 4:
                    evidence[fn.name].add(member)
        finally:
            elf.data.close()
    return evidence


def coverage_rows(role, dso, records, images, objects):
    """Exact spelling with ELF extents is diagnostic and cannot discharge the existing Map or TU gate."""
    train_image, train = images[role][dso]
    target_image, target = images["A-DEF"][dso]
    train_names, release_names = name_index(train), name_index(target)
    groups = {}
    for index, events in enumerate(records, 1):
        for event in events:
            if isinstance(event, tuple):
                _, observed, inline_frames = event
                aliases = tuple(sorted({sym for row in observed["candidates"] for sym in row["aliases"]}))
                spans = tuple((v["entry_va"], v["size"]) for v in observed["candidates"])
                key = (aliases, spans, observed["address_status"])
                evidence = (observed["seq"], observed["callsite_probe_va"], inline_frames)
            else:
                key = ((event,), tuple(sorted(train_names.get(event.rsplit(";", 1)[-1], ()))), "IRPGO_NAME")
                evidence = (None, None, 0)
            groups.setdefault(key, []).append((index, *evidence))
    wanted = {alias.rsplit(";", 1)[-1] for aliases, _, _ in groups for alias in aliases}
    target_obj = object_symbols(objects["A-DEF"][dso], wanted)
    train_obj = object_symbols(objects.get(role, {}).get(dso, []), wanted)
    train_lines = addr_lines(train_image, {a for _, spans, _ in groups for a, _ in spans})
    target_lines = addr_lines(target_image, {a for name in wanted for a, _ in release_names.get(name, ())})
    measurements, private = [], []
    known, matched = set(), set()
    totals = Counter()
    for (aliases, spans, source), occurrences in sorted(groups.items()):
        names = {alias.rsplit(";", 1)[-1] for alias in aliases}
        endpoints = sorted(name for name in names if name.startswith("llvm."))
        target_spans = {pair for name in names for pair in release_names.get(name, ())}
        witnessed_alias = len(names) > 1
        inline_count = sum(frames > 1 for _, _, _, frames in occurrences)
        if endpoints:
            status = "LLVM_ENDPOINT_DIAGNOSTIC"
        elif source not in ("IRPGO_NAME", "EXACT_EXTENT") or len(spans) > 1 or len(target_spans) > 1:
            status = "AMBIGUOUS" if len(spans) > 1 or len(target_spans) > 1 else "UNRESOLVED"
        elif not spans:
            status = "RELEASE_NAME_WITHOUT_TRAINING_OUTLINE" if target_spans else "UNMATCHED_NO_OUTLINE"
        elif not target_spans:
            status = "TRAINING_ONLY_EXACT_NAME"
        else:
            status = "ELF_EXACT_ALIAS_EXTENT" if witnessed_alias else "ELF_EXACT_NAME"
        if len(spans) == 1:
            lo, length = spans[0]
            known.add((lo, lo+length))
            if status in ("ELF_EXACT_NAME", "ELF_EXACT_ALIAS_EXTENT"):
                matched.add((lo, lo+length))
        totals[status] += 1
        totals["inline_observations_from_shared_jsonl"] += inline_count
        totals["observations"] += len(occurrences)
        totals["unknown_training_size_identities"] += len(spans) != 1
        name_id = digest(json.dumps([role, dso, aliases, spans], separators=(",", ":")).encode())
        tr = [dict(address=a, size=n, source_frames=train_lines.get(a, [])) for a, n in spans]
        rel = [dict(address=a, size=n, source_frames=target_lines.get(a, [])) for a, n in sorted(target_spans)]
        owners = sorted({p for name in names for p in target_obj[name]})
        training_owners = sorted({p for name in names for p in train_obj[name]})
        public = (role, dso, name_id, len(occurrences), status, int(witnessed_alias), inline_count,
                  spans[0][1] if len(spans) == 1 else "UNKNOWN", len(target_spans), len(training_owners), len(owners),
                  "BLOCKED_MAP_OR_TRAINING_OBJECTS")
        measurements.append(public)
        private.append((*public, json.dumps(aliases), json.dumps(tr), json.dumps(rel), json.dumps(training_owners),
                        json.dumps(owners), json.dumps(occurrences), json.dumps(endpoints)))
    totals["identities"] = len(groups)
    totals["known_training_bytes"] = sum(b-a for a, b in combine_ranges(known))
    totals["matched_known_training_bytes"] = sum(b-a for a, b in combine_ranges(matched))
    totals["verified_release_inline_only"] = 0
    totals["admitted_strict"] = 0
    return measurements, private, totals


MAPPING = ("training", "dso", "diagnostic_identity_sha256", "observations", "diagnostic_status", "source_alias_group",
           "shared_dwarf_inline_events", "known_training_extent_bytes", "release_elf_candidate_extents",
           "training_et_rel_candidate_objects", "release_et_rel_candidate_objects", "admission")
COVERAGE = ("identities", "observations", "ELF_EXACT_NAME", "ELF_EXACT_ALIAS_EXTENT", "TRAINING_ONLY_EXACT_NAME",
            "AMBIGUOUS", "UNRESOLVED", "RELEASE_NAME_WITHOUT_TRAINING_OUTLINE", "UNMATCHED_NO_OUTLINE",
            "LLVM_ENDPOINT_DIAGNOSTIC", "inline_observations_from_shared_jsonl", "verified_release_inline_only",
            "unknown_training_size_identities", "known_training_bytes", "matched_known_training_bytes", "admitted_strict")


def tsv(path, header, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--autofdo-repo", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    repo, out = args.autofdo_repo.resolve(), protected_output(args.out)
    files = load_assets(repo)
    parser = m6_parser(repo)
    images = get_images(repo, parser, files)
    closures, objects = local_closures(repo, files)
    out.mkdir(mode=0o700)
    with TemporaryDirectory(dir=out) as scratch:
        entry, entry_proof = entry_sources(repo, parser, files, Path(scratch), images)
        temporal, temporal_proof = temporal_sources(repo, files, Path(scratch), images)
    all_rows, all_private, summary = [], [], []
    for role in ("C_E", "C_A", "C_U"):
        for dso in DSOS:
            records = ([names for _, names in temporal[dso]] if role == "C_U"
                       else [[evt for evt in run if evt[0] == dso] for run in entry[role]])
            rows, private, counts = coverage_rows(role, dso, records, images, objects)
            all_rows.extend(rows)
            all_private.extend(private)
            known = counts["known_training_bytes"]
            share = f"{100 * counts['matched_known_training_bytes']/known:.4f}" if known else "UNKNOWN"
            summary.append((role, dso, *(counts[k] for k in COVERAGE), share))
    for role, report in entry_proof.items():
        report["diagnostic_identity_projection_sha256"] = canonical_sha([row for row in all_rows if row[0] == role])
    tsv(out/"IDENTITY_MAPPING.tsv", MAPPING, all_rows)
    tsv(out/"PRIVATE_IDENTITY_MAPPING.tsv", (*MAPPING, "source_names", "training_extent_line_frames",
        "release_extent_line_frames", "training_object_paths", "release_object_paths", "source_occurrences", "llvm_endpoints"),
        all_private)
    tsv(out/"COVERAGE.tsv", ("training", "dso", *COVERAGE, "diagnostic_known_byte_coverage_pct"), summary)
    write_json(out/"ASSET_ADMISSION.json", {
        "shared_commit": COMMIT, "shared_asset_count_excluding_checksum_file": len(files)-1,
        "shared_sha256sums_sha256": digest(files["SHA256SUMS"]), "checked_training_release_elf_debug_pairs": 12,
        "entry": entry_proof, "temporal": temporal_proof, "closures": closures,
        "same_entry_inputs": {"J3_J5": "C_E_SAME_RAW_AND_DIAGNOSTIC_PROJECTION", "J4_J6": "C_A_SAME_RAW_AND_DIAGNOSTIC_PROJECTION"},
        "strict_identity_gate": "BLOCKED", "orderfiles_generated": 0,
    })


if __name__ == "__main__":
    main()
