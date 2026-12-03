"""Bind the LLVM-only experiment to the retained Phase 3 SDK, source scope and Release."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

PHASE3 = Path(__file__).resolve().parents[2] / "research/phase3"
sys.path.insert(0, str(PHASE3 / "h1_real"))
from run_h1 import context


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def check(value, reason):
    if not value:
        raise ValueError(reason)


def verify(args):
    freeze = read(Path(__file__).with_name("g0.json"))
    parent, sdk = args.training.resolve(), args.sdk.resolve()
    original = parent / "g0.json"
    for path, key in ((original, "phase3_training_capture_sha256"),
                      (parent / "build.log","phase3_training_build_log_sha256"),
                      (parent / "dso-link.jobs","phase3_training_link_jobs_sha256")):
        check(sha(path) == freeze[key], f"original training input changed: {path.name}")
    design = read(original)
    check(design["source_commit"] == freeze["training_source_commit"] and design["version"] == "8.0.1",
          "wrong FFmpeg source")
    hashes = design["tools_and_fixture_sha256"]
    source = (parent/"build/src").resolve()
    tools = {
        "cc": PHASE3/"evidence/3.2b1/bin/cc", "clang-22": sdk/"sysroot/usr/bin/clang-22",
        "ld.lld": sdk/"sysroot/usr/bin/ld.lld", "llvm-profdata": sdk/"sysroot/usr/bin/llvm-profdata",
        "libclang_rt.profile-arm.a": sdk/"resource/lib/linux/libclang_rt.profile-arm.a",
        "qemu-arm-static": Path(shutil.which("qemu-arm-static")),
    }
    for key, path in tools.items():
        check(sha(path) == hashes[key], f"pinned tool changed: {key}")
    selected = read(PHASE3/"evidence/3.2b1r/rebuild-receipt.json")
    source_inputs = {arg[4:] for job in selected["compile_argv"].values() for arg in job
                     if arg.startswith("src/") and arg.endswith(".c")}
    check(len(source_inputs) == 93, "training C source scope changed")
    for relative in source_inputs:
        check((source / relative).is_file(), f"missing training source: {relative}")
    seed = {name: sha(source/name) for name in sorted(source_inputs)}
    for name, record in design["training"].items():
        check(sha(parent/"collection"/name) == record["stream_sha256"]
              and sha(parent/"collection"/f"{name}.yuv") == record["decoded_i420_sha256"], f"training fixture changed: {name}")
    check(list(design["training"]) == freeze["scenes"] and "CABASTBR3_Sony_B.jsv" not in design["training"],
          "training scenarios changed")
    control, files, _, _, _, _ = context(args.retained.resolve(), args.baseline.resolve())
    check(sha(args.retained/"g0/link-input-lock.json") == freeze["release_inputs_sha256"],
          "original Release lock changed")
    summary = {"status":"PASS", "training_TUs":len(seed), "training_input_sha256":seed,
               "compile_recipe_sha256":sha(parent/"build.log"), "release_locked_files":len(files),
               "tool_hashes":{key:sha(path) for key,path in tools.items()}, "host_release_LLD_sha256":sha(Path(control["tool_wrapper"][-1])),
               "frozen_policy_sha256":sha(Path(__file__).with_name("g0.json"))}
    args.out.write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("training","sdk","retained","baseline","out"):
        parser.add_argument("--"+key,required=True,type=Path)
    verify(parser.parse_args())
