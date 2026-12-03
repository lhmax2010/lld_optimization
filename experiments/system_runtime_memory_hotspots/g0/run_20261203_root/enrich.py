#!/usr/bin/env python3
"""Join observed G0 mappings with prior ELF inventories using device hashes."""
import collections
import csv
import pathlib
import re
import statistics

OUT = pathlib.Path(__file__).resolve().parent
ROOT = OUT.parents[3]
INVENTORIES = {
    "old_baseline": ROOT / "experiments/quickbuild_image_validation/p0/baseline-elf-inventory.csv",
    "icf": ROOT / "experiments/quickbuild_image_validation/p0/icf-elf-inventory.csv",
    "relr": ROOT / "experiments/guarded_relr_image_validation/1245047/candidate-elf-inventory.csv",
}


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    inventory = {label: {r["path"]: r for r in read_csv(path)} for label, path in INVENTORIES.items()}
    hashes = {}
    for line in (OUT / "device-hashes.local.txt").read_text().splitlines():
        match = re.match(r"^([0-9a-f]{64})\s+(/\S+)$", line.strip())
        if match:
            hashes[match[2]] = match[1]
    paths = (OUT / "hashed-paths.local.txt").read_text().splitlines()
    owners = (OUT / "device-owners.local.txt").read_text().splitlines()
    if len(paths) != len(owners):
        raise ValueError("RPM owner output not positionally complete")
    packages = {p: owner if not owner.startswith("error:") else "UNKNOWN" for p, owner in zip(paths, owners)}
    files = read_csv(OUT / "file-hotspots.local.csv")
    rows = []
    for item in files:
        path = item["path"]
        if not any(path in inv for inv in inventory.values()):
            continue
        exact = [(label, inv) for label, db in inventory.items()
                 if (inv := db.get(path)) and hashes.get(path) == inv["sha256"]]
        representative = exact[0][1] if exact else None
        row = dict(rank=len(rows)+1, path=path,
                   device_sha256=hashes.get(path, "UNKNOWN"),
                   installed_rpm=packages.get(path, "UNKNOWN"),
                   inventory_match="HASH_MATCH:" + ",".join(label for label, _ in exact) if exact
                   else ("HASH_MISMATCH" if path in hashes else "HASH_UNKNOWN"),
                   pss_kib_median=item["pss_kib_median"], pss_kib_range=item["pss_kib_range"],
                   private_dirty_kib_median=item["private_dirty_kib_median"],
                   shared_clean_kib_median=item["shared_clean_kib_median"],
                   code_rss_kib_median=item["code_rss_kib_median"],
                   swap_pss_kib_median=item["swap_pss_kib_median"],
                   mapped_processes_max=item["mapped_processes_max"],
                   exact_elf_text_bytes=representative[".text"] if representative else "UNKNOWN",
                   exact_elf_dynsym_bytes=representative[".dynsym"] if representative else "UNKNOWN",
                   exact_elf_dynstr_bytes=representative[".dynstr"] if representative else "UNKNOWN",
                   exact_elf_reldyn_bytes=representative[".rel.dyn"] if representative else "UNKNOWN",
                   exact_elf_relative_count=representative["relative_relocations"] if representative else "UNKNOWN",
                   exact_elf_relr=representative["relr"] if representative else "UNKNOWN")
        rows.append(row)
    write_csv(OUT / "elf-hotspots-top30.csv", rows[:30])
    processes = read_csv(OUT / "process-snapshots.local.csv")
    groups = collections.defaultdict(list)
    for item in processes:
        groups[(item["pid"], item["starttime"], item["name"], item["exe"])].append(item)
    ranked = []
    for (pid, start, name, exe), samples in groups.items():
        if len({x["snapshot"] for x in samples}) != 3:
            continue
        ranked.append(dict(name=name, exe=exe,
                           pss_kib_median=statistics.median(int(x["pss_kib"]) for x in samples),
                           private_dirty_kib_median=statistics.median(int(x["private_dirty_kib"]) for x in samples),
                           shared_clean_kib_median=statistics.median(int(x["shared_clean_kib"]) for x in samples),
                           code_rss_kib_median=statistics.median(int(x["code_rss_kib"]) for x in samples),
                           swap_pss_kib_median=statistics.median(int(x["swap_pss_kib"]) for x in samples)))
    ranked.sort(key=lambda x: x["pss_kib_median"], reverse=True)
    for index, row in enumerate(ranked[:30], 1):
        row["rank"] = index
    write_csv(OUT / "process-hotspots-top30.csv", ranked[:30])
    print(f"ELF path candidates={len(rows)}; top30 exact hashes={sum(x['inventory_match'].startswith('HASH_MATCH') for x in rows[:30])}; stable processes={len(ranked)}")


if __name__ == "__main__":
    main()
