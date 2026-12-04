#!/usr/bin/env python3
"""Bounded repeat of the existing Baseline loader probes with HDMI connected."""
import json
import pathlib
import re
import subprocess

OUT = pathlib.Path(__file__).resolve().parent
DEVICE = "192.168.108.25:26101"
BASE = "/opt/usr/home/owner/media/lld-baseline-1247737-2c"
EXPECTED = {
    BASE + "/pilot_probe": "0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1",
    "/usr/lib/libgeocoding.so.7.0": "c905e693aff1fcdadd89f3657c5ddaa7bdbe46bb945b3a1d590aa60f4d88f0ef",
    "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so": "82fc3cd6ba1f7b2dbf40b35fba072b61a4a6734039dc1f663ae5fd5121aec391",
}


def shell(command, timeout=40):
    proc = subprocess.run(["sdb", "-s", DEVICE, "shell", command], capture_output=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError(f"SDB returned {proc.returncode}: {proc.stderr[:160]!r}")
    return proc.stdout.decode(errors="replace").replace("\r", "")


def guard():
    command = "id -u; cat /etc/tizen-build.conf; cat /sys/class/drm/card0-HDMI-A-1/status; sha256sum " + " ".join(EXPECTED)
    output = shell(command)
    hashes = {path: digest for digest, path in re.findall(r"^([0-9a-f]{64})\s+(/\S+)$", output, re.M)}
    if output.splitlines()[0] != "5001" or "TZ_BUILD_ID=tizen-unified-toolchain_20261203.094314" not in output:
        raise RuntimeError("wrong UID or image")
    if not re.search(r"^connected$", output, re.M) or hashes != EXPECTED:
        raise RuntimeError("HDMI or ELF identity mismatch")
    return hashes


def run(name, mode, preload, target):
    command = (f"timeout -k 2 25 {BASE}/pilot_probe {mode} {preload} {target}; "
               "rc=$?; printf '\\n@@RC=%d\\n' \"$rc\"")
    output = shell(command)
    (OUT / f"{name}.local.txt").write_text(output)
    if "PROBE_DONE" not in output or not re.search(r"^@@RC=0$", output, re.M):
        raise RuntimeError(f"{name}: probe incomplete or failed")
    match = re.search(r"^EXIT (\{.*\})$", output, re.M)
    if not match:
        raise RuntimeError(f"{name}: missing EXIT")
    status = json.loads(match[1])
    if status.get("exit_code") != 0 or not status.get("reaped") or not status.get("pid_absent") or status.get("timed_out"):
        raise RuntimeError(f"{name}: unsafe process exit: {status}")
    return {"trial": name, "mode": mode, "status": status}


def main():
    before = guard()
    trials = []
    cases = (
        ("geocoding", "/usr/lib/libphonenumber.so.7.0", "/usr/lib/libgeocoding.so.7.0"),
        ("lwe", "/usr/lib/lwe/common/liblightweight-web-engine.common.so",
         "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so"),
    )
    for mode in ("perf", "memory"):
        for label, preload, target in cases:
            guard()
            for i in range(3):
                trials.append(run(f"{label}-{mode}-{i:02}.local", mode, preload, target))
    after = guard()
    if before != after:
        raise RuntimeError("tool or target ELF changed")
    (OUT / "execution-summary.json").write_text(json.dumps({"device": DEVICE, "hashes": before, "trials": trials}, indent=2) + "\n")
    print(json.dumps({"status": "PASS", "trials": len(trials), "hdmi": "connected"}))


if __name__ == "__main__":
    main()
