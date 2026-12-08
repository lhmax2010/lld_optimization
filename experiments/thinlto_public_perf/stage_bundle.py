#!/usr/bin/env python3
"""Create a private A/B test bundle; this never contacts a device."""
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

here = Path(__file__).resolve().parent
stage = here / "bench/stage"
if stage.exists():
    raise RuntimeError("refusing to overwrite existing stage")
stage.mkdir(parents=True)
for item in ("hb_shape_bench", "bench_exec", "Estedad-VF.ttf",
             "pcm_12s_48k_stereo.wav", "run_on_arm.sh"):
    shutil.copy2(here / "bench" / item, stage / item)
for pkg in ("harfbuzz", "ffmpeg"):
    for variant in ("baseline", "thinlto"):
        source = here / "runs" / pkg / variant / "payload/usr"
        target = stage / pkg / variant / "usr"
        shutil.copytree(source, target, symlinks=True,
                        ignore=shutil.ignore_patterns("*.la", "*.a", "*.o"))
records = {}
for p in sorted(stage.rglob("*")):
    if p.is_file() and not p.is_symlink():
        records[str(p.relative_to(stage))] = hashlib.sha256(p.read_bytes()).hexdigest()
(here / "bench/stage-sha256.json").write_text(json.dumps(records, indent=2) + "\n")
with tarfile.open(here / "bench/armv7l-thinlto-public-pair.tar.gz", "w:gz") as tar:
    tar.add(stage, arcname="thinlto-public-pair")
out = here / "bench/armv7l-thinlto-public-pair.tar.gz"
print(out.stat().st_size, hashlib.sha256(out.read_bytes()).hexdigest())
