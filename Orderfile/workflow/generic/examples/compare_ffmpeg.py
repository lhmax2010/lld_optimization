#!/usr/bin/env python3
"""Adapter and byte parity test against fresh Standalone v1.0 Generation."""
import argparse
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from core import SCHEMA
from capture import COLLECTION, EXTERNAL, index_map, record
from identity import image, parse_map
from provenance import command, descriptor, need, read, sha, write

STANDALONE = HERE.parents[1]/"standalone"
DSO = "libavcodec.so.62"


def side(work, source, elf, link_map):
    symbols = []
    seen = set()
    for row in parse_map(link_map.read_text()).values():
        if row.output != ".text" or not row.size:
            continue
        label = row.input.rsplit(":(", 1)[0]
        if label in seen:
            continue
        seen.add(label)
        obj = (work/label).resolve()
        if not obj.is_relative_to(work/"libavcodec"):
            obj = (Path("/")/label).resolve()
        if not obj.is_relative_to(work/"libavcodec") or obj.suffix != ".o":
            continue
        # The frozen Standalone helper resolves the captured .d prerequisite.
        from evidence import object_tu
        tu = object_tu(source, work, obj)
        if tu:
            symbols.append({"map_label": label, "object": descriptor(obj), "tu": {
                "cwd": str(work), "id": tu, "source": descriptor(source/tu),
                "depfile": descriptor(obj.with_suffix(".d"))}})
    return {"build_id": image(elf, 3)[0], "elf": descriptor(elf), "map": descriptor(link_map), "objects": symbols}


def ffmpeg_oracle(plan, source, replay):
    reference = read(source/"results/summary.json")["oracle"]
    for variant in ("baseline", "ordered"):
        folder = replay/variant
        codec = folder/DSO
        env = {**plan.host_env("release", folder), "LD_DEBUG": "libs"}
        for clip, expected in reference.items():
            output, log = folder/(clip+".yuv"), folder/(clip+".loader.log")
            plan.decode("release", source/"media"/(clip+".m2v"), output, env, log)
            loaded = re.findall(r"calling init:\s+(\S+/libavcodec\.so\.62)\s*$", log.read_text(), re.M)
            need(len(loaded) == 1 and Path(loaded[0]).resolve() == codec.resolve(), "wrong FFmpeg replay DSO loaded")
            need(output.stat().st_size == expected["bytes"] and sha(output) == expected["i420_sha256"],
                 "FFmpeg replay differs from the existing I420 oracle")
    return reference


