"""Bind REAL runs to the fixed M6 shared Git tree; preserve each run's source identity."""
from collections import defaultdict
from pathlib import Path

from shared import DSOS, require

SCENARIO = "BBB-720p-cold-60-frames"
ROLE = {"ENTRY_NON_AUTOFDO": "C_E", "ENTRY_AUTOFDO": "C_A", "NATIVE_TEMPORAL": "C_U"}


def real_assets(repo):
    from admission.audit import load_assets, rd
    files = load_assets(repo)
    return files, rd(files, "objects/publication-identity.json"), rd(files, "objects/build-settings.json")


def materialize(files, scratch, name, digest):
    from admission.audit import digest as sha
    payload = files[name]
    require(sha(payload) == digest, "shared raw source SHA mismatch")
    path = scratch / Path(name).name
    require(not path.exists(), "shared source file reused across runs")
    path.write_bytes(payload)
    return {"path": str(path), "sha256": digest}


def ordered_runs(records, label):
    seen, refs, source = set(), set(), set()
    for row in records:
        require(type(row["run"]) is int and row["run"] not in seen and row["process_ref"] not in refs
                and row["raw"] not in source, f"{label}: duplicate run, process, or source")
        seen.add(row["run"])
        refs.add(row["process_ref"])
        source.add(row["raw"])
    require(seen == set(range(1, 11)), f"{label}: missing or extra run")
    return sorted(records, key=lambda row: row["run"])


def entry_specs(files, scratch, role, training, classification):
    from admission.audit import rd
    index, providers = (rd(files, path)[role] for path in ("entry/runs.json", "entry/providers.json"))
    observed = {bid for bid, value in providers.items() if value["observed"]}
    target = {row["build_id"] for row in training.values()}
    require(len(observed) == 7 and len(target) == 3 and target <= observed, "Entry provider closure differs")
    runs = []
    for row in ordered_runs(index, role):
        ref = f"{role}-{row['run']:02}"
        require(row["process_ref"] == ref and row["raw"] == f"entry/raw/{role}/{ref}.entry"
                and Path(row["source"]).name == Path(row["raw"]).name
                and row["late_callbacks"] == 0, "Entry source run or captured late count differs")
        runs.append({"id": ref, "run": str(row["run"]), "process": row["process_ref"], "scenario": SCENARIO,
                     "classification": classification, "format": "M6_ENTRY_TSV",
                     "input": materialize(files, scratch, row["raw"], row["source_sha256"]),
                     "expected_records": row["records"], "weight": 1,
                     "weight_provenance": "DECLARED_EXPERIMENT_WEIGHT",
                     "non_target_build_ids": sorted(observed - target), "asset_member": row["raw"]})
    return runs


def native_specs(files, scratch, training, classification):
    from admission.audit import rd
    index = rd(files, "temporal/manifest.json")
    runs, paths, by_pid = defaultdict(dict), {}, defaultdict(set)
    for row in index["raw"]:
        name = Path(row["file"]).name
        require(row["file"] == f"temporal/raw/{name}" and Path(row["source"]).name == name
                and type(row["run"]) is int and type(row["pid"]) is int and row["pid"] > 0
                and name == f"C_U-{row['run']:02}.{row['module_pool']}-{row['pid']}.profraw"
                and name not in paths and row["build_id"] not in runs[row["run"]], "C_U source closure differs")
        paths[name] = row
        runs[row["run"]][row["build_id"]] = row
        by_pid[row["run"]].add(row["pid"])
    require(set(runs) == set(range(1, 11)) and all(len(ids) == 7 for ids in runs.values())
            and len({frozenset(ids) for ids in runs.values()}) == 1
            and all(len(v) == 1 for v in by_pid.values()), "C_U run, process or provider count differs")
    result = {}
    for group in index["merged"]:
        dso = "lib" + group["dso"]
        require(dso in DSOS and dso not in result and group["trace_count"] == len(group["input_files"]) == 10,
                "C_U target group missing or repeated")
        expected = training[dso]["build_id"]
        specs = []
        for run, filename in enumerate(group["input_files"], 1):
            row = runs[run][expected]
            require(paths[filename] == row, "C_U trace order or Build ID differs")
            source = materialize(files, scratch, row["file"], row["sha256"])
            specs.append({"classification": classification, "synthetic_profile": False,
                          "format": "PROFRAW", "origin": "NATIVE_LLVM_TEMPORAL", "input": source,
                          "trace_origins": [{"id": f"C_U-{run:02}", "run": str(run), "process": str(row["pid"]),
                                             "scenario": SCENARIO, "asset_member": row["file"]}]})
        result[dso] = specs
    require(set(result) == set(DSOS), "missing C_U target provider")
    return result




def source_roots(seals):
    """Read the GBS source root from frozen FFmpeg link-member names."""
    roots = set()
    for short, seal in seals.items():
        for row in seal["members"]:
            prefix, marker, _ = row["path"].partition("/ffmpeg-8.0.1/")
            if marker and row["elf_type"] == "ET_REL":
                require(prefix.startswith(short + "/"), "wrong sealed source root owner")
                roots.add(prefix[len(short):] + "/ffmpeg-8.0.1")
    require(len(roots) == 1, "fixed build has no unique source root")
    # The fixed Tizen RPM debuginfo rewrite is present in all four avformat debug ELFs.
    # The logical source path after the root must remain exact.
    return sorted(roots | {"/usr/src/debug/ffmpeg-8.0.1-1.arm"})
