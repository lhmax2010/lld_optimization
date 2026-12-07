#!/usr/bin/env python3
"""Stage curated reproducibility evidence in the workspace GitHub clone."""

import gzip
import hashlib
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
DEST = HERE.parents[1] / "lld_optimization_publish/experiments/thinlto_platform"
assert not DEST.exists(), f"Refusing to overwrite {DEST}"
DEST.mkdir(parents=True)


def copy(path):
    relative = path.relative_to(HERE)
    target = DEST / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)


def compress(path):
    relative = path.relative_to(HERE)
    target = DEST / (str(relative) + ".gz")
    target.parent.mkdir(parents=True, exist_ok=True)
    with path.open("rb") as source, gzip.open(target, "wb", compresslevel=9) as output:
        shutil.copyfileobj(source, output)


for path in HERE.iterdir():
    if path.is_file() and (path.suffix in {".md", ".py", ".json", ".csv"} or path.name == "SHA256SUMS"):
        copy(path)

for package in ("nsjail", "libphonenumber", "lwe"):
    base = HERE / package
    for path in base.iterdir():
        if path.is_file() and path.suffix in {".diff", ".patch"}:
            copy(path)
    for side in ("baseline", "thinlto"):
        parent = base / side
        for name in ("inputs.json", "command.json", "result.json", "backend-summary.json",
                     "backend-object-validation.json"):
            path = parent / name
            if path.is_file():
                copy(path)
        for path in parent.glob("diagnostic-*-command.json"):
            copy(path)
        for path in parent.glob("*.log"):
            compress(path)
        for path in parent.glob("ninja-*.commands.txt"):
            compress(path)
        for path in (parent / "rpmbuild/RPMS").rglob("*.rpm"):
            if any(word in path.name for word in ("debuginfo", "debugsource", "devel")):
                continue
            copy(path)
        if package == "lwe":
            for profile in ("common", "tv"):
                for target in ("starfish.shared_library", "starfish.executable"):
                    path = parent / ("rpmbuild/BUILD/lightweight-web-engine-1.5.11/"
                                     f"out_tizen/build_29810086/unified_{profile}/release/CMakeFiles/{target}.rsp")
                    if path.is_file():
                        compress(path)
    for path in (base / "analysis").iterdir():
        if path.is_file() and path.suffix in {".json", ".csv", ".c", ".md"}:
            copy(path)
        elif path.is_file() and path.suffix in {".log", ".txt"}:
            compress(path)

invalid = HERE / "lwe/invalid_late_fno_lto"
for name in ("inputs.json", "command.json", "result.json"):
    path = invalid / name
    if path.is_file():
        copy(path)
for name in ("build.log", "execve.log"):
    path = invalid / name
    if path.is_file():
        compress(path)

records = []
for path in sorted(DEST.rglob("*")):
    if not path.is_file() or path.name == "PUBLISHED_SHA256SUMS":
        continue
    with path.open("rb") as file:
        records.append(f"{hashlib.file_digest(file, 'sha256').hexdigest()}  {path.relative_to(DEST)}")
(DEST / "PUBLISHED_SHA256SUMS").write_text("\n".join(records) + "\n")
print(f"staged {len(records)} files in {DEST}")
