#!/usr/bin/env python3
"""Reuse P0 comparison code with the new 1247737 baseline and old candidates."""
import csv
import gzip
import importlib.util
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P0 = ROOT / "experiments/quickbuild_image_validation/p0"
RELR = ROOT / "experiments/guarded_relr_image_validation/1245047"
CODE = P0 / "scripts/analyze.py"
spec = importlib.util.spec_from_file_location("p0_analysis", CODE)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
old.SECTIONS.append(".data.rel.ro")


def read_gzip(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def load_pages(item, size_key):
    pages = set()
    for seg in item["loads"]:
        size = seg[size_key]
        pages.update(range(seg["vaddr"] // 4096, (seg["vaddr"] + size + 4095) // 4096))
    return len(pages)


def relro_pages(item):
    pages = set()
    for seg in item["relro"]:
        pages.update(range(seg["vaddr"] // 4096, (seg["vaddr"] + seg["memsz"] + 4095) // 4096))
    return len(pages)


def main():
    alias = HERE / "raw/baseline-images_tizen-headed-armv7l.packages"
    if not alias.exists():
        alias.symlink_to("baseline-packages")
    elfs = {
        "baseline": read_gzip(HERE / "baseline-elf-details.json.gz"),
        "icf": read_gzip(P0 / "icf-elf-details.json.gz"),
        "relr": read_gzip(RELR / "candidate-elf-details.json.gz"),
    }
    old.OUT = HERE
    rpms = {"baseline": old.installed_rpms("baseline"), "relr": old.installed_rpms("relr")}
    old.OUT = P0
    rpms["icf"] = old.installed_rpms("icf")
    old.OUT = HERE
    summary = {}
    for label, items in elfs.items():
        scan = json.loads((HERE / "baseline-scan-summary.json" if label == "baseline" else
                           P0 / "icf-scan-summary.json" if label == "icf" else
                           RELR / "candidate-scan-summary.json").read_text())
        download = json.loads((HERE / "baseline-download.json" if label == "baseline" else
                               P0 / "raw/icf-download.json" if label == "icf" else
                               RELR / "raw/candidate-download.json").read_text())
        summary[label] = {**old.totals(items),
                          "partitions": {pathlib.PurePosixPath(x["name"]).name: x["size"] for x in scan["partitions"]},
                          "download_bytes": download["bytes"], "download_sha256": download["sha256"],
                          "rpm_count": len(rpms[label]),
                          "rpm_total_bytes": sum(x["bytes"] for x in rpms[label].values()),
                          "pt_load_file_pages_4k": sum(load_pages(x, "filesz") for x in items),
                          "pt_load_mem_pages_4k": sum(load_pages(x, "memsz") for x in items),
                          "relro_pages_4k": sum(relro_pages(x) for x in items)}
    page_rows = []
    baseline_by_path = {x["path"]: x for x in elfs["baseline"]}
    for label in ("icf", "relr"):
        summary[label]["comparison_to_baseline"] = old.compare(
            label, elfs["baseline"], elfs[label], rpms["baseline"], rpms[label])
        for item in elfs[label]:
            before = baseline_by_path.get(item["path"])
            if before is None:
                continue
            row = dict(candidate=label, path=item["path"], package=item["package"],
                       source_match=before["source"] == item["source"],
                       version_match=before["package_version"] == item["package_version"],
                       baseline_sha256=before["sha256"], candidate_sha256=item["sha256"])
            for key, fn in (("load_file_pages_4k", lambda x: load_pages(x, "filesz")),
                            ("load_mem_pages_4k", lambda x: load_pages(x, "memsz")),
                            ("relro_pages_4k", relro_pages)):
                a, b = fn(before), fn(item)
                row.update({"baseline_"+key: a, "candidate_"+key: b, "delta_"+key: b-a})
            page_rows.append(row)
    with (HERE / "pt-load-page-pairs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(page_rows[0]), lineterminator="\n")
        writer.writeheader(); writer.writerows(page_rows)
    (HERE / "final-comparison-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({label: {k: value for k, value in row.items() if k in (
        "elf_count", "elf_bytes", "dynamic_relocation_bytes", "relr_elf_count", "rpm_total_bytes",
        "download_bytes", "pt_load_file_pages_4k", "relro_pages_4k", "comparison_to_baseline")}
        for label, row in summary.items()}, indent=2)[:10000])


if __name__ == "__main__":
    main()
