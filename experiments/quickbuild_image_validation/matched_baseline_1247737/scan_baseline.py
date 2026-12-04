#!/usr/bin/env python3
"""Reuse the frozen Phase 4A read-only ext4/ELF scanner for QB 1247737."""
import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "experiments/guarded_relr_image_validation/1245047/scripts/inventory.py"


def main():
    identity = json.loads((HERE / "baseline-identity.json").read_text())
    download = json.loads((HERE / "baseline-download.json").read_text())
    if identity["official_sha256"] != download["sha256"]:
        raise ValueError("download identity mismatch")
    aliases = {
        "reference-download.json": "../baseline-download.json",
        "reference-images_tizen-headed-armv7l.packages": "baseline-packages",
        "reference-images_tizen-headed-armv7l.files": "baseline-files",
    }
    for name, target in aliases.items():
        link = HERE / "raw" / name
        if not link.exists():
            link.symlink_to(target)
    spec = importlib.util.spec_from_file_location("frozen_inventory", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = HERE
    module.main("baseline", identity["snapshot"].removeprefix("tizen-unified-toolchain_"))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
