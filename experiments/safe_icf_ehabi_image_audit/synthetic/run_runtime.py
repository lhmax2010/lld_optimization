#!/usr/bin/env python3
"""Bounded QEMU proof: identical inputs, only --icf differs at final link."""
import hashlib
import json
from pathlib import Path
import resource
import subprocess

HERE = Path(__file__).resolve().parent
QEMU = Path("/usr/bin/qemu-arm-static")


def no_core():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(mode):
    exe = HERE / f"{mode}-nosig"
    argv = [str(QEMU), "-L", str(HERE / "sysroot"), str(exe)]
    result = subprocess.run(argv, text=True, capture_output=True, timeout=10,
                            preexec_fn=no_core, cwd=HERE)
    return {"mode": mode, "argv": argv, "exit_code": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr,
            "executable_sha256": sha(exe)}


def main():
    rows = [run("none"), run("safe")]
    if rows[0]["exit_code"] != 0 or rows[1]["exit_code"] in (0, 10, 11):
        raise RuntimeError("synthetic exception outcome did not separate")
    evidence = {"runs": rows, "qemu_sha256": sha(QEMU),
                "qemu_version": subprocess.check_output([str(QEMU), "--version"], text=True).splitlines()[0],
                "clang22_sha256": sha(HERE.parent / "scratch/toolchain/emul/usr/bin/clang-22"),
                "lld22_sha256": sha(HERE.parent / "scratch/toolchain/emul/usr/bin/ld.lld"),
                "runtime_libraries_sha256": {name: sha(HERE / "sysroot/usr/lib" / name)
                    for name in ("ld-linux.so.3", "libc.so.6", "libgcc_s.so.1",
                                 "libstdc++.so.6.0.33", "libm.so.6")}}
    (HERE / "runtime-results.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps({"none_exit": rows[0]["exit_code"], "safe_exit": rows[1]["exit_code"],
                      "safe_stderr": rows[1]["stderr"].strip()}))


if __name__ == "__main__":
    main()
