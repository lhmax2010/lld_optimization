#!/usr/bin/env python3
"""Read-only .25 Baseline/Safe-ICF admission; SDB debug root always restored."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

DEVICE = "192.168.108.25:26101"
WORKSPACE = Path(__file__).resolve().parents[3]
EXPECTED_EDID = "a00f89e53ce058b857a4e6f693de191513ae83617750deadfd6d0da894197f1c"
COMMON = {
    "/usr/lib/ld-linux.so.3": "d7039e125c02fc92c2432474ff50c9f5eb487be08bda8013035677b8803bfe63",
    "/usr/lib/libc.so.6": "c81b7a9460550c3715e6ffdfd490b1afdb43fa7a4a12244fd1c9833c00d9fe97",
}
TARGETS = {
    "baseline": {
        "/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so": "2ccfe0b365c1a703bc03e91a823215ede939baaa0d80274a0c8ffccb28618c0c",
        "/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so": "9f01cd9578c0e4ac3d44565eb06ae3328d749255b5c78e88ec6b4bf7635d6f65",
        "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so": "82fc3cd6ba1f7b2dbf40b35fba072b61a4a6734039dc1f663ae5fd5121aec391",
    },
    "icf": {
        "/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so": "afc5303733ff7cd559509f029205f64682a546264c6043e09b789381139ba478",
        "/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so": "858c33b825d6f3113bcffc78752f4faef943ddf476ba50da9d40e230d1591ce5",
        "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so": "71a689f40848f6a5d3d3c9f6ceee315e25d8a47a2ad392aca2aeaec6c9df9dce",
    },
}
BUILD = {"baseline": "tizen-unified-toolchain_20261203.094314",
         "icf": "tizen-unified-toolchain_20261202.093331"}

def sdb(*args, timeout=25):
    return subprocess.run(["sdb", "-s", DEVICE, *args], capture_output=True, timeout=timeout)

def shell(command, timeout=25):
    result = sdb("shell", command, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"SDB shell failed: {result.returncode}")
    return result.stdout.decode(errors="replace").replace("\r", "")

def active_mode(state):
    match = re.search(r'crtc\[\d+\]: pixelvalve-2\n(.*?)(?=\ncrtc\[|\nconnector\[|\Z)', state, re.S)
    if not match or not re.search(r'^\s*enable=1\s*$', match[1], re.M) or not re.search(r'^\s*active=1\s*$', match[1], re.M):
        raise ValueError("active pixelvalve-2 CRTC absent")
    mode = re.search(r'^\s*mode: "(\d+x\d+)": (\d+)\s+', match[1], re.M)
    if not mode:
        raise ValueError("active mode/refresh absent")
    return mode[1] + "@" + mode[2]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leg", choices=tuple(BUILD), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if not out.is_relative_to(WORKSPACE) or out.exists():
        parser.error("output must be a new directory inside workspace")
    out.mkdir(parents=True)
    evidence = {"leg": args.leg, "device": DEVICE, "ui_pixels_verified": False}
    elevated = False
    failure = None
    try:
        initial = shell("id -u; cat /proc/sys/kernel/random/boot_id; cat /etc/tizen-build.conf; uname -m; getconf PAGESIZE")
        (out / "identity.local.txt").write_text(initial)
        lines = initial.splitlines()
        image = re.search(r"^TZ_BUILD_ID=(.*)$", initial, re.M)
        evidence.update(uid_initial=lines[0], boot_id=lines[1], build_id=image[1] if image else "UNKNOWN")
        if lines[0] != "5001" or not image or image[1] != BUILD[args.leg] or "armv7l" not in lines or "4096" not in lines:
            raise RuntimeError("device, image, architecture, or page identity mismatch")
        sha_output = shell("sha256sum " + " ".join({**COMMON, **TARGETS[args.leg]}))
        (out / "elf-hashes.local.txt").write_text(sha_output)
        observed = {path: digest for digest, path in re.findall(r"^([0-9a-f]{64})\s+(/\S+)$", sha_output, re.M)}
        if observed != {**COMMON, **TARGETS[args.leg]}:
            raise RuntimeError("loader/libc/target ELF hash mismatch")
        display = shell("cat /sys/class/drm/card0-HDMI-A-1/status; cat /sys/class/drm/card0-HDMI-A-1/enabled; cat /sys/class/graphics/fb0/virtual_size; sha256sum /sys/class/drm/card0-HDMI-A-1/edid")
        (out / "display.local.txt").write_text(display)
        edid = re.search(r"([0-9a-f]{64})\s+/sys/class/drm/card0-HDMI-A-1/edid", display)
        if not all(x in display.splitlines() for x in ("connected", "enabled", "4096,2160")) or not edid or edid[1] != EXPECTED_EDID:
            raise RuntimeError("HDMI, framebuffer, or EDID mismatch")
        service = shell("systemctl show privilege-checker-integrity.service -p ActiveState -p Result -p ExecMainStatus")
        (out / "security-service.local.txt").write_text(service)
        evidence["security_service"] = service.strip().splitlines()
        if "Result=success" not in service or "ExecMainStatus=0" not in service:
            raise RuntimeError("security service baseline/gate failed")
        switched = sdb("root", "on")
        (out / "root-on.local.txt").write_bytes(switched.stdout + switched.stderr)
        if switched.returncode:
            raise RuntimeError("SDB root unavailable")
        elevated = True
        state = shell("cat /sys/kernel/debug/dri/0/state")
        (out / "drm-state.local.txt").write_text(state)
        evidence["active_mode"] = active_mode(state)
        if evidence["active_mode"] != "4096x2160@30":
            raise RuntimeError("active DRM mode mismatch")
        procs = shell("ps -eo pid,ppid,uid,comm,args")
        (out / "processes.local.txt").write_text(procs)
        for marker in ("/usr/bin/enlightenment", "/usr/apps/org.tizen.homescreen/bin/runner", "SystemUI.dll"):
            if marker not in procs:
                raise RuntimeError("UI process absent: " + marker)
        evidence["ui_processes_present"] = True
        if shell("cat /proc/sys/kernel/random/boot_id").strip() != evidence["boot_id"]:
            raise RuntimeError("boot ID changed")
    except BaseException as error:
        failure = repr(error)
    finally:
        if elevated:
            off = sdb("root", "off")
            (out / "root-off.local.txt").write_bytes(off.stdout + off.stderr)
            if off.returncode:
                failure = (failure or "") + "; SDB_ROOT_OFF_FAILED"
        final_uid = shell("id -u").strip()
        evidence["uid_final"] = final_uid
        if final_uid != "5001":
            failure = (failure or "") + "; UID_NOT_RESTORED"
    evidence["status"] = "BLOCKED" if failure else "READY_FOR_MANUAL_UI_CONFIRMATION"
    evidence["reason"] = failure
    (out / "result.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps({k: evidence[k] for k in ("status", "reason", "build_id", "boot_id", "uid_final")}, indent=2))
    if failure:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
