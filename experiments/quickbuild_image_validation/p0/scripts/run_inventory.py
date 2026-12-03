"""Reuse the frozen Phase 4A ELF inventory code on the two new archives."""
import importlib.util
import json
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parents[1]
WORKSPACE = OUT.parents[2]
OLD = WORKSPACE / "experiments/guarded_relr_image_validation/1245047/scripts/inventory.py"


def main():
    evidence = {x["label"]: x for x in json.loads(
        (OUT / "download-verification.json").read_text())}
    raw = OUT / "raw"
    for label in ("baseline", "icf"):
        (raw / f"{label}-download.json").write_text(json.dumps(evidence[label], indent=2))
    for suffix in ("download.json", "images_tizen-headed-armv7l.packages",
                   "images_tizen-headed-armv7l.files"):
        alias = raw / f"reference-{suffix}"
        target = raw / f"baseline-{suffix}"
        if not alias.exists():
            alias.symlink_to(target.name)
    spec = importlib.util.spec_from_file_location("phase4a_inventory", OLD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.OUT = OUT
    for label, snap in (("baseline", "20261202.093440"),
                        ("icf", "20261202.093331")):
        print("SCANNING", label, flush=True)
        mod.main(label, snap)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
