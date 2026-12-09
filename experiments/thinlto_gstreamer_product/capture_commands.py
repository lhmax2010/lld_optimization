#!/usr/bin/env python3
"""Project full target compiler and linker execve lines from a saved GBS trace."""
import argparse
import hashlib
import json
from pathlib import Path

A = Path(__file__).resolve().parent
TARGETS = {
    "core-link": ("/emul//usr/bin/lld", "libgstreamer-1.0.so.0.2411.0"),
    "base-link": ("/emul//usr/bin/lld", "libgstbase-1.0.so.0.2411.0"),
    "launcher-link": ("/emul//usr/bin/lld", "tools/gst-launch-1.0"),
    "core-compile": ('execve("/emul//usr/bin/clang-22"', "libgstreamer-1.0.so.0.2411.0.p/gst.c.o"),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("side", choices=("baseline", "candidate"))
    args = parser.parse_args()
    trace = A / "logs" / f"{args.side}-execve.log"
    output = A / "evidence" / args.side
    output.mkdir(parents=True, exist_ok=True)
    found = {}
    with trace.open(errors="replace") as stream:
        for line in stream:
            if "execve(" not in line or "= 0" not in line:
                continue
            for name, (process, target) in TARGETS.items():
                if name not in found and process in line and target in line:
                    path = output / f"{name}-execve.txt"
                    path.write_text(line)
                    found[name] = {"file": str(path.relative_to(A)),
                                   "bytes": path.stat().st_size,
                                   "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                   "response_file_reference": "@" in line}
    (output / "command-index.json").write_text(json.dumps(found, indent=2) + "\n")
    print(json.dumps(found, indent=2))


if __name__ == "__main__":
    main()
