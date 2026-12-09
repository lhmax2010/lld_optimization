#!/usr/bin/env python3
"""Serial, isolated ThinLTO linker replay for selected saved GStreamer DSO."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_argv(trace, output):
    with trace.open(errors="replace") as stream:
        for line in stream:
            if 'execve("/emul//usr/bin/lld"' not in line or output not in line:
                continue
            match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
            if not match:
                continue
            argv = json.loads(match.group(1))
            if "-o" in argv and argv[argv.index("-o")+1] == output:
                return argv
    raise ValueError("complete final LLD argv not found")


def imports(path):
    run = subprocess.run(["readelf", "-W", "--dyn-syms", str(path)],
                         capture_output=True, text=True, check=True)
    names = set()
    for line in run.stdout.splitlines():
        match = re.match(r"\s*\d+:\s+\S+\s+\d+\s+\S+\s+\S+\s+\S+\s+UND\s+(\S+)", line)
        if match:
            names.add(match.group(1))
    return names


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--trace", type=Path, required=True)
    p.add_argument("--output-relpath", required=True)
    p.add_argument("--helper", action="append", required=True)
    p.add_argument("--results", type=Path, required=True)
    args = p.parse_args()
    out = args.results.resolve()
    out.mkdir(parents=True, exist_ok=True)
    original = args.root/"home/abuild/rpmbuild/BUILD/gstreamer-1.24.11/build"/args.output_relpath
    if not original.is_file():
        raise SystemExit("original build output is absent")
    argv = find_argv(args.trace, args.output_relpath)
    original_hash = sha(original)
    records = []
    for arm in ("R0", "R1"):
        copy = list(argv[1:])
        copy[copy.index("-o")+1] = f"/var/tmp/{arm}.so"
        if arm == "R1":
            copy += [f"--undefined={name}" for name in args.helper]
            copy += ["--why-extract=/var/tmp/why-extract.txt"]
        cmd = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
               "--unshare-net", "--ro-bind", str(args.root.resolve()), "/",
               "--bind", str(out), "/var/tmp", "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev",
               "--chdir", "/home/abuild/rpmbuild/BUILD/gstreamer-1.24.11/build",
               "/emul/usr/bin/ld.lld", *copy]
        with (out/f"{arm}.stdout").open("wb") as stdout, (out/f"{arm}.stderr").open("wb") as stderr:
            run = subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=600)
        output = out/f"{arm}.so"
        record = {"arm": arm, "returncode": run.returncode,
                  "output_sha256": sha(output) if output.is_file() else None,
                  "output_bytes": output.stat().st_size if output.is_file() else None,
                  "helper_imports": sorted(x for x in imports(output) if x.split("@",1)[0] in args.helper)
                  if output.is_file() else []}
        records.append(record)
        if run.returncode or (arm == "R0" and record["output_sha256"] != original_hash):
            break
    data = {"target": Path(args.output_relpath).name, "original_sha256": original_hash,
            "linker_sha256": sha(args.root/"emul/usr/bin/lld"),
            "r0_identical": bool(records and records[0]["output_sha256"] == original_hash),
            "helpers_requested": args.helper, "records": records,
            "why_extract_sha256": sha(out/"why-extract.txt") if (out/"why-extract.txt").is_file() else None}
    (out/"result.json").write_text(json.dumps(data, indent=2)+"\n")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
