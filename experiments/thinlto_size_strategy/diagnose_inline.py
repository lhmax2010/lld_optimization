#!/usr/bin/env python3
"""Relink existing libphonenumber bitcode once for inliner remarks only.

Writes only under this experiment's diagnostic directory. No RPM build.
"""

import hashlib
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "experiments/thinlto_platform/libphonenumber/thinlto"
DEST = Path(__file__).resolve().parent / "diagnostic"


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    old = json.loads((OLD / "diagnostic-phonenumber-shared-command.json").read_text())
    cmd = list(old)
    i = cmd.index("--bind", cmd.index("--ro-bind") + 1)
    assert cmd[i + 1] == str(OLD / "rpmbuild")
    cmd[i] = "--ro-bind"
    i = cmd.index("--tmpfs")
    assert cmd[i + 1] == "/tmp"
    cmd[i + 2:i + 2] = ["--bind", str(DEST), "/tmp/thinlto-study"]
    shell = cmd[cmd.index("-c") + 1]
    shell = shell.replace(
        "--dependency-file=CMakeFiles/phonenumber-shared.dir/link.d",
        "--dependency-file=/tmp/thinlto-study/link.d")
    shell = shell.replace("/home/abuild/rpmbuild/OTHER/libphonenumber-diagnostic",
                          "/tmp/thinlto-study/libphonenumber-diagnostic")
    shell = shell.replace("/home/abuild/rpmbuild/OTHER/thinlto-cache",
                          "/tmp/thinlto-study/cache")
    # LLD --save-temps writes per-input .bc beside the original bitcode.
    # The original inputs are deliberately read-only, so omit diagnostics only.
    shell = shell.replace(" -Wl,--save-temps", "")
    shell += (" -Wl,--opt-remarks-filename,/tmp/thinlto-study/inline.yaml"
              " -Wl,--opt-remarks-passes,inline")
    cmd[cmd.index("-c") + 1] = shell
    (DEST / "command.json").write_text(json.dumps(cmd, indent=2) + "\n")
    start = time.monotonic()
    with (DEST / "stdout.log").open("wb") as stdout, (DEST / "stderr.log").open("wb") as stderr:
        process = subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=480)
    result = {"exit_code": process.returncode,
              "elapsed_seconds": round(time.monotonic() - start, 3)}
    for name in ("inline.yaml", "libphonenumber-diagnostic"):
        path = DEST / name
        if path.exists():
            result[name] = {"bytes": path.stat().st_size,
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    (DEST / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    main()
