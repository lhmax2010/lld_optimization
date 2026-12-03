#!/usr/bin/env python3
"""Replay the 93 frozen FFmpeg training C jobs with Tizen's Chrome-style bare hook."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parent
G0 = json.loads((ROOT / "evidence/g0.json").read_text())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("training", "sdk", "runtime", "output"):
        cli.add_argument("--" + key, type=Path, required=True)
    a = cli.parse_args()
    training, sdk, runtime, out = (p.resolve() for p in (a.training, a.sdk, a.runtime, a.output))
    lock_file = training / "rebuild-receipt.json"
    if sha(lock_file) != G0["training_lock_sha256"] or sha(runtime) != G0["chromium_runtime_port"]["sha256"]:
        raise ValueError("G0 training/runtime hash mismatch")
    lock = json.loads(lock_file.read_text())
    source = training / "build"
    objects = lock["direct_dso_objects"]
    jobs = lock["compile_argv"]
    if len(jobs) != 93 or len(objects) != 110 or not set(jobs) <= set(objects):
        raise ValueError("training job scope mismatch")
    original = {p: sha(source / p) for p in objects}
    for p in objects:
        expected = lock["candidate_object_sha256"].get(p, lock["baseline_input_sha256"][p])
        if original[p] != expected:
            raise ValueError(f"training object changed: {p}")
    for p in ("config.h", "config_components.h", "ffbuild/config.mak", "libavutil/libavutil.so.60",
              "libavcodec/libavcodec.ver"):
        if sha(source / p) != lock["baseline_input_sha256"][p]:
            raise ValueError(f"frozen config changed: {p}")
    build = out / "build"
    dumps = out / "dumps"
    dumps.mkdir()
    shutil.copytree(source, build, symlinks=True)
    sysroot = sdk / "sysroot"
    tools = sysroot / "usr/bin"
    guest = ["qemu-arm-static", "-cpu", "cortex-a15", "-L", str(sysroot)]
    driver = [*guest, str(tools / "clang-22"), "--no-default-config", "--target=armv7l-tizen-linux-gnueabi",
              "-march=armv7-a", "-mthumb", "-mfpu=neon", "-mfloat-abi=softfp", f"--sysroot={sysroot}",
              f"-resource-dir={sdk / 'resource'}"]
    cxx = sysroot / "usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0/include/c++"
    at = time.monotonic()
    commands = {}
    def run(argv, timeout=120, **kw):
        return subprocess.run(argv, cwd=build, check=True, capture_output=True, timeout=timeout, **kw)
    runtime_cmd = [*driver, "-x", "c++", "-std=c++17", "-O2", "-fPIC", "-fno-exceptions", "-fno-rtti",
                   "-isystem", str(cxx), "-isystem", str(cxx / "armv7l-tizen-linux-gnueabi"),
                   f'-DTIZEN_ORDERFILE_DUMP_DIR="{dumps}"', "-c", str(runtime), "-o", "runtime.o"]
    try:
        run(runtime_cmd)
    except subprocess.CalledProcessError as error:
        (out / "capture-failure.txt").write_bytes(error.stderr)
        raise
    def replay(item):
        name, argv = item
        cmd = [*driver, *argv[1:], "-finstrument-function-entry-bare"]
        commands[name] = cmd
        return run(cmd).stderr
    with ThreadPoolExecutor(max_workers=3) as pool:
        errors = list(pool.map(replay, jobs.items()))
    (out / "capture-diagnostics.txt").write_bytes(b"".join(errors))
    order = "libavcodec/libavcodec.so.62"
    (build / f"{order}.objs").write_text(" ".join([*objects, "runtime.o"]) + "\n")
    link = [*driver, f"--ld-path={tools / 'ld.lld'}", *lock["link_argv"][1:], "-ldl"]
    preview = run([*link, "-###"], text=True)
    expanded = [shlex.split(line) for line in preview.stderr.splitlines() if line.startswith(' "')]
    if len(expanded) != 1 or expanded[0][0] != str(tools / "ld.lld"):
        raise ValueError("unexpected training linker job")
    run([*guest, *expanded[0]])
    for p in objects:
        if sha(source / p) != original[p] or (p not in jobs and sha(build / p) != original[p]):
            raise ValueError(f"original or reused object changed: {p}")
    output = {"status": "PASS", "compiler_sha256": sha(tools / "clang-22"), "lld_sha256": sha(tools / "ld.lld"),
              "runtime_object_sha256": sha(build / "runtime.o"), "instrumented_dso_sha256": sha(build / order),
              "recompiled": len(jobs), "reused": len(objects) - len(jobs), "build_seconds": time.monotonic()-at,
              "compile_commands_sha256": hashlib.sha256(json.dumps(commands, sort_keys=True).encode()).hexdigest(),
              "runs": []}
    collect = training / "collection"
    base = training / "build/libavcodec/libavcodec.so.62"
    dec = collect / "decode_poc"
    for scene in G0["training_scenes"]:
        for i in (1, 2):
            existing = set(dumps.glob("*.orderdump"))
            yuv = out / f"{scene}.{i}.yuv"
            result = run([*guest, "-E", f"LD_LIBRARY_PATH={build}/libavcodec:{build}/libavutil", str(dec),
                          str(collect / scene), str(yuv), "1"], timeout=45, text=True,
                         env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
            if sha(yuv) != sha(collect / f"{scene}.yuv") or sha(base) != lock["libavcodec_sha256"]:
                raise ValueError("training decoder differs from prior I420 oracle")
            new = set(dumps.glob("*.orderdump")) - existing
            if len(new) != 1:
                raise ValueError(f"{scene}: expected one instrumented DSO dump, got {len(new)}")
            raw = new.pop()
            saved = out / f"{scene}.{i}.orderdump"
            raw.rename(saved)
            output["runs"].append({"scene": scene, "repeat": i, "dump_sha256": sha(saved),
                                   "input_sha256": sha(collect / scene), "i420_sha256": sha(yuv)})
            (out / f"{scene}.{i}.stdout").write_text(result.stdout)
    (out / "capture.json").write_text(json.dumps(output, indent=2) + "\n")
    print("Capture PASS: 93 bare TUs, 17 reused, 4 real dumps and QEMU I420 matches", flush=True)


if __name__ == "__main__":
    main()
