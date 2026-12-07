#!/usr/bin/env python3
"""Relink existing LWE common bitcode once for inliner remarks only."""

import hashlib
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "experiments/thinlto_platform/lwe/thinlto"
DEST = Path(__file__).resolve().parent / "diagnostic-lwe"


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    cmd = json.loads((OLD / "diagnostic-common-command.json").read_text())
    i = cmd.index("--bind", cmd.index("--ro-bind") + 1)
    assert cmd[i + 1] == str(OLD / "rpmbuild")
    cmd[i] = "--ro-bind"
    i = cmd.index("--tmpfs")
    assert cmd[i + 1] == "/tmp"
    cmd[i + 2:i + 2] = ["--bind", str(DEST), "/tmp/thinlto-study"]
    shell = cmd[cmd.index("-c") + 1]
    shell = shell.replace(
        "--dependency-file=CMakeFiles/starfish.shared_library.dir/link.d",
        "--dependency-file=/tmp/thinlto-study/link.d")
    shell = shell.replace("/home/abuild/rpmbuild/OTHER/lwe-common-diagnostic.so",
                          "/tmp/thinlto-study/lwe-common-diagnostic.so")
    shell = shell.replace("/home/abuild/rpmbuild/OTHER/thinlto-cache",
                          "/tmp/thinlto-study/cache")
    # --save-temps writes next to inputs; the old build tree stays read-only.
    shell = shell.replace(" -Wl,--save-temps", "")
    shell += (" -Wl,--opt-remarks-filename,/tmp/thinlto-study/inline.yaml"
              " -Wl,--opt-remarks-passes,inline")
    cmd[cmd.index("-c") + 1] = shell
    (DEST / "command.json").write_text(json.dumps(cmd, indent=2) + "\n")
    start = time.monotonic()
    with (DEST / "stdout.log").open("wb") as stdout, (DEST / "stderr.log").open("wb") as stderr:
        process = subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=600)
    result = {"exit_code": process.returncode,
              "elapsed_seconds": round(time.monotonic() - start, 3)}
    path = DEST / "lwe-common-diagnostic.so"
    if path.exists():
        result["output"] = {"bytes": path.stat().st_size,
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    (DEST / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    main()
