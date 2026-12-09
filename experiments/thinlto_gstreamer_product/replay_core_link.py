#!/usr/bin/env python3
"""Read-only LLD diagnostic replay to persist ThinLTO index/backend artifacts.

This replay changes the output path and adds --save-temps. It is not an RPM build.
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

A = Path(__file__).resolve().parent
ROOT = A / "candidate-GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
TRACE = A / "evidence/candidate/core-link-execve.txt"
OUT = A / "evidence/candidate/link-replay"


def main():
    raw = TRACE.read_text()
    match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', raw)
    if not match:
        raise SystemExit("complete linker execve argv unavailable")
    args = ast.literal_eval(match.group(1))
    if "-plugin-opt=thinlto" not in args:
        raise SystemExit("actual link was not ThinLTO")
    out_index = args.index("-o") + 1
    original_output = args[out_index]
    args[out_index] = "/var/tmp/replay-core.so"
    args.append("--save-temps")
    OUT.mkdir(parents=True, exist_ok=True)
    cmd = ["bwrap", "--unshare-user", "--uid", "0", "--gid", "0", "--unshare-net",
           "--ro-bind", str(ROOT), "/", "--bind", str(OUT), "/var/tmp",
           "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev",
           "--chdir", "/home/abuild/rpmbuild/BUILD/gstreamer-1.24.11/build",
           "/emul/usr/bin/ld.lld", *args[1:]]
    (OUT / "command.json").write_text(json.dumps(cmd, indent=2) + "\n")
    with (OUT / "stdout.log").open("wb") as stdout, (OUT / "stderr.log").open("wb") as stderr:
        result = subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=300)
    files = []
    for path in sorted(OUT.iterdir()):
        if path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            files.append({"file": path.name, "bytes": path.stat().st_size, "sha256": digest})
    (OUT / "result.json").write_text(json.dumps({"returncode": result.returncode,
         "original_output": original_output, "diagnostic_output": "/var/tmp/replay-core.so",
         "added_option": "--save-temps", "files": files}, indent=2) + "\n")
    print(result.returncode, [(x["file"], x["bytes"]) for x in files])


if __name__ == "__main__":
    main()
