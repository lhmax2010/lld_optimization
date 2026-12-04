#!/usr/bin/env python3
"""Bounded Safe-ICF LWE loader/mapping probes after a passing .25 preflight."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

DEVICE = "192.168.108.25:26101"
BUILD = "tizen-unified-toolchain_20261202.093331"
BASE = "/opt/usr/home/owner/media/lld-baseline-1247737-2c"
PROBE = BASE + "/pilot_probe"
LWE = "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so"
PRELOAD = "/usr/lib/lwe/common/liblightweight-web-engine.common.so"
EXPECTED = {PROBE: "0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1",
            LWE: "71a689f40848f6a5d3d3c9f6ceee315e25d8a47a2ad392aca2aeaec6c9df9dce"}
WORKSPACE = Path(__file__).resolve().parents[3]
EXPECTED_EDID = "a00f89e53ce058b857a4e6f693de191513ae83617750deadfd6d0da894197f1c"

def shell(command, timeout=40):
    result = subprocess.run(["sdb", "-s", DEVICE, "shell", command], capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"SDB command rc={result.returncode}")
    return result.stdout.decode(errors="replace").replace("\r", "")

def guard(boot):
    raw = shell("id -u; cat /proc/sys/kernel/random/boot_id; cat /etc/tizen-build.conf; "
                "cat /sys/class/drm/card0-HDMI-A-1/status; cat /sys/class/drm/card0-HDMI-A-1/enabled; "
                "cat /sys/class/graphics/fb0/virtual_size; "
                "sha256sum /sys/class/drm/card0-HDMI-A-1/edid; "
                "systemctl show privilege-checker-integrity.service -p Result -p ExecMainStatus; "
                "sha256sum " + " ".join(EXPECTED))
    hashes = {path: digest for digest, path in re.findall(r"^([0-9a-f]{64})\s+(/\S+)$", raw, re.M)}
    if raw.splitlines()[0] != "5001" or boot not in raw or f"TZ_BUILD_ID={BUILD}" not in raw or hashes != EXPECTED:
        raise RuntimeError("device, boot, image, or ELF identity mismatch")
    if not all(x in raw.splitlines() for x in ("connected", "enabled", "4096,2160",
                                                "Result=success", "ExecMainStatus=0")) or EXPECTED_EDID not in raw:
        raise RuntimeError("display or security-service state changed")
    return hashes

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", type=Path, required=True, help="preflight.py result.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ui-confirmed", action="store_true", help="operator visually confirmed frozen UI scene")
    args = parser.parse_args()
    out = args.out.resolve()
    if not out.is_relative_to(WORKSPACE) or out.exists():
        parser.error("output must be a new directory inside workspace")
    admission = json.loads(args.preflight.read_text())
    if not args.ui_confirmed or admission.get("status") != "READY_FOR_MANUAL_UI_CONFIRMATION" or admission.get("leg") != "icf" or admission.get("device") != DEVICE:
        parser.error("passing Safe-ICF preflight and manual UI confirmation required")
    boot = admission["boot_id"]
    out.mkdir(parents=True)
    guard(boot)
    results = []
    for mode in ("perf", "memory"):
        for i in range(3):
            guard(boot)
            command = f"timeout -k 2 25 {PROBE} {mode} {PRELOAD} {LWE}; rc=$?; printf '\\n@@RC=%d\\n' \"$rc\""
            raw = shell(command, timeout=40)
            filename = f"lwe-{mode}-{i:02}.local.txt"
            (out / filename).write_text(raw)
            match = re.search(r"^EXIT (\{.*\})$", raw, re.M)
            rc = re.search(r"^@@RC=(\d+)$", raw, re.M)
            if not match or not rc or rc[1] != "0" or "PROBE_DONE" not in raw:
                raise RuntimeError("incomplete LWE probe: " + filename)
            exit_status = json.loads(match[1])
            if exit_status.get("exit_code") != 0 or not exit_status.get("reaped") or not exit_status.get("pid_absent") or exit_status.get("timed_out"):
                raise RuntimeError("unsafe LWE probe exit: " + filename)
            guard(boot)
            results.append(dict(mode=mode, trial=i, raw_file=filename,
                                sha256=hashlib.sha256(raw.encode()).hexdigest(), exit=exit_status))
    (out / "summary.json").write_text(json.dumps({"device": DEVICE, "image": BUILD, "boot_id": boot,
                                                     "manual_ui_confirmed": True, "trials": results}, indent=2) + "\n")
    print(json.dumps({"status": "PASS_LIMITED_LOADER", "trials": len(results)}))

if __name__ == "__main__":
    main()
