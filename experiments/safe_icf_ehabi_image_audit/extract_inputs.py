#!/usr/bin/env python3
"""Replay only: extract the 855 preselected ELF pairs from existing image archives."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "quickbuild_image_validation/matched_baseline_1247737"
ARCHIVES = {
    "baseline": (BASE / "downloads/tizen-unified-toolchain_20261203.094314_tizen-headed-armv7l.tar.gz",
                 "3a47ea9c7ea05c3f9756ecd265694996a04cc52e23e269c1f0ff93f46c536207"),
    "icf": (HERE.parent / "quickbuild_image_validation/p0/downloads/tizen-unified-toolchain_20261202.093331_tizen-headed-armv7l.tar.gz",
            "643362c7a9939a2c9a32516f1223e22bf802b2feb638ea52c6871d682ddb8223"),
}


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    selected = json.loads((HERE / "selection.json").read_text())
    if len(selected) != 855 or shutil.disk_usage(HERE).free < 4 * 1024**3:
        raise RuntimeError("selection or scratch space mismatch")
    for variant, (archive, expected) in ARCHIVES.items():
        if sha(archive) != expected:
            raise RuntimeError(f"{variant}: archive hash mismatch")
        target = HERE / "scratch" / variant
        (target / "elf").mkdir(parents=True, exist_ok=True)
        image = target / "rootfs.img"
        if not image.exists():
            with tarfile.open(archive, "r:gz") as tar, image.open("wb") as output:
                member = tar.extractfile("rootfs.img")
                if member is None:
                    raise RuntimeError("rootfs.img missing")
                shutil.copyfileobj(member, output, 4 * 1024 * 1024)
        command_file = target / "dump.commands"
        command_file.write_text("".join(
            f"dump {r['path']} {target / 'elf' / ('%04d.elf' % r['index'])}\n"
            for r in selected))
        with (target / "dump.log").open("w") as log:
            subprocess.run(["debugfs", "-f", str(command_file), str(image)],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
        key = "baseline_sha256" if variant == "baseline" else "candidate_sha256"
        for r in selected:
            item = target / "elf" / f"{r['index']:04d}.elf"
            if not item.is_file() or sha(item) != r[key]:
                raise RuntimeError(f"{variant}: extracted ELF mismatch: {r['path']}")
    print("verified 855 pairs / 1710 ELF hashes")


if __name__ == "__main__":
    main()
