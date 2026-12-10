#!/usr/bin/env python3
"""Add R3 to an existing, SHA-exact R0/R1/R2 replay; input root stays read-only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def argv_for(trace, target):
    for line in trace.open(errors="replace"):
        if 'execve("/emul//usr/bin/lld"' not in line or target not in line:
            continue
        m = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
        if m:
            try:
                args = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            if "-o" in args and args[args.index("-o") + 1] == target:
                return args
    raise ValueError("final linker argv not found")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--trace", type=Path, required=True)
    p.add_argument("--cwd", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--existing", type=Path, required=True)
    a = p.parse_args()
    a.root = a.root.resolve()
    a.existing = a.existing.resolve()
    prior = json.loads((a.existing / "result.json").read_text())
    original = a.root / a.cwd.lstrip("/") / a.target
    if not prior.get("r0_exact") or sha(original) != prior["original_sha256"]:
        raise SystemExit("R0 identity gate failed")
    if sha(a.root / "emul/usr/bin/lld") != prior["old_lld_sha256"]:
        raise SystemExit("original LLD identity gate failed")
    saved = argv_for(a.trace, a.target)
    args = list(saved[1:])
    args[args.index("-o") + 1] = "/var/tmp/out/R3.elf"
    args += ["--icf=safe", "--print-icf-sections"]
    cmd = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
           "--unshare-net", "--ro-bind", str(a.root), "/", "--tmpfs", "/var/tmp",
           "--dir", "/var/tmp/out", "--bind", str(a.existing), "/var/tmp/out",
           "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev", "--chdir", a.cwd]
    dep = next((x.split("=", 1)[1] for x in args if x.startswith("--dependency-file=")), None)
    if dep is not None:
        dest = Path(dep) if dep.startswith("/") else Path(a.cwd) / dep
        if not (a.root / dest.relative_to("/")).is_file():
            raise SystemExit("dependency-file overlay prerequisite absent")
        local = a.existing / "R3.dependency-file"
        local.touch()
        cmd += ["--bind", str(local), str(dest)]
    cmd += ["/emul/usr/bin/ld.lld", *args]
    with (a.existing / "R3.stdout").open("wb") as out, (a.existing / "R3.stderr").open("wb") as err:
        try:
            result = subprocess.run(cmd, stdout=out, stderr=err, timeout=600)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = "TIMEOUT"
    elf = a.existing / "R3.elf"
    record = {"target": a.target, "returncode": code,
              "sha256": sha(elf) if elf.is_file() else None,
              "bytes": elf.stat().st_size if elf.is_file() else None,
              "r0_sha256": prior["original_sha256"], "old_lld_sha256": prior["old_lld_sha256"]}
    (a.existing / "r3-result.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record))
    if code != 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
