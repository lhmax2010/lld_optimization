#!/usr/bin/env python3
"""Small Clang/GCC compile+link probes in the existing read-only ARM GBS root."""

import hashlib
import json
import shlex
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
OUT = HERE / "toolchain-probes"


def fields(case):
    prefix = case["candidate"]["stdout"].split("build=", 1)[0]
    return dict(line.split("=", 1) for line in prefix.splitlines() if "=" in line)


def invoke(case_dir, args, label):
    wrapper = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
               "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOT), "/",
               "--tmpfs", "/tmp", "--bind", str(case_dir), "/tmp/probe",
               "--proc", "/proc", "--dev", "/dev", "--setenv", "HOME", "/home/abuild", *args]
    cmd = ["strace", "-f", "-s", "4096", "-e", "execve", "-o", str(case_dir / (label + ".execve.log")), *wrapper]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    (case_dir / (label + ".command.json")).write_text(json.dumps(cmd, indent=2) + "\n")
    (case_dir / (label + ".stdout.log")).write_text(result.stdout)
    (case_dir / (label + ".stderr.log")).write_text(result.stderr)
    return result.returncode


def main():
    matrix = json.loads((HERE / "macro-eval/matrix.json").read_text())
    probes = [
        ("clang_enabled", "clang", True, False, False, False),
        ("clang_disabled", "clang", True, True, False, False),
        ("clang_explicit_fno_lto", "clang", True, False, False, True),
        ("gcc_isolated", "gcc", True, False, False, False),
    ]
    summary = {}
    for name, toolchain, enabled, disabled, legacy, force_fno in probes:
        case = next(x for x in matrix if (x["toolchain"], x["enabled"], x["disabled"], x["lto_cflags_defined"]) ==
                    (toolchain, enabled, disabled, legacy))
        flags = fields(case)
        compiler = f"/usr/bin/armv7l-tizen-linux-gnueabi-{'clang' if toolchain == 'clang' else 'gcc'}"
        case_dir = OUT / name
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "probe.c").write_text("__attribute__((visibility(\"default\"))) int thinlto_probe(int x) { return x + 7; }\n")
        cflags = shlex.split(flags["optflags"]) + ["-fPIC"]
        ldflags = shlex.split(flags["build_ldflags"])
        if force_fno:
            cflags += ["-fno-lto"]
            ldflags += ["-fno-lto"]
        compiled = invoke(case_dir, [compiler, *cflags, "-c", "/tmp/probe/probe.c", "-o", "/tmp/probe/probe.o"], "compile")
        linked = None
        if compiled == 0:
            linked = invoke(case_dir, [compiler, *ldflags, "-shared", "/tmp/probe/probe.o", "-o", "/tmp/probe/probe.so"], "link")
        objects = {}
        for filename in ("probe.o", "probe.so"):
            path = case_dir / filename
            if path.exists():
                data = path.read_bytes()
                objects[filename] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                                     "file": subprocess.check_output(["file", "-b", str(path)], text=True).strip()}
        summary[name] = {"compile_exit": compiled, "link_exit": linked,
                         "objects": objects,
                         "ld_lld_execve": "ld.lld" in (case_dir / "link.execve.log").read_text(errors="replace") if linked is not None else False}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    for name, row in summary.items():
        assert row["compile_exit"] == row["link_exit"] == 0, (name, row)
        obj = row["objects"]["probe.o"]["file"]
        assert ("LLVM IR bitcode" in obj) == (name == "clang_enabled"), (name, obj)
        assert row["ld_lld_execve"] == (name != "gcc_isolated"), (name, row)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
