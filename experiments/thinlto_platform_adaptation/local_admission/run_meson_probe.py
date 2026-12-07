#!/usr/bin/env python3
"""Bounded libdrm Meson build with the existing ARM GBS root, read-only."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
TOP = HERE.parent
ROOT = TOP.parent / "relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
OVERLAY = HERE / "meson_overlay"
SOURCE = HERE / "meson-libdrm/source/libdrm-2.4.131"
MATRIX = json.loads((TOP / "macro-eval/matrix.json").read_text())
OUT = HERE / "meson-libdrm"


def flags(disabled):
    case = next(x for x in MATRIX if x["toolchain"] == "clang" and x["enabled"]
                and x["disabled"] == disabled and not x["lto_cflags_defined"])
    prefix = case["candidate"]["stdout"].split("build=", 1)[0]
    return dict(line.split("=", 1) for line in prefix.splitlines() if "=" in line)


def wrapper(case_dir, command):
    return ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
            "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOT), "/",
            "--tmpfs", "/tmp", "--ro-bind", str(OVERLAY), "/tmp/meson-overlay",
            "--bind", str(case_dir), "/tmp/work", "--proc", "/proc", "--dev", "/dev",
            "--setenv", "HOME", "/tmp", "--setenv", "PYTHONPATH",
            "/tmp/meson-overlay/usr/lib/python3.14/site-packages", "--setenv", "PATH",
            "/tmp/meson-overlay/usr/bin:/usr/bin:/bin", "--chdir", "/tmp/work", *command]


def run(case_dir, label, command, env, timeout=180):
    cmd = wrapper(case_dir, ["/usr/bin/env", *[f"{k}={v}" for k, v in env.items()], *command])
    if label == "build":
        cmd = ["strace", "-f", "-s", "8192", "-e", "execve", "-o",
               str(case_dir / "build.execve.log"), *cmd]
    (case_dir / f"{label}.command.json").write_text(json.dumps(cmd, indent=2) + "\n")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    (case_dir / f"{label}.stdout.log").write_text(result.stdout)
    (case_dir / f"{label}.stderr.log").write_text(result.stderr)
    return result.returncode


def main():
    assert ROOT.is_dir() and OVERLAY.is_dir() and SOURCE.is_dir()
    summary = {}
    for name, disabled in (("enabled", False), ("optout", True)):
        case_dir = OUT / name
        case_dir.mkdir(parents=True, exist_ok=True)
        target = case_dir / "source"
        if not target.exists():
            shutil.copytree(SOURCE, target)
        f = flags(disabled)
        env = {
            "CC": "armv7l-tizen-linux-gnueabi-clang",
            "CXX": "armv7l-tizen-linux-gnueabi-clang++",
            "AR": "llvm-ar", "NM": "llvm-nm" if not disabled else "nm",
            "CFLAGS": f["optflags"] + " -fPIE -Wno-format-truncation -fno-strict-aliasing",
            "LDFLAGS": f["build_ldflags"] + (" -Wl,--save-temps" if not disabled else ""),
        }
        setup = ["/tmp/meson-overlay/usr/bin/meson", "setup", "--buildtype=plain",
                 "--prefix=/usr", "--libdir=lib", "-Dintel=disabled", "-Dradeon=disabled",
                 "-Damdgpu=disabled", "-Dnouveau=disabled", "-Dfreedreno=disabled",
                 "-Dvc4=disabled", "-Detnaviv=disabled", "-Dtests=false",
                 "-Dcairo-tests=disabled", "-Dman-pages=disabled", "-Dvalgrind=disabled",
                 "source", "build"]
        s = 0 if (case_dir / "build/build.ninja").is_file() else run(case_dir, "setup", setup, env)
        b = run(case_dir, "build", ["ninja", "-C", "build", "-j1", "libdrm.so.2.131.0"], env, 360) if s == 0 else None
        objects = list((case_dir / "build").rglob("*.o")) if b == 0 else []
        so = case_dir / "build/libdrm.so.2.131.0"
        report = {"setup_exit": s, "build_exit": b, "object_count": len(objects),
                  "bitcode_objects": [], "native_objects": [],
                  "soname_file_exists": so.is_file(),
                  "linker_execve": "ld.lld" in (case_dir / "build.execve.log").read_text(errors="replace") if b is not None else False,
                  "index_files": [], "backend_objects": []}
        for p in objects:
            magic = p.read_bytes()[:4]
            (report["bitcode_objects"] if magic in (b"BC\xc0\xde", b"\xde\xc0\x17\x0b") else report["native_objects"]).append(str(p.relative_to(case_dir)))
        if b == 0:
            report["index_files"] = [str(p.relative_to(case_dir)) for p in (case_dir / "build").rglob("*.index.bc")]
            report["backend_objects"] = [str(p.relative_to(case_dir)) for p in (case_dir / "build").rglob("*.lto.*.o")]
            report["elf_sha256"] = hashlib.sha256(so.read_bytes()).hexdigest() if so.is_file() else None
        summary[name] = report
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    assert all(v["setup_exit"] == v["build_exit"] == 0 for v in summary.values())
    assert summary["enabled"]["bitcode_objects"] and summary["enabled"]["linker_execve"]
    assert summary["optout"]["native_objects"] and not summary["optout"]["bitcode_objects"]


if __name__ == "__main__":
    main()
