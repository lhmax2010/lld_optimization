#!/usr/bin/env python3
"""Bounded ARM QEMU functional checks; timing from this script is not performance evidence."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from run_pair import HERE, ROOT

PACKAGES = ("libpng", "json-c", "libwebp")


def fixture(path):
    width = height = 128
    payload = bytearray(b"P6\n128 128\n255\n")
    for y in range(height):
        for x in range(width):
            payload.extend(((x * 17 + y * 7) & 255, (x * 3 ^ y * 11) & 255, (x * y + 29) & 255))
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def main():
    records = []
    for package in PACKAGES:
        for variant in ("baseline", "thinlto"):
            side = HERE / "runs" / package / variant
            stage = side / "smoke"
            stage.mkdir(exist_ok=True)
            libs = stage / "libs"
            libs.mkdir(exist_ok=True)
            for lib in (side / "extracted").rglob("usr/lib/*"):
                if lib.is_file() or lib.is_symlink():
                    if lib.is_symlink():
                        (libs / lib.name).symlink_to(lib.readlink()) if not (libs / lib.name).exists() else None
                    else:
                        shutil.copy2(lib, libs / lib.name)
            if package == "libpng":
                build = side / "rpmbuild/BUILD/libpng-1.6.44"
                shutil.copy2(build / "pngtest", stage / "pngtest")
                shutil.copy2(build / "pngtest.png", stage / "pngtest.png")
                target = ["/tmp/stage/pngtest", "/tmp/stage/pngtest.png"]
            elif package == "json-c":
                build = side / "rpmbuild/BUILD/json-c-0.18"
                shutil.copy2(build / "tests/test1", stage / "test1")
                target = ["/tmp/stage/test1"]
            else:
                tool = next((side / "extracted").rglob("usr/bin/cwebp"))
                shutil.copy2(tool, stage / "cwebp")
                fixture(stage / "input.ppm")
                target = ["/tmp/stage/cwebp", "-quiet", "/tmp/stage/input.ppm", "-o", "/tmp/stage/output.webp"]
            cmd = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
                   "--unshare-pid", "--unshare-net", "--ro-bind", str(ROOT), "/", "--proc", "/proc",
                   "--dev", "/dev", "--tmpfs", "/tmp", "--bind", str(stage), "/tmp/stage",
                   "--ro-bind", str(libs), "/tmp/libs", "--chdir", "/tmp/stage",
                   "/usr/bin/qemu-arm", "-L", "/", "/lib/ld-linux.so.3",
                   "--library-path", "/tmp/libs:/usr/lib:/lib", *target]
            (stage / "command.json").write_text(json.dumps(cmd, indent=2)+"\n")
            try:
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
                code = proc.returncode; output = proc.stdout
            except subprocess.TimeoutExpired as exc:
                code = 124; output = exc.stdout or b""
            (stage / "output.log").write_bytes(output)
            record = {"package": package, "variant": variant, "exit_code": code,
                      "output_sha256": hashlib.sha256(output).hexdigest(),
                      "output_excerpt": output[:400].decode(errors="replace"),
                      "scope": "QEMU functional smoke only; no real ARM performance claim"}
            if package == "libwebp" and (stage / "output.webp").exists():
                record["webp_sha256"] = hashlib.sha256((stage / "output.webp").read_bytes()).hexdigest()
            records.append(record)
            print(package, variant, code, record["output_excerpt"][:80].replace("\n", " "))
    (HERE / "analysis/smoke.json").write_text(json.dumps(records, indent=2)+"\n")


if __name__ == "__main__":
    main()
