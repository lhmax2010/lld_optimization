#!/usr/bin/env python3
"""Hash source, result and raw log evidence without walking build intermediates."""

import hashlib
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXCLUDED = {"python-tools", "__pycache__", "extract", "BUILD", "BUILDROOT", "OTHER"}


def included(path):
    relative = path.relative_to(HERE)
    if any(part in EXCLUDED for part in relative.parts):
        return False
    if path.name == "SHA256SUMS" or path.name.endswith(".pyc"):
        return False
    if "rpmbuild" in relative.parts and path.suffix != ".rpm":
        return path.parent.name in {"SOURCES", "SPECS"} and path.name.endswith((".spec", ".patch", ".tar.gz", ".tgz"))
    return True


records = []
for directory, subdirs, files in os.walk(HERE):
    subdirs[:] = sorted(x for x in subdirs if x not in EXCLUDED)
    for name in sorted(files):
        path = Path(directory) / name
        if path.is_symlink() or not included(path):
            continue
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        records.append(f"{digest}  {path.relative_to(HERE)}")
records.sort()
(HERE / "SHA256SUMS").write_text("\n".join(records) + "\n")
print(f"hashed {len(records)} evidence files")
