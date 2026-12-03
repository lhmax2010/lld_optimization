#!/usr/bin/env python3
"""Run the ARM32 Temporal fixture using a frozen Tizen SDK and Compiler-RT."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess


ARCHIVE = "lib/linux/libclang_rt.profile-arm.a"
ARCHIVE_SHA256 = "415c9d161a10e99a61eff50d39cb02f3f531f7eb870b1d52ed3acf4e72c2801e"
TARGET = [
    "--target=armv7l-tizen-linux-gnueabi",
    "-march=armv7-a", "-mthumb", "-mfpu=neon", "-mfloat-abi=softfp",
]
MERGE = [
    "merge", "--num-threads=1", "--temporal-profile-trace-reservoir-size=8",
    "--temporal-profile-max-trace-length=64",
]
SHOW = ["show", "--temporal-profile-traces", "--all-functions", "--counts", "--binary-ids"]
TRACES = [["main", "phase3_a", "phase3_b"], ["main", "phase3_b", "phase3_a"]]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def traces(report):
    blocks = re.findall(
        r"^  Temporal Profile Trace \d+ \(weight=1 count=3\):\n((?:    \w+\n)+)",
        report, re.MULTILINE,
    )
    return [block.split() for block in blocks]


def block_count(report, function):
    match = re.search(
        rf"^  {function}:\n    Hash: .*\n    Counters: 1\n    Block counts: \[(\d+)\]",
        report, re.MULTILINE,
    )
    require(match is not None, f"Missing single-counter record for {function}")
    return int(match[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sysroot", required=True, type=Path)
    parser.add_argument("--resource", required=True, type=Path)
    parser.add_argument("--without-profile", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--qemu", default="qemu-arm-static")
    args = parser.parse_args()

    sysroot = args.sysroot.resolve(strict=True)
    resource = args.resource.resolve(strict=True)
    without_profile = args.without_profile.resolve(strict=True)
    evidence = args.work.resolve()
    evidence.mkdir(parents=True)
    fixture = Path(__file__).with_name("temporal_fixture.c").resolve()
    qemu = shutil.which(args.qemu)
    readelf = shutil.which("readelf")
    require(qemu and readelf, "QEMU user-mode and readelf are required")
    archive = resource / ARCHIVE
    require(sha256(archive) == ARCHIVE_SHA256, "Unexpected Compiler-RT archive")
    require(not any(without_profile.rglob("libclang_rt.profile*.a")),
            "Negative resource directory already contains a profile runtime")

    # Mounting the SDK is unnecessary. QEMU loads the ARM userland from the copied prefix.
    tool_dir = sysroot / "usr/bin"
    clang, lld, profdata = (str(tool_dir / p) for p in ("clang-22", "ld.lld", "llvm-profdata"))
    guest = [qemu, "-cpu", "cortex-a15", "-L", str(sysroot)]
    clean_env = {"PATH": os.defpath, "HOME": str(evidence), "LC_ALL": "C", "TZ": "UTC"}
    aliases = {
        str(without_profile): "@WITHOUT_PROFILE@", str(resource): "@RESOURCE@",
        str(sysroot): "@SYSROOT@", str(evidence): "@WORK@",
        str(fixture): "@FIXTURE@", qemu: "@QEMU@", readelf: "@READELF@",
    }

    def normalize(value):
        for actual, label in sorted(aliases.items(), key=lambda pair: -len(pair[0])):
            value = value.replace(actual, label)
        return value

    def run(argv, *, artifact=None, expected=0, **env):
        result = subprocess.run(
            argv, cwd=evidence, env=clean_env | env, text=True, errors="replace",
            capture_output=True, timeout=75,
        )
        with (evidence / "commands.jsonl").open("a") as record:
            record.write(json.dumps({
                "argv": [normalize(arg) for arg in argv], "cwd": "@WORK@",
                "env_overrides": env, "exit_code": result.returncode, "expected": expected,
                "artifact": artifact,
            }, sort_keys=True) + "\n")
        if artifact:
            (evidence / artifact).write_text(normalize(result.stdout + result.stderr))
        require(result.returncode == expected,
                f"{argv}: exit {result.returncode}: {result.stdout}{result.stderr}")
        return result

    tools = {}
    for label, command, path in (
        ("clang", [*guest, clang], clang), ("lld", [*guest, lld], lld),
        ("llvm-profdata", [*guest, profdata], profdata),
        ("qemu", [qemu], qemu), ("readelf", [readelf], readelf),
    ):
        version = run([*command, "--version"]).stdout.strip()
        if label in {"clang", "lld", "llvm-profdata"}:
            require(re.search(r"\b22\.1\.8\b", version), f"Unexpected {label} version")
        tools[label] = {"version": normalize(version), "sha256": sha256(Path(path))}

    driver = [*guest, clang, "--no-default-config", *TARGET, f"--sysroot={sysroot}"]
    profile = [*guest, profdata]
    for variant, flags in (
        ("temporal", ["-fprofile-generate", "-ftemporal-profile"]),
        ("pgo", ["-fprofile-generate"]),
    ):
        cc = [*driver, f"-resource-dir={resource}", "-O1", "-g0", "-fno-lto",
              *flags, "-c", str(fixture), "-o", f"{variant}.o"]
        cc1 = run([*cc, "-###"], artifact=f"{variant}.cc1.txt").stderr
        require(("--pgo-temporal-instrumentation" in cc1) == (variant == "temporal"),
                f"Unexpected frontend instrumentation for {variant}")
        run(cc)
        relocs = run([readelf, "-Wr", f"{variant}.o"], artifact=f"{variant}.relocs.txt").stdout
        hook = re.search(r"R_ARM_THM_CALL[^\n]*__llvm_profile_set_timestamp", relocs) is not None
        require(hook == (variant == "temporal"), f"Unexpected timestamp call for {variant}")

        ld = [*driver, f"-resource-dir={resource}", f"--ld-path={lld}", *flags,
              f"{variant}.o", f"-Wl,--build-id=sha1,-Map={variant}.map",
              "-o", f"{variant}.elf"]
        preview = run([*ld, "-###"], artifact=f"{variant}.driver.txt")
        jobs = [shlex.split(line) for line in preview.stderr.splitlines()
                if line.lstrip().startswith(f'"{lld}" ')]
        require(len(jobs) == 1 and str(archive) in jobs[0], "Clang did not select the frozen ARM archive")
        run([*guest, *jobs[0]])
        map_file = evidence / f"{variant}.map"
        map_contents = map_file.read_text()
        require("libclang_rt.profile-arm.a(InstrProfilingFile.c.o)" in map_contents,
                f"{variant} link map is missing the expected runtime member")
        if variant == "temporal":
            require("libclang_rt.profile-arm.a(InstrProfiling.c.o)" in map_contents and
                    "__llvm_profile_set_timestamp" in map_contents,
                    "Temporal link map is missing the timestamp implementation")
        map_file.write_text(normalize(map_contents))

        elf = run([readelf, "-WhlAdn", f"{variant}.elf"], artifact=f"{variant}.elf.txt").stdout
        require(all(token in elf for token in (
            "ELF32", "soft-float ABI", "Version5 EABI", "Tag_CPU_arch: v7",
            "Tag_THUMB_ISA_use: Thumb-2", "/lib/ld-linux.so.3", "[libc.so.6]",
        )) and "Tag_ABI_VFP_args" not in elf, f"Unexpected ABI for {variant}")

    missing = run([
        *driver, f"-resource-dir={without_profile}", f"--ld-path={lld}",
        "-fprofile-generate", "-ftemporal-profile", "temporal.o", "-o", "missing.elf", "-###",
    ], artifact="missing.driver.txt")
    missing_job = next(shlex.split(line) for line in missing.stderr.splitlines()
                       if line.lstrip().startswith(f'"{lld}" '))
    require(str(archive) not in missing_job and str(without_profile) in " ".join(missing_job),
            "Missing-runtime control resolved the original profile archive")
    failure = run([*guest, *missing_job], expected=1, artifact="missing.link.txt")
    require("libclang_rt.profile" in failure.stderr and "cannot open" in failure.stderr
            and not (evidence / "missing.elf").exists(), "Unexpected negative link failure")

    measured = {}
    for variant, mode, name in (
        ("temporal", "A", "A1"), ("temporal", "B", "B1"),
        ("temporal", "A", "A2"), ("temporal", "B", "B2"), ("pgo", "A", "P1"),
    ):
        raw = f"{name}.profraw"
        expected = {"A": "A:121", "B": "B:212"}[mode]
        result = run([*guest, f"./{variant}.elf", mode], artifact=f"{name}.run.txt",
                     LLVM_PROFILE_FILE=raw)
        require(result.stdout.strip() == expected and not result.stderr, f"Failed call oracle for {name}")
        show = run([*profile, *SHOW, raw], artifact=f"{name}.show.txt").stdout
        if variant == "temporal":
            trace = TRACES[0 if mode == "A" else 1]
            require("samples=1 seen=1" in show and traces(show) == [trace], f"Wrong trace for {name}")
        else:
            trace = None
            require("samples=0 seen=0" in show and not traces(show),
                    "Plain PGO unexpectedly recorded temporal data")
        counts = {fn: block_count(show, f"phase3_{fn}") for fn in ("a", "b", "never")}
        require(counts == {"a": 2 if mode == "A" else 1, "b": 1 if mode == "A" else 2, "never": 0},
                f"Unexpected profile block counts for {name}: {counts}")
        elf = (evidence / f"{variant}.elf.txt").read_text()
        build_id = re.search(r"Build ID: ([\da-f]+)", elf)[1]
        require(build_id in show, f"{name}: profraw does not identify linked {variant} ELF")
        measured[name] = {"fixture_stdout": expected, "trace": trace, "block_counts": counts,
                          "build_id": build_id, "profraw_sha256": sha256(evidence / raw)}

    for first, second in (("A1", "A2"), ("B1", "B2")):
        require(measured[first] == measured[second], f"Changed raw data on process rerun {second}")
    require(measured["A1"]["profraw_sha256"] != measured["B1"]["profraw_sha256"],
            "Opposite first-call sequences yielded identical raw profiles")

    ordered_inputs = {
        "canonical": ["A1.profraw", "B1.profraw"],
        "identical": ["A1.profraw", "B1.profraw"],
        "rerun": ["A2.profraw", "B2.profraw"],
        "reverse": ["B1.profraw", "A1.profraw"],
    }
    merges = {}
    for name, raws in ordered_inputs.items():
        indexed = f"{name}.profdata"
        order = f"{name}.order"
        run([*profile, *MERGE, *raws, "-o", indexed])
        show = run([*profile, *SHOW, indexed], artifact=f"{name}.show.txt").stdout
        expected_traces = TRACES[::-1] if name == "reverse" else TRACES
        require("samples=2 seen=2" in show and traces(show) == expected_traces,
                f"Unexpected merged traces for {name}")
        stdout = run([*profile, "order", indexed], artifact=order).stdout
        names = [line for line in stdout.splitlines() if line and not line.startswith("#")]
        require(len(names) == 3 and names[0] == "main" and set(names[1:]) == {"phase3_a", "phase3_b"},
                f"Unexpected function order in {name}: {names}")
        merges[name] = {"inputs": raws, "traces": expected_traces, "order": names,
                        "indexed_sha256": sha256(evidence / indexed),
                        "order_sha256": sha256(evidence / order)}

    for name in ("identical", "rerun"):
        for key in ("indexed_sha256", "order_sha256"):
            require(merges[name][key] == merges["canonical"][key], f"{name}: changed {key}")

    run([*profile, *MERGE, "P1.profraw", "-o", "pgo.profdata"])
    plain = run([*profile, "order", "pgo.profdata"], artifact="pgo.order.txt")
    require(plain.stdout.startswith("# Ordered 0 functions\n") and
            all(line.startswith("#") for line in plain.stdout.splitlines()),
            "Plain PGO unexpectedly produced an order")

    inputs = [
        sysroot / "lib/ld-linux.so.3", sysroot / "lib/libc.so.6", sysroot / "lib/libgcc_s.so.1",
        sysroot / "usr/lib/libLLVM.so.22.1", sysroot / "usr/lib/libclang-cpp.so.22.1",
        archive, fixture,
    ]
    results = {
        "status": "PASS", "tools": tools, "environment": {k: normalize(v) for k, v in clean_env.items()},
        "inputs": {normalize(str(p)): sha256(p) for p in inputs},
        "runs": measured, "merges": merges,
        "negative_controls": {"missing_runtime": "PASS", "pgo_without_temporal": "PASS"},
        "built": {p.name: sha256(p) for p in evidence.iterdir() if p.suffix in {".elf", ".o"}},
    }
    (evidence / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
