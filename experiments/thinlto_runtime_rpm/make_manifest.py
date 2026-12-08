#!/usr/bin/env python3
"""Hash curated experiment evidence, including all paired RPMs and device bundles."""
import hashlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
paths=[]
for relative in ("REPORT.md","run_pair.py","analyze.py","summarize.py","verify_backend.py",
                 "smoke_local.py","make_manifest.py","inputs/source-identities.json",
                 "inputs/base-source-repomd.xml","inputs/base-source-primary.xml.gz",
                 "analysis/buildroot-nevra.txt",
                 "analysis/elf-comparison.csv","analysis/elf-raw.json","analysis/summary.json",
                 "analysis/smoke.json"):
    paths.append(HERE/relative)
for src in ("libpng-1.6.44-0.src.rpm","json-c-0.18-0.src.rpm","libwebp-1.4.0-1.1.src.rpm"):
    paths.append(HERE/"inputs"/src)
for path in (HERE/"benchmark").rglob("*"):
    if path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts:
        paths.append(path)
for package in ("libpng","json-c","libwebp"):
    out=HERE/"runs"/package
    paths.append(out/"spec-switch.diff")
    for variant in ("baseline","thinlto"):
        side=out/variant
        for name in ("inputs.json","build.log","execve.log","result.json","command.json"):
            paths.append(side/name)
        spec={"libpng":"libpng.spec","json-c":"json-c.spec","libwebp":"libwebp.spec"}[package]
        paths.append(side/"rpmbuild/SOURCES"/spec)
        if package=="libpng": paths.append(side/"rpmbuild/SOURCES/armv7l-toolchain.cmake")
        for path in (side/"rpmbuild/RPMS").rglob("*.rpm"):
            paths.append(path)
        for name in ("backend-summary.json","backend-command.json","backend.log"):
            path=side/name
            if path.exists(): paths.append(path)
        if variant=="thinlto":
            other=side/"rpmbuild/OTHER"
            paths.extend(p for p in (other/"backend-cache").iterdir() if p.is_file())
            paths.append(other/"backend-diagnostic.so.index.bc")
            paths.append(other/"backend-diagnostic.so.resolution.txt")
        for name in ("command.json","output.log"):
            paths.append(side/"smoke"/name)
with (HERE/"SHA256SUMS").open("w") as stream:
    for path in sorted(set(paths)):
        assert path.is_file(),path
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        stream.write(f"{h}  {path.relative_to(HERE)}\n")
print(len(set(paths)),"evidence files")
