#!/usr/bin/env python3
"""Prepare the exact Release DSOs, matched oracle, and one common ARM timing harness."""
import argparse
import csv
import os
from pathlib import Path
import shutil
import subprocess

from generate import ARCHIVE, check, read, sha, write_json
from release import UTIL_SHA

HERE = Path(__file__).resolve().parent
ORACLE = ARCHIVE/"3.2b2b/oracle"
VARIANTS = ("A1", "A2", "E0", "E1", "G1", "S1")


def build(args, bundle):
    source = ORACLE/"decode_release.c"
    check(sha(source) == read(HERE/"policy.json")["harness_source_sha256"], "oracle source changed")
    body = source.read_text()
    edits = {
        '#include "libavutil/mem.h"': '#include "libavutil/mem.h"\n#include "device_metrics.h"',
        "    while ((rc = avcodec_receive_frame(decoder, frame)) >= 0) {":
            "    while ((rc = avcodec_receive_frame(decoder, frame)) >= 0) {\n"
            "        last_ns = now_ns();\n"
            "        if (*frames == 0) {\n"
            "            first_ns = last_ns;\n"
            "            if (sample_memory == 1) usage_memory();\n"
            "        }",
        "        for (int plane": "        if (!exec_ns) for (int plane",
        '    check(argc == 7': '    const char *timestamp = getenv("BENCH_EXEC_NS");\n'
            '    exec_ns = timestamp ? strtoull(timestamp, NULL, 10) : 0;\n'
            '    const char *sample = getenv("BENCH_MEMORY");\n'
            '    sample_memory = sample ? atoi(sample) : 0;\n'
            '    check(argc == 7',
        '    printf("libavcodec=%s\\n", lib.dli_fname);':
            '    mapped_codec = lib.dli_fname;\n'
            '    printf("libavcodec=%s\\n", mapped_codec);\n'
            '    Dl_info util;\n'
            '    check(dladdr((void *)av_mallocz, &util), "libavutil DSO");\n'
            '    printf("libavutil=%s\\n", util.dli_fname);\n'
            '    init_ns = now_ns();',
        '    check(avcodec_open2(decoder, codec, NULL) == 0, "decoder open");':
            '    check(avcodec_open2(decoder, codec, NULL) == 0, "decoder open");\n'
            '    initialized_ns = now_ns();',
        '    printf("frames=%d': '    if (sample_memory == 2) usage_memory();\n'
            '    if (exec_ns) bench_finish(frames);\n'
            '    printf("frames=%d',
    }
    for old, new in edits.items():
        check(body.count(old) == 1, f"frozen harness edit no longer applies: {old}")
        body = body.replace(old, new)
    bench = args.out/"decode_timed.c"
    bench.write_text(body)
    tools = read(HERE.parent/"llvm/evidence/g0.json")["tool_hashes"]
    cc = ARCHIVE/"3.2b1/bin/cc"
    check(sha(cc) == tools["cc"], "ARM compiler wrapper changed")
    build_dir = args.v01/"build"
    reference = args.v01/"release/baseline/r1"
    lib_dir = args.out/"build-libs"
    lib_dir.mkdir()
    (lib_dir/"libavcodec.so").symlink_to(reference/"result.elf")
    (lib_dir/"libavutil.so").symlink_to(bundle/"common/libavutil.so.60")
    for source, dest, options in (
        (bench, "decode-timed", [f"-I{HERE}", f"-I{build_dir/'src'}", f"-I{build_dir}",
                                f"-L{lib_dir}", f"-Wl,-rpath-link,{lib_dir}", "-lavcodec", "-lavutil", "-ldl"]),
        (HERE/"device_launch.c", "launch", []),
    ):
        with (args.out/f"{dest}.build.log").open("xb") as logs:
            subprocess.run([cc, "-O2", source, "-Wl,--build-id=sha1", *options, "-o", bundle/"common"/dest],
                           env=os.environ | {"TEMPORAL_SDK": str(args.sdk), "TMPDIR": str(args.out)},
                           cwd=args.out, stdout=logs, stderr=logs, check=True, timeout=90)


