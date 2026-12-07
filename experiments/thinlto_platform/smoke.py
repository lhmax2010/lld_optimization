#!/usr/bin/env python3
"""Bounded QEMU loader checks using the frozen Tizen build root; no device access."""

import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[1]
sys.path.insert(0, str(HERE))
from prepare_and_build import ROOTS  # noqa: E402

PROBE = WORKSPACE / "experiments/relr_expansion/lwe/runtime/loader_smoke"


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def root_file(root, name):
    path = root / name.lstrip("/")
    for _ in range(20):
        if not path.is_symlink():
            return path
        target = path.readlink()
        path = root / str(target).lstrip("/") if target.is_absolute() else path.parent / target
    raise RuntimeError("symlink chain too long")


def smoke(package):
    root = ROOTS[package]
    probe = HERE / "libphonenumber/analysis/loader_smoke" if package == "libphonenumber" else PROBE
    report = {"package": package, "scope": "isolated QEMU loader smoke; no device, no business/security regression",
              "identities": {name: sha(root_file(root, name)) for name in
                             ("/lib/ld-linux.so.3", "/lib/libc.so.6", "/usr/bin/qemu-arm")},
              "probe_sha256": sha(probe), "runs": []}
    for side in ("baseline", "thinlto"):
        extracted = HERE / package / "analysis/extract" / side
        if package == "nsjail":
            rpm = next(extracted.glob("nsjail-3.0.20210707-0.armv7l/usr/bin/nsjail"))
            extra = ["--ro-bind", str(rpm), "/tmp/target"]
            target = ["/tmp/target", "--help"]
        elif package == "libphonenumber":
            libs = next(extracted.glob("libphonenumber-7.0.6-1.armv7l/usr/lib"))
            extra = ["--ro-bind", str(probe), "/tmp/probe", "--ro-bind", str(libs), "/tmp/libs"]
            target = ["/tmp/probe", "/tmp/libs/libphonenumber.so.7.0", "/tmp/libs/libgeocoding.so.7.0"]
        elif package == "lwe":
            libs = next(extracted.glob("lightweight-web-engine-profile_common-*.armv7l/usr/lib/lwe/common"))
            extra = ["--ro-bind", str(probe), "/tmp/probe", "--ro-bind", str(libs), "/tmp/libs"]
            target = ["/tmp/probe", "/tmp/libs/liblightweight-web-engine.common-impl.so"]
        else:
            raise ValueError(package)
        command = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
                   "--unshare-net", "--unshare-pid", "--ro-bind", str(root), "/", "--proc", "/proc", "--dev", "/dev",
                   "--tmpfs", "/tmp", *extra, "/usr/bin/qemu-arm", "-L", "/", "/lib/ld-linux.so.3",
                   "--library-path", "/tmp/libs:/usr/lib:/lib", *target]
        for repetition in range(3):
            proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                output, _ = proc.communicate(timeout=20)
                code = proc.returncode
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    output, _ = proc.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    output, _ = proc.communicate()
                code = 124
            path = HERE / package / "analysis" / f"smoke-{side}-{repetition}.log"
            path.write_bytes(output)
            entry = {"side": side, "repetition": repetition, "argv": command, "exit_code": code,
                     "output_sha256": hashlib.sha256(output).hexdigest(), "log": str(path.relative_to(HERE / package))}
            report["runs"].append(entry)
            print(package, side, repetition, code, output[:150].decode(errors="replace"))
            if code != 0:
                break
        if report["runs"][-1]["exit_code"] != 0:
            break
    report["status"] = "PASS" if len(report["runs"]) == 6 and all(x["exit_code"] == 0 for x in report["runs"]) else "FAIL"
    (HERE / package / "analysis/smoke.json").write_text(json.dumps(report, indent=2) + "\n")
    return report["status"] == "PASS"


if __name__ == "__main__":
    raise SystemExit(0 if smoke(sys.argv[1]) else 1)
