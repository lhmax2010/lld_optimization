#!/usr/bin/env python3
"""Conservatively classify ar members as ELF, LLVM bitcode, or unknown."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import collections
import tempfile
import re


def run(*args):
    return subprocess.run(args, capture_output=True)


def kind(data):
    if data.startswith((b"BC\xc0\xde", b"\xde\xc0\x17\x0b")):
        return "BITCODE"
    if data.startswith(b"\x7fELF"):
        return "NATIVE_ELF"
    return "UNKNOWN"


def inspect(path):
    size = path.stat().st_size
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
        f.seek(0)
        header = f.read(8)
    row = {"path": str(path), "sha256": sha,
           "bytes": size, "members": [], "status": "UNKNOWN"}
    if size > 256 * 1024 * 1024:
        row["status"] = "TOO_LARGE_NEEDS_BOUNDED_SCAN"
        return row
    if header == b"!<thin>\n":
        row["status"] = "THIN_EXTERNAL_MEMBERS_NOT_AUDITED"
        return row
    if header != b"!<arch>\n":
        # Repository filelists also deliver individual relocatable .o files.
        # Classify their bytes directly rather than requiring an ar envelope.
        row["status"] = kind(header) if path.suffix == ".o" else "NOT_AR_ARCHIVE"
        return row
    listing = run("ar", "t", str(path))
    if listing.returncode or listing.stderr:
        row["diagnostic"] = listing.stderr.decode(errors="replace")
        return row
    names = listing.stdout.decode(errors="replace").splitlines()
    counts = collections.Counter(names)
    seen = collections.Counter()
    for name in names:
        seen[name] += 1
        if counts[name] > 1 and re.fullmatch(r"[A-Za-z0-9._+-]+", name):
            with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent / "archive-audit") as tmp:
                content = subprocess.run(["ar", "xN", str(seen[name]), str(path), name],
                                         cwd=tmp, capture_output=True)
                extracted = Path(tmp) / name
                payload = extracted.read_bytes() if extracted.is_file() else b""
        elif counts[name] == 1:
            content = run("ar", "p", str(path), name)
            payload = content.stdout
        else:
            content = subprocess.CompletedProcess([], 1, b"", b"unsafe duplicate member name")
            payload = b""
        member = {"name": name, "instance": seen[name], "format": kind(payload),
                  "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        if content.returncode or content.stderr:
            member["format"] = "UNKNOWN"
            member["diagnostic"] = content.stderr.decode(errors="replace")
        row["members"].append(member)
    formats = {x["format"] for x in row["members"]}
    row["status"] = ("EMPTY" if not formats else "UNKNOWN" if "UNKNOWN" in formats
                     else "MIXED" if len(formats) > 1 else next(iter(formats)))
    return row


def main(args):
    rows = [inspect(Path(x).resolve()) for x in args]
    print(json.dumps(rows, indent=2))
    return 0 if all(x["status"] not in ("UNKNOWN", "NOT_AR_ARCHIVE") for x in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
