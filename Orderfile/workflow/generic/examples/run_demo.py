#!/usr/bin/env python3
"""Build an original two-TU DSO, collect real traces and verify a functional holdout."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from core import SCHEMA, dso_filename
from capture import COLLECTION, DIRECT, FIELDS, OBSERVATION, index_map, process_start, record
from identity import image
from provenance import command, descriptor, need, read, sha, write
from replay import link, unpack
from temporal import traces_from_show

SCENARIOS = (("train-east", "east", 4, "19"), ("train-west", "west", 7, "36"),
             ("held-out", "held-out", 9, "46 34"))


def phase(stage, manifest, out):
    return command([sys.executable, "-B", HERE.parent/"core.py", stage, "--manifest", manifest,
                    "--out", out]).stdout.strip()


def collect_runs(driver, dso, scenarios, raw_root, profdata, build_id, *, launcher=()):
    raw_root.mkdir()
    token = uuid4().hex
    records = []
    for index, (label, route, number, expected) in enumerate(scenarios, 1):
        env = {k:v for k,v in os.environ.items() if k not in ("LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "LD_DEBUG")}
        env["LLVM_PROFILE_FILE"] = str(raw_root/f"{label}-%b-%p.profraw")
        with subprocess.Popen([*launcher, driver, dso, route, str(number)], env=env, stdout=subprocess.PIPE, text=True) as proc:
            ticks = process_start(proc.pid)
            stdout, _ = proc.communicate()
            need(proc.returncode == 0 and stdout.strip() == expected, "training functional expectation failed")
        path, = raw_root.glob(f"{label}-*-{proc.pid}.profraw")
        row = record(profdata, path, build_id, token, str(index), f"{proc.pid}:{ticks}", label)
        obs = raw_root/f"{label}.observation.json"
        write(obs, {"schema": OBSERVATION, "record": {k: row[k] for k in FIELDS},
                    "pid": proc.pid, "start_ticks": ticks, "raw_name": path.name})
        records.append({**row, "observation": descriptor(obs)})
    receipt = raw_root/"collection.json"
    write(receipt, {"schema": COLLECTION, "source": DIRECT, "collection_id": token,
                    "build_id": build_id, "records": records})
    return receipt, records


def build_demo(work, llvm, name, roots, *, training_inline=False):
    name = dso_filename(name)
    work.mkdir(parents=True)
    paths = [work/value for value in roots]
    source, train, release = paths
    need(all(path.resolve().is_relative_to(work) for path in paths) and len(set(paths)) == 3,
         "demo roots must be distinct paths beneath the work directory")
    for path in paths:
        path.mkdir(parents=True)
    inputs = ["east.c", "west.c"]
    for fn in (*inputs, "driver.c"):
        original = HERE/"training_inline_east.c" if training_inline and fn == "east.c" else HERE/fn
        shutil.copyfile(original, source/fn)
    clang, lld, profdata = (llvm/"bin"/key for key in ("clang", "ld.lld", "llvm-profdata"))
    driver = work/"oracle"
    command([clang, "--no-default-config", source/"driver.c", "-o", driver, "-ldl"])
    closure = release/"inputs.tar"
    records = {}
    for role, objdir in (("training", train), ("release", release)):
        objects = []
        trace_flags = ["-fprofile-generate", "-ftemporal-profile"] if role == "training" else []
        inline_flags = ["-DTRAIN", "-mllvm", "-disable-preinline"] if training_inline and role == "training" else []
        for fn in inputs:
            src = source/fn
            obj, deps = objdir/(src.stem+".o"), objdir/(src.stem+".d")
            command([clang, "--no-default-config", "-O2", "-g", "-fPIC", "-ffunction-sections",
                     "-funique-internal-linkage-names", *trace_flags, *inline_flags,
                     "-MMD", "-MF", deps, "-MT", obj, "-c", src, "-o", obj])
            objects.append({"map_label": str(obj) if role == "training" else str(obj).lstrip("/"),
                            "object": descriptor(obj), "tu": {"id": fn, "cwd": str(objdir),
                            "source": descriptor(src), "depfile": descriptor(deps)}})
        target, map_path = objdir/name, objdir/"link.map"
        control = f"-Wl,-Map={map_path},--no-demangle" if role == "training" else f"-Wl,--reproduce={closure}"
        command([clang, "--no-default-config", f"--ld-path={lld}", *trace_flags, "-shared",
                 f"-Wl,-soname,{name},--build-id=sha1,--icf=none,--call-graph-profile-sort=none",
                 control, *[row["object"]["path"] for row in objects], "-o", target])
        bid, _ = image(target, 3)
        if role == "release":
            with TemporaryDirectory(dir=work) as scratch:
                temp = Path(scratch)
                stub = {"objects": {row["map_label"]: row["object"] for row in objects}}
                root, _ = unpack(closure, temp/"closure", stub)
                baseline = link(lld, root, temp/"baseline", name)
                need(baseline["elf_sha256"] == sha(target), "original Release differs from baseline replay")
                shutil.copyfile(temp/"baseline/link.map", map_path)
        records[role] = {"elf": descriptor(target), "map": descriptor(map_path), "build_id": bid, "objects": objects}
    records["release"]["closure"] = descriptor(closure)
    collection, profiles = collect_runs(driver, train/name, SCENARIOS[:2], work/"raw", profdata,
                                        records["training"]["build_id"])
    need(len({p["trace_sequence_sha256"] for p in profiles}) == 2, "training routes did not yield distinct traces")
    lengths = []
    for row in profiles:
        _, traces = traces_from_show(command([profdata, "show", "--binary-ids", "--temporal-profile-traces",
                                              row["raw"]["path"]]).stdout)
        lengths.append(len(traces[0][1]))
    native_index = work/"native.profdata"
    command([profdata, "merge", "--num-threads=1", "--temporal-profile-trace-reservoir-size=2",
             f"--temporal-profile-max-trace-length={max(lengths)}",
             *(row["raw"]["path"] for row in profiles), "-o", native_index])
    index = work/"indexed-traces.json"
    write(index, index_map(collection, native_index, profiles))
    manifest = {"schema": SCHEMA, "dso_name": name,
                "tools": {"llvm_profdata": descriptor(profdata), "lld": descriptor(lld)}, **records}
    if training_inline:
        manifest["identity_proofs"] = {"training_root": str(source), "release_root": str(source)}
    results = {}
    for strategy, encoding in (("llvm-bp", "profraw"), ("google", "profdata")):
        profile = {"format": encoding, "collection": descriptor(collection)}
        if encoding == "profdata":
            profile.update(indexed=descriptor(native_index), index=descriptor(index))
        job = {**manifest, "strategy": strategy, "profile": profile}
        config, out = work/f"{strategy}.json", work/strategy
        write(config, job)
        for stage in ("generate", "replay", "verify"):
            print(phase(stage, config, out))
        oracle = {}
        for side in ("baseline", "ordered"):
            elf = out/"replay"/side/name
            answers = {}
            for scenario, route, number, expected in SCENARIOS:
                actual = command([driver, elf, route, number]).stdout.strip()
                need(actual == expected, f"wrong oracle value {side}/{scenario}")
                answers[scenario] = actual
            oracle[side] = answers
        proof = read(out/"generation/generation.json")
        results[strategy] = {"coverage": proof["coverage"], "outputs": proof["outputs"],
                             "profile_sha256": proof["profile"]["profile_sha256"],
                             "trace_sequence_sha256": proof["profile"]["trace_sequence_sha256"],
                             "oracle": oracle, "layout": read(out/"replay/layout.json")}
    need(len({r["trace_sequence_sha256"] for r in results.values()}) == 1,
         "strategies consumed different training data")
    write(work/"receipt.json", {"status": "PASS", "dso": name, "source_directory": roots[0],
                              "training_objects_directory": roots[1], "release_objects_directory": roots[2],
                              "training_build_id": records["training"]["build_id"],
                              "release_build_id": records["release"]["build_id"],
                              "raw_sha256": [p["raw_profile_sha256"] for p in profiles],
                              "tool_hashes": {key: record["sha256"] for key, record in manifest["tools"].items()},
                              "strategies": results, "runtime_performance": "NOT_MEASURED"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llvm-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--dso-name", default="libroutecraft.so")
    parser.add_argument("--source-root", default="language")
    parser.add_argument("--training-root", default="instrumented-units")
    parser.add_argument("--release-root", default="production-units")
    args = parser.parse_args()
    build_demo(args.work_dir.resolve(), args.llvm_dir.resolve(), args.dso_name,
               (args.source_root, args.training_root, args.release_root))