def long_fixture(args, bundle):
    """Generate an independent synthetic *video*, with host decode as full I420 reference."""
    path = bundle/"samples/long.h264"
    host = shutil.which("ffmpeg")
    command = [host, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
               "testsrc2=size=176x144:rate=30", "-frames:v", "1200", "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
               "-b:v", "132k", "-maxrate", "150k", "-bufsize", "300k", "-pix_fmt", "yuv420p",
               "-threads", "1", "-f", "h264", path]
    subprocess.run(command, check=True, timeout=90)
    check(path.stat().st_size < 1024**2, "long bitstream exceeds existing harness input budget")
    host_yuv = args.out/"long-oracle.i420"
    subprocess.run([host, "-hide_banner", "-loglevel", "error", "-threads", "1", "-flags", "+bitexact",
                    "-i", path, "-c:v", "rawvideo", "-pix_fmt", "yuv420p", "-f", "rawvideo", host_yuv],
                   check=True, timeout=90)
    check(host_yuv.stat().st_size == 1200 * 176 * 144 * 3 // 2, "long-video oracle frame count changed")
    qemu_out = args.out/"long-qemu.i420"
    libs = f"{bundle/'A1'}:{bundle/'common'}"
    out = subprocess.check_output(["qemu-arm-static", "-cpu", "cortex-a15", "-L", args.sdk/"sysroot",
                                   bundle/"common/oracle", path, qemu_out, "1", "176", "144", "0"],
                                  text=True, timeout=90, env=os.environ | {"QEMU_SET_ENV": f"LD_LIBRARY_PATH={libs}"})
    check(out.splitlines()[-1] == "frames=1200 requested_threads=1 active_thread_type=0" and sha(qemu_out) == sha(host_yuv),
          "long-video host/QEMU I420 mismatch")
    return {"dimensions": [176, 144], "stream_video_delay": 0, "frames": 1200,
            "input_sha256": sha(path), "raw_i420_sha256": sha(qemu_out),
            "source": "local FFmpeg testsrc2, fixed encoder recipe in prepare_device.py",
            "host_ffmpeg_version": subprocess.check_output([host, "-version"], text=True).splitlines()[0],
            "host_QEMU_identical": True}


def prepare(args):
    check(any(p.name == "Orderfile" for p in args.out.parents), "use a new work directory within Orderfile/")
    args.out.mkdir(mode=0o700)
    bundle = args.out/"bundle"
    (bundle/"common").mkdir(parents=True)
    (bundle/"samples").mkdir()
    with (args.strategy/"STRATEGY_COMPARISON.tsv").open() as f:
        comparison = {r["case"]: r for r in csv.DictReader(f, delimiter="\t")}
    v01 = args.v01/"release"
    frozen = {"A1": v01/"baseline/r1/result.elf", "A2": args.retained/"links/R-A2/r1/result.elf",
              "E0": v01/"orderfile/r1/result.elf", "E1": v01/"orderfile_cdsort/r1/result.elf"}
    contract = {}
    for name in VARIANTS:
        measured = comparison[name]
        check(measured["ABI"] == measured["size_gate"] == "PASS"
              and measured["I420_frames"] == "142" and measured["range_only_thunks"] == "0"
              and measured["unwind_sections"] == "4564", f"{name}: candidate host correctness gate failed")
        source = frozen.get(name, args.strategy/name/"r1/result.elf")
        check(sha(source) == measured["ELF_sha256"], f"{name}: candidate identity changed")
        (bundle/name).mkdir()
        shutil.copyfile(source, bundle/name/"libavcodec.so.62")
        contract[name] = {"build_id": measured["Build_ID"], "sha256": measured["ELF_sha256"]}
    oracle = read(ORACLE/"oracle-results.json")
    check(sha(args.harness) == oracle["harness_sha256"], "frozen oracle launcher changed")
    release_build = Path(read(args.retained/"g0/experiment.json")["cwd"])
    util = release_build/"libavutil/libavutil.so.60"
    check(sha(util) == UTIL_SHA, "shared FFmpeg libavutil changed")
    shutil.copyfile(util, bundle/"common/libavutil.so.60")
    shutil.copy2(args.harness, bundle/"common/oracle")
    shutil.copy2(args.pmu, bundle/"common/pmu-probe")
    specs = oracle["groups"]["R-E1"]["cases"]
    for sample, spec in specs.items():
        source = (args.held_out if sample.startswith("CAB") else args.v01/"collection") / sample
        check(sha(source) == spec["input_sha256"], f"changed FATE input: {sample}")
        shutil.copyfile(source, bundle/"samples"/sample)
    build(args, bundle)
    specs["long.h264"] = long_fixture(args, bundle)
    for binary in (bundle/"common"/name for name in ("oracle", "pmu-probe", "decode-timed", "launch")):
        binary.chmod(0o700)
    files = {p.relative_to(bundle).as_posix(): sha(p) for p in sorted(bundle.rglob("*")) if p.is_file()}
    (bundle/"payload.sha256").write_text("".join(f"{digest}  {p}\n" for p, digest in files.items()))
    write_json(args.out/"bundle.json", {"files": files, "variants": contract, "scenes": specs})
    print(f"Prepared {len(VARIANTS)} exact Release DSOs and {len(specs)} I420 oracles", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("strategy", "sdk", "v01", "retained", "harness", "held-out", "pmu", "out"):
        p.add_argument("--"+key, type=lambda value: Path(value).resolve(), required=True)
    prepare(p.parse_args())
