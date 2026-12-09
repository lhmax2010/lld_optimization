#!/usr/bin/env python3
"""Replay an exact saved ARM link and compare new-LD ICF none/safe arms."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def argv_for(trace, target):
    with trace.open(errors="replace") as stream:
        for line in stream:
            if 'execve("/emul//usr/bin/lld"' not in line or target not in line:
                continue
            m = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
            if not m:
                continue
            try:
                argv = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            if "-o" in argv and argv[argv.index("-o")+1] == target:
                return argv
    raise ValueError("exact final linker argv missing")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--trace", type=Path, required=True)
    p.add_argument("--cwd", required=True, help="build-root internal absolute working directory")
    p.add_argument("--target", required=True, help="argv -o value relative to --cwd")
    p.add_argument("--new-lld", type=Path, required=True)
    p.add_argument("--results", type=Path, required=True)
    args = p.parse_args()
    args.results.mkdir(parents=True, exist_ok=True)
    original = args.root/args.cwd.lstrip("/")/args.target
    if not original.is_file():
        raise SystemExit("original unstripped link output absent")
    saved = argv_for(args.trace, args.target)
    original_hash = sha(original)
    records = []
    for arm in ("R0", "R1", "R2"):
        tokens = list(saved[1:])
        tokens[tokens.index("-o")+1] = f"/var/tmp/out/{arm}.elf"
        if arm == "R1":
            tokens += ["--icf=none"]
        elif arm == "R2":
            tokens += ["--icf=safe", "--print-icf-sections"]
        command = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
                   "--unshare-net", "--ro-bind", str(args.root.resolve()), "/",
                   "--tmpfs", "/var/tmp", "--dir", "/var/tmp/out", "--bind", str(args.results.resolve()), "/var/tmp/out",
                   "--dir", "/var/tmp/host", "--ro-bind", "/lib/x86_64-linux-gnu", "/var/tmp/host/lib",
                   "--ro-bind", "/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2", "/var/tmp/host/ld.so",
                   "--ro-bind", str(args.new_lld.resolve()), "/var/tmp/host/ld.lld",
                   "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev", "--chdir", args.cwd]
        # CMake may give LLD a dependency-file path under the read-only input
        # tree. Overlay that single existing file with a private writable copy
        # so the original linker argv and the input tree remain unchanged.
        dep = next((x.split("=", 1)[1] for x in tokens if x.startswith("--dependency-file=")), None)
        if dep is not None:
            destination = Path(dep) if dep.startswith("/") else Path(args.cwd)/dep
            original_dep = args.root/destination.relative_to("/")
            if not original_dep.is_file():
                raise SystemExit("dependency-file overlay target absent")
            local_dep = args.results/f"{arm}.dependency-file"
            local_dep.touch()
            command += ["--bind", str(local_dep.resolve()), str(destination)]
        command += (["/emul/usr/bin/ld.lld"] if arm == "R0" else
                    ["/var/tmp/host/ld.so", "--library-path", "/var/tmp/host/lib", "/var/tmp/host/ld.lld"])
        command += tokens
        with (args.results/f"{arm}.stdout").open("wb") as stdout, (args.results/f"{arm}.stderr").open("wb") as stderr:
            try:
                run = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=600)
                code = run.returncode
            except subprocess.TimeoutExpired:
                code = "TIMEOUT"
        out = args.results/f"{arm}.elf"
        row = {"arm": arm, "returncode": code, "sha256": sha(out) if out.is_file() else None,
               "bytes": out.stat().st_size if out.is_file() else None}
        records.append(row)
        if code != 0 or (arm == "R0" and row["sha256"] != original_hash):
            break
    data = {"target": Path(args.target).name, "original_sha256": original_hash,
            "old_lld_sha256": sha(args.root/"emul/usr/bin/lld"),
            "new_lld_sha256": sha(args.new_lld), "r0_exact": bool(records and records[0]["sha256"] == original_hash),
            "records": records}
    (args.results/"result.json").write_text(json.dumps(data, indent=2)+"\n")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