def compare(source, out, allow_new_inputs):
    sys.path.insert(0, str(STANDALONE))
    from check_freeze import RetainedInputs

    out.mkdir(parents=True)
    frozen = read(STANDALONE/"evidence/RUN_RECEIPT.json")
    profiles = source/"profiles/merged"
    raw_dir = source/"profiles/raw"
    training, release = source/"build/training", source/"build/release"
    baseline = source/"results/baseline"
    src = source/"source/ffmpeg-8.0.1"
    llvm = Path(read(source/"workspace.json")["llvm_dir"])
    pinned = profiles/"libavcodec.profdata"
    actual = read(source/"workspace.json")
    need(actual["version"] == "8.0.1" and actual["source_sha256"] == frozen["source_and_tools"]["source_sha256"],
         "expected upstream FFmpeg 8.0.1")
    baselink = read(baseline/"link.json")
    need(sha(pinned) == read(profiles/"manifest.json")["sha256"]
         and sha(baseline/DSO) == baselink["elf_sha256"] and sha(baseline/"link.map") == baselink["map_sha256"]
         and sha(release/"codec-repro.tar") == read(release/"build.json")["link_evidence_sha256"],
         "local Standalone receipts differ from their artifacts")
    if not allow_new_inputs:
        need(frozen["merged"]["sha256"] == sha(pinned)
             and frozen["baseline_link"]["elf_sha256"] == sha(baseline/DSO)
             and frozen["baseline_link"]["map_sha256"] == sha(baseline/"link.map")
             and frozen["builds"]["release"]["link_evidence_sha256"] == sha(release/"codec-repro.tar"),
             "retained inputs do not match the archived frozen FFmpeg evidence")
    plan = {"schema": SCHEMA, "dso_name": DSO,
            "tools": {"llvm_profdata": descriptor(llvm/"bin/llvm-profdata"), "lld": descriptor(llvm/"bin/ld.lld")},
            "training": side(training, src, training/"libavcodec"/DSO, training/"codec.map"),
            "release": {**side(release, src, baseline/DSO, baseline/"link.map"),
                        "closure": descriptor(release/"codec-repro.tar")},
            "identity_proofs": {"training_root": str(training), "release_root": str(release)}}
    if not allow_new_inputs:
        plan["identity_proofs"]["reference"] = descriptor(STANDALONE/"evidence/freeze/INLINE_ONLY_PROOF.json")
    capture_receipt = raw_dir/"manifest.json"
    collection_id = "standalone-retained-"+sha(capture_receipt)
    inputs = []
    for row in read(capture_receipt)["profiles"]:
        raw = raw_dir/row["path"]
        need(sha(raw) == row["sha256"], "retained raw differs from its collection lock")
        existing_name_pid = raw.stem.rsplit("-", 1)[1]
        need(existing_name_pid.isdecimal(), "retained runtime filename has no process ID")
        capture = record(llvm/"bin/llvm-profdata", raw, row["build_id"], collection_id, str(row["run"]),
                         "runtime-filename-pid:"+existing_name_pid, row["scenario"])
        inputs.append({**capture, "origin_evidence": [descriptor(capture_receipt),
                       descriptor(source/"logs"/f"collect-{row['scenario']}.log")]})
    collection = out/"collection.json"
    write(collection, {"schema": COLLECTION, "source": EXTERNAL, "collection_id": collection_id,
                       "build_id": plan["training"]["build_id"], "records": inputs})
    index = out/"index.json"
    write(index, index_map(collection, pinned, inputs))
    v1 = out/"fresh-standalone"
    v1.mkdir()
    shutil.copyfile(source/"workspace.json", v1/"workspace.json")
    for item in ("profiles/merged", "results/baseline"):
        shutil.copytree(source/item, v1/item, symlinks=True)
    old = RetainedInputs(source, v1)
    for method in ("llvm-bp", "google"):
        old.options.strategy = method
        old.generate()
        keep = out/f"standalone-{method}"
        shutil.copytree(old.order_dir, keep)
    result = {}
    for method in ("llvm-bp", "google"):
        config, work = out/f"{method}.json", out/f"generic-{method}"
        profile = {"format": "profraw", "collection": descriptor(collection)}
        if method == "google":
            profile.update(format="profdata", indexed=descriptor(pinned), index=descriptor(index))
        write(config, {**plan, "strategy": method, "profile": profile})
        for step in ("generate", "replay", "verify"):
            print(command([sys.executable, "-B", HERE.parent/"core.py", step, "--manifest", config, "--out", work]).stdout.strip())
        generated = work/"generation"
        standalone = out/f"standalone-{method}"
        parity = {key: "BYTE_IDENTICAL" if (generated/generic).read_bytes() == (standalone/original).read_bytes()
                  else "STABLE_TIE_BREAK_DIFFERS"
                  for key, generic, original in (("native_order", "native.order", "libavcodec.native.order"),
                                                ("release_order", "release.order", "libavcodec.order"))}
        need(method != "llvm-bp" or set(parity.values()) == {"BYTE_IDENTICAL"}, "LLVM BP parity differs")
        old_identity = {tuple(line.split("\t")[:2]) for line in (standalone/"identity.tsv").read_text().splitlines()[1:]
                        if line.split("\t")[2] == "INCLUDED"}
        new_identity = {tuple(line.split("\t")[:2]) for line in (generated/"identity.tsv").read_text().splitlines()[1:]
                        if line.split("\t")[2] == "INCLUDED"}
        need(old_identity == new_identity, "original exact-outline bindings differ")
        generation = read(generated/"generation.json")
        old_receipt = read(standalone/"manifest.json")
        need(generation["profile"]["profile_sha256"] == old_receipt["profile_sha256"], "merged Profile bytes differ")
        oracle = ffmpeg_oracle(old, source, work/"replay")
        result[method] = {"function_oracle": oracle, **parity, "identity_outline_set": "EXACT",
                          "output_sha256": generation["outputs"], "capture": generation["profile"],
                          "generator": generation["generator"], "repeat": generation["repeat"],
                          "standalone_manifest_sha256": sha(standalone/"manifest.json"),
                          "generic_manifest_sha256": sha(generated/"generation.json"),
                          "coverage": generation["coverage"], "layout": read(work/"replay/layout.json"),
                          "trace_sequence_sha256": generation["profile"]["trace_sequence_sha256"]}
    write(out/"receipt.json", {"status": "PASS", "modes": result, "profile_sha256": sha(pinned),
                              "raw_sha256": [row["raw_profile_sha256"] for row in inputs],
                              "release_closure_sha256": plan["release"]["closure"]["sha256"],
                              "training_build_id": plan["training"]["build_id"],
                              "release_build_id": plan["release"]["build_id"],
                              "standalone_baseline": "29c0414f78dafceeaa00bbe2048be5bc23ba99db",
                              "input_selection": "NEW_STANDALONE_INPUTS" if allow_new_inputs else "FROZEN_STANDALONE_INPUTS",
                              "function_test": "PASS_LOADED_CODEC_AND_EXISTING_I420_ORACLE"})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--standalone-work", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--new-inputs", action="store_true", help="allow a new verified Standalone v1.0 workspace")
    args = cli.parse_args()
    compare(args.standalone_work.resolve(), args.out.resolve(), args.new_inputs)
