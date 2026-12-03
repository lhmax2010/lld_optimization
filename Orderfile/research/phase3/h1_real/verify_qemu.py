#!/usr/bin/env python3
"""Run the retained 142-frame oracle and a separate dlopen/dlclose lifecycle probe."""

import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re
import subprocess

from run_h1 import PHASE3, write_json
from freeze_inputs import ELF, hash_file, require
from simulate import read_json, read_tsv, write_tsv

ORACLE = PHASE3 / "evidence/3.2b2b/oracle"
UTIL_SHA = "49b20f4281062f1ec3d9b825321976b26ebbb47026a69fe826f568c8295c4966"


def codec_path(work, group, artifact):
    directory = work / "qemu" / group
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "libavcodec.so.62"
    if path.is_symlink():
        require(path.resolve() == artifact, f"unexpected {group} DSO symlink")
    else:
        path.symlink_to(artifact)
    return path


def qemu(sysroot, library, binary, args, out, *, debug=False, opens=False):
    command = ["qemu-arm-static", "-cpu", "cortex-a15", "-L", str(sysroot), str(binary), *map(str, args)]
    guest_env = f"LD_LIBRARY_PATH={library}"
    if debug:
        guest_env += ",LD_DEBUG=files"
    if opens:
        command = ["strace", "-f", "-qq", "-e", "trace=openat", "-o", str(out.with_suffix(".opens")), *command]
    with out.with_suffix(".stdout").open("wb") as stdout, out.with_suffix(".stderr").open("wb") as stderr:
        return subprocess.run(command, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin", "QEMU_SET_ENV": guest_env},
                              stdout=stdout, stderr=stderr, timeout=45, check=True)


def lifecycle(sysroot, util, binary, codecs, work):
    result = {}
    for group, path in codecs.items():
        out = path.parent / "lifecycle"
        qemu(sysroot, f"{path.parent}:{util.parent}", binary, (path,), out, debug=True)
        probe = out.with_suffix(".stdout").read_text().splitlines()
        expected = [line for n in (1, 2) for line in
                    (f"cycle={n} opened=1 api=PASS", f"cycle={n} closed=1 link_map_absent=1")]
        expected.append("cycle=3 opened=1 api=PASS finalize_at_exit=1")
        require(probe == expected, f"{group}: lifecycle output mismatch")
        trace = out.with_suffix(".stderr").read_text()
        events = [item[1] for line in trace.splitlines()
                  if (item := re.search(r"calling (init|fini):\s+(\S+)(?:\s+\[0\])?\s*$", line)) and item[2] == str(path)]
        destroyed = len(re.findall(rf"file={re.escape(str(path))} \[0\];\s+destroying link map", trace))
        require(events == ["init", "fini"] * 3 and destroyed == 2,
                f"{group}: guest loader lifecycle events differ")
        result[group] = {"explicit_close_unmaps": 2, "reloads": 2, "finalize_at_exit": True,
                         "loader_events": events, "loader_destroyed_link_maps": destroyed,
                         "probe_output": probe, "dso_sha256": hash_file(path)}
    write_json(work / "lifecycle.json", {
        "status": "PASS", "QEMU_only": True, "launcher_sha256": hash_file(binary),
        "launcher_build_id": ELF(binary).build_id,
        "launcher_source_sha256": hash_file(Path(__file__).with_name("lifecycle_probe.c")), "groups": result,
    })


