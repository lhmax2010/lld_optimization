#!/usr/bin/env python3
"""Use the existing isolated ARM root for functionality only; QEMU time is ignored."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
module_spec = importlib.util.spec_from_file_location("re2_pair", HERE / "run_pair.py")
pair = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(pair)
for variant in ("baseline", "thinlto"):
    side = HERE / "runs/re2_v2" / variant
    temp = side / "var-tmp"
    shutil.copy2(HERE / "bench/re2_smoke.cc", temp / "re2_smoke.cc")
    libdir = temp / "lib"
    libdir.mkdir(exist_ok=True)
    target = next((HERE / "analysis" / variant).rglob("libre2.so.11*"))
    shutil.copy2(target.resolve(), libdir / "libre2.so.11")
    if not (libdir / "libre2.so").exists():
        (libdir / "libre2.so").symlink_to("libre2.so.11")
    prefix = pair.command(variant)
    prefix = prefix[:prefix.index("/emul/usr/bin/rpmbuild")]
    commands = (
        "armv7l-tizen-linux-gnueabi-clang++ -std=c++17 -Os -fno-lto "
        "-I/home/abuild/rpmbuild/BUILD/re2 -I/var/tmp/deps/usr/include "
        "-L/var/tmp/lib -L/var/tmp/deps/usr/lib /var/tmp/re2_smoke.cc "
        "-lre2 -o /var/tmp/re2_smoke && "
        "LD_LIBRARY_PATH=/var/tmp/lib:/var/tmp/deps/usr/lib "
        "/usr/bin/qemu-arm-static -L / /var/tmp/re2_smoke"
    )
    result = subprocess.run(prefix + ["/bin/bash", "-c", commands],
                            capture_output=True, text=True, timeout=120)
    out = {"variant": variant, "exit_code": result.returncode,
           "stdout": result.stdout, "stderr": result.stderr,
           "command": commands}
    (HERE / "analysis" / (variant + "-smoke.json")).write_text(json.dumps(out, indent=2) + "\n")
    print(variant, result.returncode, result.stdout.strip(), result.stderr[-300:])
