#!/usr/bin/env python3
"""Archive completed Baseline, then stage a clean Candidate dependency root."""
import hashlib
import json
from pathlib import Path
import shutil

A = Path(__file__).resolve().parent
BASE = A / "GBS-ROOT"
CAND = A / "candidate-GBS-ROOT"
SOURCE = A / "candidate-source/packaging"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    log = (A / "logs/baseline-build.log").read_text(errors="replace")
    if "=== Total succeeded built packages: (1) ===" not in log:
        raise SystemExit("Baseline success marker missing; refusing Candidate staging")
    rpm_dir = BASE / "local/repos/tizen_unified_standard/armv7l/RPMS"
    rpms = sorted(rpm_dir.rglob("*.rpm"))
    if not rpms:
        raise SystemExit("Baseline RPMs missing")
    artifact_dir = A / "artifacts/baseline"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    for rpm in rpms:
        dest = artifact_dir / rpm.name
        if dest.exists():
            raise SystemExit(f"refusing overwrite: {dest}")
        shutil.copy2(rpm, dest)
    (A / "evidence/baseline-rpms.json").write_text(json.dumps([
        {"rpm": p.name, "bytes": p.stat().st_size, "sha256": sha(p)}
        for p in sorted(artifact_dir.glob("*.rpm"))], indent=2) + "\n")
    for name in ("execve.log", "build-resources.txt"):
        src = A / "logs" / name
        dest = A / "logs" / ("baseline-" + name)
        if src.exists():
            if dest.exists():
                raise SystemExit(f"refusing overwrite: {dest}")
            src.rename(dest)
    source_root = CAND / "local/sources/tizen_unified_standard/gstreamer-1.24.11-42"
    if source_root.exists():
        raise SystemExit("Candidate source already staged")
    source_root.mkdir(parents=True)
    for src in sorted(SOURCE.iterdir()):
        if src.is_file():
            shutil.copy2(src, source_root / src.name)
    (A / "evidence/candidate-sources.json").write_text(json.dumps([
        {"file": p.name, "bytes": p.stat().st_size, "sha256": sha(p)}
        for p in sorted(source_root.iterdir()) if p.is_file()], indent=2) + "\n")
    old_cache = BASE / "local/cache"
    new_cache = CAND / "local/cache"
    if new_cache.exists():
        raise SystemExit("Candidate cache already exists")
    shutil.copytree(old_cache, new_cache, copy_function=shutil.copy2)
    print(f"Archived {len(rpms)} Baseline RPMs; staged Candidate with matching cache")


if __name__ == "__main__":
    main()
