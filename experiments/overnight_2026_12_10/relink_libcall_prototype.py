#!/usr/bin/env python3
"""Exact saved-link replay: original SHA gate, E control, P prototype.

Only output and CMake dependency-file writes are redirected into --results.
All input paths and remaining linker arguments are unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def argv_for(trace, target):
    found = None
    with trace.open(errors="replace") as stream:
        for line in stream:
            if 'execve("/emul//usr/bin/lld"' not in line or target not in line:
                continue
            match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
            if not match:
                continue
            try:
                argv = json.loads(match.group(1))
            except json.JSONDecodeError:
                continue
            if "-o" in argv and argv[argv.index("-o") + 1] == target:
                found = argv
    if found is None:
        raise ValueError("exact final linker argv missing")
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--cwd", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--e-lld", type=Path, required=True)
    parser.add_argument("--p-lld", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    args.results.mkdir(parents=True, exist_ok=True)
    original = args.root / args.cwd.lstrip("/") / args.target
    if not original.is_file():
        raise SystemExit("original unstripped link output absent")
    saved = argv_for(args.trace, args.target)
    original_hash = sha(original)
    records = []
    for arm, linker in (("S0", None), ("E", args.e_lld), ("P", args.p_lld)):
        tokens = list(saved[1:])
        tokens[tokens.index("-o") + 1] = f"/var/tmp/out/{arm}.elf"
        if linker is not None:
            tokens.append(f"--why-extract=/var/tmp/out/{arm}.why")
        command = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
                   "--unshare-net", "--ro-bind", str(args.root.resolve()), "/",
                   "--tmpfs", "/var/tmp", "--dir", "/var/tmp/out",
                   "--bind", str(args.results.resolve()), "/var/tmp/out",
                   "--dir", "/var/tmp/host",
                   "--ro-bind", "/lib/x86_64-linux-gnu", "/var/tmp/host/lib",
                   "--ro-bind", "/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2", "/var/tmp/host/ld.so",
                   "--ro-bind", str((linker or args.e_lld).resolve()), "/var/tmp/host/ld.lld",
                   "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev", "--chdir", args.cwd]
        dep = next((x.split("=", 1)[1] for x in tokens if x.startswith("--dependency-file=")), None)
        if dep is not None:
            destination = Path(dep) if dep.startswith("/") else Path(args.cwd) / dep
            if not (args.root / destination.relative_to("/")).is_file():
                raise SystemExit("dependency-file overlay target absent")
            local_dep = args.results / f"{arm}.dependency-file"
            local_dep.touch()
            command += ["--bind", str(local_dep.resolve()), str(destination)]
        command += (["/emul/usr/bin/ld.lld"] if linker is None else
                    ["/var/tmp/host/ld.so", "--library-path", "/var/tmp/host/lib", "/var/tmp/host/ld.lld"])
        command += tokens
        with (args.results/f"{arm}.stdout").open("wb") as stdout, (args.results/f"{arm}.stderr").open("wb") as stderr:
            try:
                completed = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=600)
                code = completed.returncode
            except subprocess.TimeoutExpired:
                code = "TIMEOUT"
        output = args.results / f"{arm}.elf"
        row = {"arm": arm, "returncode": code,
               "sha256": sha(output) if output.is_file() else None,
               "bytes": output.stat().st_size if output.is_file() else None}
        records.append(row)
        if code != 0 or (arm == "S0" and row["sha256"] != original_hash):
            break
    result = {"target": args.target, "original_sha256": original_hash,
              "old_lld_sha256": sha(args.root / "emul/usr/bin/lld"),
              "e_lld_sha256": sha(args.e_lld), "p_lld_sha256": sha(args.p_lld),
              "s0_exact": bool(records and records[0]["sha256"] == original_hash),
              "records": records}
    (args.results / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
