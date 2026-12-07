#!/usr/bin/env python3
"""Bounded C1/C2/C3 check using the existing headed ARMv7l image and export diffs."""

import collections
import csv
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1]
IMAGE = HERE / "consumer-check/image/rootfs.img"
INVENTORY = WORK / "experiments/quickbuild_image_validation/matched_baseline_1247737/baseline-elf-details.json.gz"
THIN = WORK / "experiments/thinlto_platform"
OUT = HERE / "consumer-check"
sys.path.insert(0, str(THIN / "python-tools"))
from elftools.elf.elffile import ELFFile  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def diff_rows(package, common_only=False):
    with (THIN / package / "analysis/export-diff.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["direction"] == "removed"]
    if common_only:
        rows = [r for r in rows if "/common/" in r["elf"]]
    return rows


def dump(paths):
    dest = OUT / "extracted"
    dest.mkdir(parents=True, exist_ok=True)
    commands = []
    mapping = {}
    for path in sorted(paths):
        out = dest / path.lstrip("/").replace("/", "__")
        commands.append(f"dump {path} {out}")
        mapping[path] = out
    cmdfile = OUT / "debugfs-commands.txt"
    cmdfile.write_text("\n".join(commands) + "\n")
    result = subprocess.run(["debugfs", "-f", str(cmdfile), str(IMAGE)],
                            capture_output=True, text=True, timeout=180)
    (OUT / "debugfs.stdout.log").write_text(result.stdout)
    (OUT / "debugfs.stderr.log").write_text(result.stderr)
    return mapping, result.returncode


def inspect(path, lost):
    with path.open("rb") as f:
        elf = ELFFile(f)
        dynsym = elf.get_section_by_name(".dynsym")
        rodata = elf.get_section_by_name(".rodata")
        und = {s.name for s in dynsym.iter_symbols() if s["st_shndx"] == "SHN_UNDEF"} if dynsym else set()
        data = rodata.data() if rodata else b""
    return {"bytes": path.stat().st_size, "sha256": sha(path),
            "undefined_hits": sorted(und & lost),
            "rodata_string_hits": sorted(s for s in lost if s.encode() in data),
            "rodata_bytes": len(data)}


def main():
    assert IMAGE.is_file(), IMAGE
    inventory = json.load(gzip.open(INVENTORY, "rt"))
    by_path = {x["path"]: x for x in inventory}
    targets = {}
    for package, common_only in (("libphonenumber", False), ("lwe", True)):
        rows = diff_rows(package, common_only)
        for row in rows:
            path = "/" + row["elf"].lstrip("/")
            targets.setdefault(path, set()).add(row["name"])
    direct = {}
    for path, lost in targets.items():
        metadata = by_path.get(path)
        if not metadata:
            direct[path] = {"status": "NOT_IN_IMAGE", "consumers": []}
            continue
        soname = metadata.get("soname") or Path(path).name
        direct[path] = {"soname": soname,
                        "consumers": [x["path"] for x in inventory if soname in x.get("needed", [])]}
    direct_paths = {p for value in direct.values() for p in value["consumers"]}
    # Extra known wrapper/loader entry points are only a bounded C2 sample.
    extra = {"/usr/bin/contacts-service-ipcd", "/usr/lib/libphonenumber-utils.so.0.2.11",
             "/usr/lib/lwe/common/liblightweight-web-engine.common.so"}
    selected = {p for p in direct_paths | extra if p in by_path}
    extracted, code = dump(selected)
    assert code == 0 and all(p.is_file() for p in extracted.values()), "debugfs extraction failed"
    checks = {}
    for target, lost in targets.items():
        consumers = {}
        for consumer in sorted(set(direct[target]["consumers"]) | extra):
            if consumer in extracted:
                consumers[consumer] = inspect(extracted[consumer], lost)
        checks[target] = {"lost_export_count": len(lost), "direct": direct[target],
                          "selected_consumer_checks": consumers,
                          "direct_C1_hits": sorted({s for c in direct[target]["consumers"]
                                                    if c in consumers for s in consumers[c]["undefined_hits"]})}
    classification = {}
    for package, common_only in (("libphonenumber", False), ("lwe", True)):
        rows = diff_rows(package, common_only)
        kinds = collections.Counter()
        unsafe = []
        for row in rows:
            name, typ = row["name"], row["type"]
            kind = "FUNC" if typ == "FUNC" else "VTABLE" if name.startswith("_ZTV") else "OTHER_OBJECT"
            kinds[kind] += 1
            if name.startswith(("_ZTI", "_ZTS", "_ZGV")) or kind == "OTHER_OBJECT":
                unsafe.append(name)
        classification[package] = {"types": dict(kinds), "C3_disallowed": sorted(set(unsafe))}
    result = {"image_rootfs_sha256": sha(IMAGE), "inventory_sha256": sha(INVENTORY),
              "selected_elf_count": len(extracted), "targets": checks,
              "C3": classification,
              "scope": "C1 complete for direct DT_NEEDED consumers in this image; C2 sampled only. SDK, runtime dlsym, plugins and other images remain UNKNOWN."}
    (OUT / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"selected_elf_count": result["selected_elf_count"],
                      "targets": {k: {"lost": v["lost_export_count"], "direct": len(v["direct"]["consumers"]),
                                      "C1_hits": len(v["direct_C1_hits"])} for k, v in checks.items()},
                      "C3_disallowed": {k: len(v["C3_disallowed"]) for k,v in classification.items()}}, indent=2))


if __name__ == "__main__":
    main()
