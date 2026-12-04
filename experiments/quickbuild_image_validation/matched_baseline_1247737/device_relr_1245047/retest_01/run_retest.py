#!/usr/bin/env python3
"""Bounded repeat of the existing Baseline loader probes with HDMI connected."""
import json
import hashlib
import pathlib
import re
import subprocess

OUT = pathlib.Path(__file__).resolve().parent
DEVICE = "192.168.108.25:26101"
BASE = "/opt/usr/home/owner/media/lld-baseline-1247737-2c"
EXPECTED_BOOT = "407f250e-39c5-45c3-b249-b9e365753a56"
EXPECTED_HARDWARE_SHA256 = "cacc8d80707ac1a4d2ae4394fe7f9ff313de5364455156ae61a19ee62530c3e2"
EXPECTED = {
    BASE + "/pilot_probe": "0de539f0d07a32c57dd6956fb4c71547dc1ca1499e268271baddad69f74be6d1",
    "/usr/lib/libgeocoding.so.7.0": "5b042fedccf728e4548df2ec8196857b9cc02de243e252ff832aaf5e7b96a7c4",
    "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so": "9a0a2097a62f4b167fbb35d29b25c4c1565e9315f50d1d100e33024aca2998cd",
}


def shell(command, timeout=40):
    proc = subprocess.run(["sdb", "-s", DEVICE, "shell", command], capture_output=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError(f"SDB returned {proc.returncode}: {proc.stderr[:160]!r}")
    return proc.stdout.decode(errors="replace").replace("\r", "")


def guard():
    command = ("id -u; cat /etc/tizen-build.conf; cat /proc/sys/kernel/random/boot_id; "
               "cat /sys/class/drm/card0-HDMI-A-1/status; cat /sys/class/drm/card0-HDMI-A-1/enabled; "
               "cat /sys/class/graphics/fb0/virtual_size; cat /sys/class/net/eth0/address; "
               "tr -d '\\000' < /proc/device-tree/serial-number; printf '\\n'; sha256sum " + " ".join(EXPECTED))
    output = shell(command)
    lines = output.splitlines()
    hashes = {path: digest for digest, path in re.findall(r"^([0-9a-f]{64})\s+(/\S+)$", output, re.M)}
    if lines[0] != "5001" or "TZ_BUILD_ID=tizen-unified-toolchain_20261201.090353" not in output:
        raise RuntimeError("wrong UID or image")
    mac = re.search(r"^([0-9a-f]{2}(?::[0-9a-f]{2}){5})$", output, re.M)
    serial = re.search(r"^([0-9a-f]{16})$", output, re.M)
    identity = hashlib.sha256((serial[1] + "|" + mac[1]).encode()).hexdigest() if mac and serial else "UNKNOWN"
    if not all(x in lines for x in (EXPECTED_BOOT, "connected", "enabled", "3840,2160")) or identity != EXPECTED_HARDWARE_SHA256 or hashes != EXPECTED:
        raise RuntimeError("boot, hardware, display, or ELF identity mismatch")
    return {"hashes": hashes, "boot_id": EXPECTED_BOOT, "hardware_identity_sha256": identity,
            "display": "HDMI-A-1 connected/enabled; fb0 3840x2160"}


def run(name, mode, preload, target):
    before = guard()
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
    if guard() != before:
        raise RuntimeError(f"{name}: target identity changed during trial")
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
    (OUT / "execution-summary.json").write_text(json.dumps({"device": DEVICE, "identity": before, "trials": trials}, indent=2) + "\n")
    print(json.dumps({"status": "PASS", "trials": len(trials), "hdmi": "connected"}))


if __name__ == "__main__":
    main()