def oracle(sysroot, util, harness, training, held_out, path, work):
    old = read_json(ORACLE / "oracle-results.json")
    require(hash_file(harness) == old["harness_sha256"], "decoder harness differs from frozen oracle")
    refs = defaultdict(list)
    for row in read_tsv(ORACLE / "oracle-frames.tsv"):
        if row["group"] == "R-E1":
            require(row["expected_sha256"] == row["output_sha256"], "invalid frozen oracle")
            refs[row["sample"]].append(row)
    report = {}
    rows = [("sample", "display_frame", "i420_bytes", "expected_sha256", "R-H1_sha256")]
    for sample, spec in old["groups"]["R-E1"]["cases"].items():
        fixture = (held_out if sample.startswith("CAB") else training) / sample
        require(hash_file(fixture) == spec["input_sha256"], f"changed oracle bitstream: {sample}")
        width, height = spec["dimensions"]
        output = path.parent / f"{sample}.yuv"
        log = path.parent / f"decode-{sample}.log"
        qemu(sysroot, f"{path.parent}:{util.parent}", harness,
             (fixture, output, 1, width, height, spec["stream_video_delay"]), log, opens=True)
        stdout = log.with_suffix(".stdout").read_text().splitlines()
        require(stdout == [f"libavcodec={path}", f"frames={spec['frames']} requested_threads=1 active_thread_type=0"],
                f"wrong target DSO or frame count: {sample}")
        observed = log.with_suffix(".opens").read_text().splitlines()
        for loaded in (path, util):
            require(any(f'"{loaded}"' in ln and re.search(r" = \d+$", ln) for ln in observed),
                    f"missing successful DSO open evidence: {loaded.name}")
        require(not log.with_suffix(".stderr").stat().st_size, f"unexpected decoder diagnostics: {sample}")
        data = output.read_bytes()
        size = width * height * 3 // 2
        require(len(data) == spec["frames"] * size and sha256(data).hexdigest() == spec["raw_i420_sha256"],
                f"aggregate decoded output mismatch: {sample}")
        require(len(refs[sample]) == spec["frames"], f"frozen oracle frame count mismatch: {sample}")
        for i, original in enumerate(refs[sample]):
            actual = sha256(data[i*size:(i+1)*size]).hexdigest()
            require(original["expected_sha256"] == actual and int(original["display_frame"]) == i+1 and
                    int(original["i420_bytes"]) == size, f"frame mismatch: {sample} frame {i+1}")
            rows.append((sample, i+1, size, original["expected_sha256"], actual))
        report[sample] = spec
    require(len(rows) == 143, "142-frame oracle scope changed")
    write_tsv(work / "oracle-frames.tsv", rows)
    write_json(work / "qemu-oracle.json", {
        "status": "PASS", "total_frames": len(rows) - 1, "QEMU_only": True,
        "harness_sha256": hash_file(harness), "loaded_libavutil_sha256": hash_file(util),
        "loaded_dso_sha256": hash_file(path), "loaded_dso_build_id": ELF(path).build_id,
        "cases": report,
    })


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("retained", "baseline", "work", "harness", "training", "held-out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--lifecycle-probe", type=Path)
    args = cli.parse_args()
    config = read_json(args.retained / "g0/experiment.json")
    work = args.work.resolve()
    require(read_json(work / "static.json")["status"] == "PASS", "static H1 gates incomplete")
    require(all(read_json(work / f"r{i}/hashes.json") == read_json(work / "r1/hashes.json") for i in (2, 3)),
            "H1 repeat did not pass")
    sysroot = Path(config["sysroot"])
    util = Path(config["cwd"]) / "libavutil/libavutil.so.60"
    require(hash_file(util) == UTIL_SHA, "frozen libavutil mismatch")
    artifacts = {"R-E1": args.baseline.resolve() / "r1/result.elf", "R-H1": work / "r1/result.elf"}
    codecs = {g: codec_path(work, g, p) for g, p in artifacts.items()}
    oracle(sysroot, util, args.harness.resolve(), args.training.resolve(), args.held_out.resolve(),
           codecs["R-H1"], work)
    if args.lifecycle_probe:
        lifecycle(sysroot, util, args.lifecycle_probe.resolve(), codecs, work)
        print("QEMU PASS: 142/142 I420 frames, E1 and H1 dlopen/dlclose/reload/exit", flush=True)
    else:
        print("QEMU decoder oracle PASS: 142/142 I420 frames", flush=True)


if __name__ == "__main__":
    main()
