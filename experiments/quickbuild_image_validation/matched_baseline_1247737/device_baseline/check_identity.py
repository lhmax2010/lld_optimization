#!/usr/bin/env python3
"""Read-only image/loader/libc identity capture and post-rollback comparison."""
import argparse
import json
import pathlib
import re
import subprocess

DEVICE = "192.168.108.25:26101"


def remote(command):
    result = subprocess.run(["sdb", "-s", DEVICE, "shell", command], capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError(f"SDB failure: {result.returncode}")
    return result.stdout.decode(errors="replace").replace("\r", "")


def capture():
    raw = remote("id -u; cat /proc/sys/kernel/random/boot_id; cat /etc/tizen-build.conf; printf '@@END_BUILD@@\\n'; uname -m; uname -r; getconf PAGESIZE; cat /proc/cmdline; sha256sum /usr/lib/ld-linux.so.3 /usr/lib/libc.so.6")
    build = re.search(r'^TZ_BUILD_ID=(.*)$', raw, re.M)
    hashes = {m[2]: m[1] for m in re.finditer(r'^([0-9a-f]{64})\s+(/\S+)$', raw, re.M)}
    if not build or set(hashes) != {"/usr/lib/ld-linux.so.3", "/usr/lib/libc.so.6"}:
        raise RuntimeError("incomplete image or loader/libc identity")
    lines = raw.splitlines()
    after_build = lines.index("@@END_BUILD@@") + 1
    return dict(uid=int(lines[0]), boot_id=lines[1], build_id=build[1].strip('"'),
                arch=lines[after_build], kernel=lines[after_build + 1],
                page_size=int(lines[after_build + 2]), cmdline=lines[after_build + 3],
                file_hashes=hashes)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=pathlib.Path, required=True)
    p.add_argument("--compare", type=pathlib.Path, help="Pre-deployment Baseline identity JSON")
    a = p.parse_args()
    actual = capture()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(actual, indent=2) + "\n")
    if a.compare:
        expected = json.loads(a.compare.read_text())
        keys = ("build_id", "arch", "kernel", "page_size", "cmdline", "file_hashes", "uid")
        differences = {key: dict(expected=expected.get(key), actual=actual.get(key))
                       for key in keys if expected.get(key) != actual.get(key)}
        verdict = dict(status="PASS" if not differences else "FAIL", differences=differences,
                       boot_id_note="boot ID may differ after an authorized flash/reboot")
        (a.out.parent / (a.out.stem + "-comparison.json")).write_text(json.dumps(verdict, indent=2) + "\n")
        print(json.dumps(verdict))
        if differences:
            raise SystemExit(1)
    else:
        print(json.dumps({"status": "CAPTURED", "build_id": actual["build_id"], "uid": actual["uid"]}))


if __name__ == "__main__":
    main()
