#!/usr/bin/env python3
"""Bounded libtool, nm and static-archive checks in the pinned GBS root."""

import hashlib
import json
import shlex
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
OUT = HERE / "compat-precheck"
MATRIX = json.loads((HERE / "macro-eval/matrix.json").read_text())


def active_flags():
    case = next(x for x in MATRIX if x["toolchain"] == "clang" and x["enabled"] and
                not x["disabled"] and not x["lto_cflags_defined"])
    text = case["candidate"]["stdout"].split("build=", 1)[0]
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def run(directory, name, argv, env=()):
    wrapper = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
               "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOT), "/",
               "--tmpfs", "/tmp", "--bind", str(directory), "/tmp/probe",
               "--proc", "/proc", "--dev", "/dev", "--setenv", "HOME", "/home/abuild"]
    for key, val in env:
        wrapper += ["--setenv", key, val]
    wrapper += ["--chdir", "/tmp/probe", *argv]
    result = subprocess.run(wrapper, capture_output=True, text=True, timeout=60)
    (directory / (name + ".json")).write_text(json.dumps({
        "command": wrapper, "exit": result.returncode,
        "stdout": result.stdout, "stderr": result.stderr}, indent=2) + "\n")
    return result.returncode


def main():
    OUT.mkdir(exist_ok=True)
    f = active_flags()
    compiler = "/usr/bin/armv7l-tizen-linux-gnueabi-clang"
    lib = OUT / "libtool"
    lib.mkdir(exist_ok=True)
    (lib / "probe.c").write_text("__attribute__((visibility(\"default\"))) int libtool_probe(int x) {return x+11;}\n")
    common = [("NM", "llvm-nm"), ("AR", "llvm-ar"), ("RANLIB", "llvm-ranlib")]
    lc = run(lib, "compile", ["/usr/bin/libtool", "--tag=CC", "--mode=compile", compiler,
                              *shlex.split(f["optflags"]), "-fPIC", "-c", "probe.c", "-o", "probe.lo"], common)
    ll = run(lib, "link", ["/usr/bin/libtool", "--tag=CC", "--mode=link", compiler,
                           *shlex.split(f["build_ldflags"]), "-o", "libprobe.la", "probe.lo", "-rpath", "/usr/lib"], common) if lc == 0 else None
    archive = OUT / "archive"
    archive.mkdir(exist_ok=True)
    shutil.copy2(HERE / "toolchain-probes/clang_enabled/probe.o", archive / "probe.o")
    a = run(archive, "llvm-ar", ["/usr/bin/llvm-ar", "rcs", "libprobe.a", "probe.o"])
    nm = run(archive, "llvm-nm", ["/usr/bin/llvm-nm", "libprobe.a"]) if a == 0 else None
    gnu_nm = run(archive, "gnu-nm", ["/usr/bin/nm", "libprobe.a"]) if a == 0 else None
    if a == 0:
        shutil.copy2(archive / "libprobe.a", archive / "strip-test.a")
        strip = run(archive, "gnu-strip", ["/usr/bin/strip", "-g", "strip-test.a"])
    else:
        strip = None
    soname = lib / ".libs/libprobe.so"
    gnu_nm_log = json.loads((archive / "gnu-nm.json").read_text()) if gnu_nm is not None else {}
    strip_log = json.loads((archive / "gnu-strip.json").read_text()) if strip is not None else {}
    summary = {"libtool_compile_exit": lc, "libtool_link_exit": ll,
               "libtool_shared_exists": soname.exists(),
               "libtool_object_format": subprocess.check_output(["file", "-b", str(lib / ".libs/probe.o")], text=True).strip() if (lib / ".libs/probe.o").exists() else None,
               "archive_create_exit": a, "llvm_nm_exit": nm, "gnu_nm_exit": gnu_nm,
               "gnu_strip_exit": strip,
               "gnu_nm_format_error": "file format not recognized" in gnu_nm_log.get("stderr", ""),
               "gnu_strip_format_error": "file format not recognized" in strip_log.get("stderr", ""),
               "meson_binary_present_in_root": (ROOT / "usr/bin/meson").exists(),
               "scope": "Synthetic probes only; no real libtool/Meson/static-devel RPM was rebuilt."}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
