#!/usr/bin/env python3
"""Stage one variant's runtime RPM payload under a private directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

A = Path(__file__).resolve().parent


def main(side):
    if side not in ("baseline", "candidate"):
        raise SystemExit("side must be baseline or candidate")
    root = A / "runtime" / side
    if root.exists():
        raise SystemExit(f"refusing to overwrite: {root}")
    root.mkdir(parents=True)
    rpms = [p for p in sorted((A / "artifacts" / side).glob("*.rpm"))
            if not any(token in p.name for token in ("-debuginfo-", "-debugsource-", "-devel-"))]
    if not rpms:
        raise SystemExit("no runtime RPMs")
    for rpm in rpms:
        exporter = subprocess.Popen(["rpm2cpio", str(rpm)], stdout=subprocess.PIPE)
        extractor = subprocess.run(["cpio", "-idu", "--quiet", "--no-absolute-filenames"],
                                   stdin=exporter.stdout, cwd=root, capture_output=True)
        exporter.stdout.close()
        if exporter.wait() or extractor.returncode:
            raise SystemExit(f"failed to extract {rpm.name}: {extractor.stderr[:200]!r}")
    manifest = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        with p.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest.append({"path": str(p.relative_to(root)), "bytes": p.stat().st_size,
                         "sha256": digest})
    (A / "evidence" / f"{side}-runtime-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(side, len(rpms), "RPMs", len(manifest), "files")


if __name__ == "__main__":
    main(sys.argv[1])
