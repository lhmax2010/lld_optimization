#!/usr/bin/env python3
"""Build fixed native ARM benchmark tools in the existing isolated root."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("pair", here / "run_pair.py")
pair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pair)

prefix = pair.command("harfbuzz", "baseline")
index = prefix.index("/emul/usr/bin/rpmbuild")
prefix = prefix[:index]
for i in range(len(prefix) - 2):
    if prefix[i] == "--bind" and prefix[i + 2] == "/home/abuild/rpmbuild":
        prefix[i + 1] = str(here / "bench")
        break
else:
    raise RuntimeError("build volume missing")
common = [
    "/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang", "-O2",
    "-march=armv7-a", "-mfpu=neon", "-mfloat-abi=softfp", "-mthumb",
    "-fPIE", "-pie", "-Wl,-z,relro,-z,now", "-Wl,--hash-style=gnu",
]
for name, extra in (
    ("hb_shape_bench", ["-I/usr/include/harfbuzz", "-lharfbuzz"]),
    ("bench_exec", []),
):
    cmd = prefix + common + ["/home/abuild/rpmbuild/" + name + ".c",
                             "-o", "/home/abuild/rpmbuild/" + name] + extra
    (here / ("bench/" + name + "-build-command.json")).write_text(
        json.dumps(cmd, indent=2) + "\n")
    with (here / ("bench/" + name + "-build.log")).open("wb") as log:
        result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=90)
    if result.returncode:
        raise SystemExit(result.returncode)
    out = here / "bench" / name
    print(out, out.stat().st_size, hashlib.sha256(out.read_bytes()).hexdigest())
