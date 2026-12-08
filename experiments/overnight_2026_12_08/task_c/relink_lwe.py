#!/usr/bin/env python3
"""Link existing LWE 1.5.11 objects with parent/corrected LLD only."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = ROOT / "experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
ORIGINAL = ROOT / "experiments/arm_machine_outliner/rootless"
OUT_TREE = ORIGINAL / "out_tizen"
SUBDIR = "build_29810086/unified_common/release"
BUILD_PATH = "/home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11/out_tizen/" + SUBDIR
dry = (ORIGINAL / "baseline/link-driver-dry-run.txt").read_text().splitlines()
link_line, = (line for line in dry if line.lstrip().startswith('"/usr/bin/ld.lld"'))
link_args = shlex.split(link_line)
assert link_args[0] == "/usr/bin/ld.lld"
link_args[link_args.index("-o") + 1] = "/var/tmp/lwe.so"
# Ninja's dependency side file is an output artifact, not an ELF input.
# The reused build tree is deliberately read-only; omit this side-file only.
link_args = [arg for arg in link_args if not arg.startswith("--dependency-file=")]
link_args += ["--icf=safe", "--print-icf-sections"]
RESULT = HERE / "relink"
RESULT.mkdir(exist_ok=True)
for variant, binary in (("parent", HERE / "raw/ld.lld.parent"),
                        ("corrected", HERE / "raw/lld.corrected")):
    side = RESULT / variant
    side.mkdir(exist_ok=True)
    linker = side / "ld.lld"
    if not linker.exists():
        os.link(binary, linker)
    cmd = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
           "--unshare-net", "--unshare-pid", "--ro-bind", str(OLD), "/",
           "--ro-bind", str(OUT_TREE), BUILD_PATH.rsplit("/", 3)[0],
           "--bind", str(side), "/var/tmp", "--proc", "/proc", "--dev", "/dev",
           "--tmpfs", "/tmp", "--chdir", BUILD_PATH,
           "/emul/usr/lib64/ld-linux-x86-64.so.2", "--library-path", "/emul/usr/lib64",
           "/var/tmp/ld.lld", *link_args[1:]]
    # Replace the original /usr/bin/ld.lld argv0 with the local corrected tool.
    (side / "argv.json").write_text(json.dumps(cmd, indent=2) + "\n")
    start = time.monotonic()
    with (side / "link.log").open("w") as log:
        try:
            run = subprocess.run(["/usr/bin/time", "-v", "-o", str(side / "resources.txt"), *cmd],
                                 stdout=log, stderr=subprocess.STDOUT, timeout=600)
            code = run.returncode
        except subprocess.TimeoutExpired:
            code = 124
    output = side / "lwe.so"
    result = {"variant": variant, "exit_code": code, "elapsed_seconds": time.monotonic()-start,
              "elf_bytes": output.stat().st_size if output.exists() else None,
              "elf_sha256": hashlib.sha256(output.read_bytes()).hexdigest() if output.exists() else None}
    (side / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result, flush=True)
    if code:
        break
