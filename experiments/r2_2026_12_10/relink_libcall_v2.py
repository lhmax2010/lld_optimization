#!/usr/bin/env python3
"""Serial P2-only saved-link replay with T5's exact S0/E identity gate."""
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
    found = None
    for line in trace.open(errors="replace"):
        if 'execve("/emul//usr/bin/lld"' not in line or target not in line:
            continue
        m = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
        if m:
            try:
                argv = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            if "-o" in argv and argv[argv.index("-o") + 1] == target:
                found = argv
    if found is None:
        raise ValueError("saved final link argv missing")
    return found


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--trace", type=Path, required=True)
    p.add_argument("--cwd", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--t5", type=Path, required=True)
    p.add_argument("--p2-lld", type=Path, required=True)
    p.add_argument("--results", type=Path, required=True)
    a = p.parse_args()
    a.root = a.root.resolve(); a.t5 = a.t5.resolve(); a.results.mkdir(parents=True, exist_ok=True)
    a.results = a.results.resolve(); a.p2_lld = a.p2_lld.resolve()
    prior = json.loads((a.t5 / "result.json").read_text())
    original = a.root / a.cwd.lstrip("/") / a.target
    prior_e = next((r for r in prior["records"] if r["arm"] == "E"), None)
    if not prior["s0_exact"] or sha(original) != prior["original_sha256"] or \
       not prior_e or prior_e["returncode"] != 0 or sha(a.t5 / "E.elf") != prior_e["sha256"]:
        raise SystemExit("original/E saved-input identity gate failed")
    saved = argv_for(a.trace, a.target)
    tokens = list(saved[1:])
    tokens[tokens.index("-o") + 1] = "/var/tmp/out/P2.elf"
    tokens.append("--why-extract=/var/tmp/out/P2.why")
    cmd = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
           "--unshare-net", "--ro-bind", str(a.root), "/", "--tmpfs", "/var/tmp",
           "--dir", "/var/tmp/out", "--bind", str(a.results), "/var/tmp/out",
           "--dir", "/var/tmp/host", "--ro-bind", "/lib/x86_64-linux-gnu", "/var/tmp/host/lib",
           "--ro-bind", "/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2", "/var/tmp/host/ld.so",
           "--ro-bind", str(a.p2_lld), "/var/tmp/host/ld.lld", "--tmpfs", "/tmp",
           "--proc", "/proc", "--dev", "/dev", "--chdir", a.cwd]
    dep = next((x.split("=", 1)[1] for x in tokens if x.startswith("--dependency-file=")), None)
    if dep:
        dest = Path(dep) if dep.startswith("/") else Path(a.cwd) / dep
        if not (a.root / dest.relative_to("/")).is_file():
            raise SystemExit("dependency-file overlay prerequisite absent")
        local = a.results / "P2.dependency-file"
        local.touch()
        cmd += ["--bind", str(local), str(dest)]
    cmd += ["/var/tmp/host/ld.so", "--library-path", "/var/tmp/host/lib", "/var/tmp/host/ld.lld", *tokens]
    with (a.results / "P2.stdout").open("wb") as out, (a.results / "P2.stderr").open("wb") as err:
        try:
            run = subprocess.run(cmd, stdout=out, stderr=err, timeout=600)
            code = run.returncode
        except subprocess.TimeoutExpired:
            code = "TIMEOUT"
    output = a.results / "P2.elf"
    result = {"target": a.target, "returncode": code,
              "sha256": sha(output) if output.is_file() else None,
              "bytes": output.stat().st_size if output.is_file() else None,
              "original_sha256": prior["original_sha256"],
              "e_sha256": prior_e["sha256"], "p2_lld_sha256": sha(a.p2_lld)}
    (a.results / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    if code != 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
