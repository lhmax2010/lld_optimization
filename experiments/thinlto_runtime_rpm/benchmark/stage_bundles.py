#!/usr/bin/env python3
"""Prepare private device bundles; this script does not access a device."""
import hashlib
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
RUNS=HERE.parent/"runs"
for package, bench in (("libpng","png"),("json-c","json"),("libwebp","webp")):
    for variant in ("baseline","thinlto"):
        src=RUNS/package/variant/"smoke/libs"
        out=HERE/"bundles"/package/variant
        out.mkdir(parents=True,exist_ok=True)
        (out/"libs").mkdir(exist_ok=True)
        for item in src.iterdir():
            dest=out/"libs"/item.name
            if item.is_symlink():
                if not dest.is_symlink(): dest.symlink_to(item.readlink())
            elif item.is_file():
                shutil.copy2(item,dest)
        shutil.copy2(HERE/"bin"/("bench_"+bench),out/"bench")
        identities={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(out.rglob("*")) if p.is_file() and not p.is_symlink()
                    and p.name not in ("SHA256.json","SHA256SUMS")}
        (out/"SHA256.json").write_text(json.dumps(identities,indent=2)+"\n")
        (out/"SHA256SUMS").write_text("".join(f"{digest}  {name}\n" for name,digest in identities.items()))
        print(package,variant,len(identities))
