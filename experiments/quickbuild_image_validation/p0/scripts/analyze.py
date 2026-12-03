"""Compare frozen Phase 4A ELF inventories with the new QuickBuild baseline.

These are observed cross-build differences, not a causal single-variable claim.
"""
import collections
import csv
import gzip
import json
import pathlib
import xml.etree.ElementTree as ET

OUT = pathlib.Path(__file__).resolve().parents[1]
WORKSPACE = OUT.parents[2]
OLD = WORKSPACE / "experiments/guarded_relr_image_validation/1245047"
SECTIONS = [".text", ".rodata", ".data", ".bss", ".dynsym", ".dynstr",
            ".rel.dyn", ".rela.dyn", ".relr.dyn", ".rel.plt"]
NS = {"r": "http://linux.duke.edu/metadata/repo",
      "c": "http://linux.duke.edu/metadata/common",
      "rpm": "http://linux.duke.edu/metadata/rpm"}


def read_json(path):
    return json.loads(path.read_text())


def write_csv(path, rows, fields):
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def elf_details(label):
    path = (OLD if label == "relr" else OUT) / (
        "candidate-elf-details.json.gz" if label == "relr" else
        f"{label}-elf-details.json.gz")
    with gzip.open(path, "rt") as file:
        return json.load(file)


def package_manifest(label):
    if label == "relr":
        path = next((OLD / "raw").glob("candidate-images_*.packages"))
    else:
        path = OUT / "raw" / f"{label}-images_tizen-headed-armv7l.packages"
    return {parts[0]: {"version": parts[1], "source": parts[2]}
            for line in path.read_text().splitlines()
            if len(parts := line.split()) >= 3}


def repo_primary(label):
    path = OUT / "raw" / f"{label}-primary.xml.gz"
    result = {}
    with gzip.open(path, "rb") as file:
        root = ET.fromstring(file.read())
    for item in root.findall("c:package", NS):
        name = item.findtext("c:name", namespaces=NS)
        arch = item.findtext("c:arch", namespaces=NS)
        v = item.find("c:version", NS)
        key = (f"{name}.{arch}", f"{v.get('ver')}-{v.get('rel')}")
        result[key] = {
            "bytes": int(item.find("c:size", NS).get("package")),
            "checksum": item.findtext("c:checksum", namespaces=NS),
            "source_rpm": item.findtext("c:format/rpm:sourcerpm", namespaces=NS),
        }
    return result


def installed_rpms(label):
    if label == "relr":
        return read_json(OLD / "rpm-selection.json")["selected"]["candidate"]
    manifest = package_manifest(label)
    unified = repo_primary(label + "-unified")
    base = repo_primary(label + "-base")
    result = {}
    for name, meta in manifest.items():
        key = (name, meta["version"])
        pkg = unified.get(key) or base.get(key)
        if pkg is None:
            raise ValueError(f"RPM missing in both repos: {label} {key}")
        result[name] = {**pkg, **meta}
    return result


def totals(items):
    return {
        "elf_count": len(items),
        "elf_bytes": sum(x["size"] for x in items),
        "dynamic_relocation_bytes": sum(x["dynamic_relocation_bytes"] for x in items),
        "ordinary_relative": sum(x["relative_relocations"] for x in items),
        "decoded_relr_targets": sum(x["decoded_relr_targets"] for x in items),
        "relr_elf_count": sum(bool(x["relr"]) for x in items),
        "pt_load_filesz_sum": sum(x["load_filesz_sum"] for x in items),
        "sections": {s: sum(x["section_sizes"].get(s, 0)
                            for x in items if not x["separate_debug"])
                     for s in SECTIONS},
        "relr_format_issues": [(x["path"], x["relr_format_issues"])
                               for x in items if x["relr_format_issues"]],
    }


def image_parts(label):
    if label == "relr":
        report = read_json(OLD / "candidate-scan-summary.json")
    else:
        report = read_json(OUT / f"{label}-scan-summary.json")
    return {pathlib.PurePosixPath(p["name"]).name: p["size"]
            for p in report["partitions"]}


def image_download(label):
    if label == "relr":
        return read_json(OLD / "raw" / "candidate-download.json")
    return next(x for x in read_json(OUT / "download-verification.json")
                if x["label"] == label)


def compare(label, baseline, candidate, baseline_rpms, candidate_rpms):
    a = {x["path"]: x for x in baseline}
    b = {x["path"]: x for x in candidate}
    rows = []
    counters = collections.Counter()
    abi = []
    security = []
    for path in sorted(a.keys() | b.keys()):
        x, y = a.get(path), b.get(path)
        if not x or not y:
            status = "ADDED" if y else "REMOVED"
        elif (x["machine"], x["elf_class"], x["endian"]) != (
                y["machine"], y["elf_class"], y["endian"]):
            status = "ARCH_CHANGED"
        elif x["package"] != y["package"]:
            status = "PACKAGE_CHANGED"
        elif x["source"] != y["source"]:
            status = "SOURCE_CHANGED"
        elif x["package_version"] != y["package_version"]:
            status = "RPM_VERSION_CHANGED"
        else:
            status = "SAME_PACKAGE_SOURCE_VERSION_BASE_ENV_DIFFERS"
        counters[status] += 1
        row = {"candidate": label, "path": path,
               "package": (y or x)["package"], "pair_status": status,
               "source_equal": bool(x and y and x["source"] == y["source"]),
               "baseline_sha256": x["sha256"] if x else "",
               "candidate_sha256": y["sha256"] if y else ""}
        for key, field in (("size", "elf_bytes"),
                           ("dynamic_relocation_bytes", "dynamic_relocation_bytes"),
                           ("relative_relocations", "ordinary_relative"),
                           ("decoded_relr_targets", "decoded_relr_targets"),
                           ("load_filesz_sum", "pt_load_filesz_sum")):
            row["baseline_" + field] = x[key] if x else ""
            row["candidate_" + field] = y[key] if y else ""
            row["delta_" + field] = y[key] - x[key] if x and y else ""
        for section in SECTIONS:
            key = section.replace(".", "").replace("/", "_")
            row["baseline_" + key] = x["section_sizes"].get(section, 0) if x else ""
            row["candidate_" + key] = y["section_sizes"].get(section, 0) if y else ""
            row["delta_" + key] = (y["section_sizes"].get(section, 0) -
                                   x["section_sizes"].get(section, 0)) if x and y else ""
        row["baseline_relr"] = bool(x["relr"]) if x else ""
        row["candidate_relr"] = bool(y["relr"]) if y else ""
        row["same_elf_hash"] = x["sha256"] == y["sha256"] if x and y else ""
        row["same_needed"] = x["needed"] == y["needed"] if x and y else ""
        row["same_exports"] = x["export_signature"] == y["export_signature"] if x and y else ""
        row["same_version_defs"] = x["version_defs"] == y["version_defs"] if x and y else ""
        rows.append(row)
        if x and y:
            old_needs = {tuple(v) for v in x["version_needs"]}
            new_needs = {tuple(v) for v in y["version_needs"]}
            expected = {t for t in new_needs-old_needs if t[:2] == (
                "libc.so.6", "GLIBC_ABI_DT_RELR")}
            problems = []
            if x["soname"] != y["soname"]: problems.append("SONAME")
            if x["needed"] != y["needed"]: problems.append("DT_NEEDED")
            if x["export_signature"] != y["export_signature"]: problems.append("EXPORTS")
            if x["version_defs"] != y["version_defs"]: problems.append("VERSION_DEFS")
            if new_needs-old_needs-expected: problems.append("NEW_VERSION_NEEDS")
            if old_needs-new_needs: problems.append("REMOVED_VERSION_NEEDS")
            if problems: abi.append({"path": path, "package": y["package"],
                                     "pair_status": status, "issues": problems})
            regress = []
            if x["relro_count"] and not y["relro_count"]: regress.append("RELRO_LOST")
            if x["bind_now"] and not y["bind_now"]: regress.append("BIND_NOW_LOST")
            if not x["wx"] and y["wx"]: regress.append("NEW_WX_LOAD")
            if not x["textrel"] and y["textrel"]: regress.append("NEW_TEXTREL")
            if not any(v & 1 for v in x["gnu_stack_flags"]) and any(
                    v & 1 for v in y["gnu_stack_flags"]): regress.append("NEW_EXEC_STACK")
            if regress: security.append({"path": path, "package": y["package"],
                                         "pair_status": status, "issues": regress})
    write_csv(OUT / f"{label}-elf-pairs.csv", rows, list(rows[0]))
    rpm_rows = []
    for name in sorted(baseline_rpms.keys() | candidate_rpms.keys()):
        x, y = baseline_rpms.get(name), candidate_rpms.get(name)
        rpm_rows.append({"name": name, "baseline_version": x["version"] if x else "",
                         "candidate_version": y["version"] if y else "",
                         "same_source": x["source"] == y["source"] if x and y else "",
                         "same_rpm_sha256": x["checksum"] == y["checksum"] if x and y else "",
                         "baseline_bytes": x["bytes"] if x else "",
                         "candidate_bytes": y["bytes"] if y else "",
                         "delta_bytes": y["bytes"]-x["bytes"] if x and y else ""})
    write_csv(OUT / f"{label}-rpm-pairs.csv", rpm_rows, list(rpm_rows[0]))
    change = {"pair_status": dict(counters),
              "same_elf_hash": sum(r["same_elf_hash"] is True for r in rows),
              "changed_rpm_version": sum(r["baseline_version"] != r["candidate_version"]
                                         for r in rpm_rows),
              "changed_rpm_hash": sum(r["same_rpm_sha256"] is False for r in rpm_rows),
              "abi_issue_count": len(abi), "abi_issues": abi,
              "security_regression_count": len(security),
              "security_regressions": security,
              "relative_target_count_conserved": sum(x["relative_relocations"]
                  for x in baseline) == sum(y["relative_relocations"] +
                  y["decoded_relr_targets"] for y in candidate),
              "per_elf_relative_targets_conserved": sum(
                  x["relative_relocations"] == y["relative_relocations"] +
                  y["decoded_relr_targets"] for path, x in a.items()
                  if (y := b.get(path)) is not None),
              "same_path_count": len(a.keys() & b.keys()),
              "new_relr_paths": sum(bool(y["relr"]) and not bool(a[path]["relr"])
                                    for path, y in b.items() if path in a),
              "rpm_total_bytes_baseline": sum(x["bytes"] for x in baseline_rpms.values()),
              "rpm_total_bytes_candidate": sum(x["bytes"] for x in candidate_rpms.values())}
    (OUT / f"{label}-issue-details.json").write_text(json.dumps(
        {"abi": abi, "security": security}, indent=2))
    return change


def main():
    elfs = {name: elf_details(name) for name in ("baseline", "icf", "relr")}
    rpms = {name: installed_rpms(name) for name in elfs}
    summary = {}
    for label, items in elfs.items():
        summary[label] = {**totals(items), "partitions": image_parts(label),
                          "download": image_download(label),
                          "rpm_count": len(rpms[label]),
                          "rpm_total_bytes": sum(x["bytes"] for x in rpms[label].values())}
    for label in ("icf", "relr"):
        summary[label]["comparison_to_baseline"] = compare(
            label, elfs["baseline"], elfs[label], rpms["baseline"], rpms[label])
    (OUT / "comparison-summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({n: {k: v for k, v in x.items() if k in (
        "elf_count", "elf_bytes", "dynamic_relocation_bytes", "relr_elf_count",
        "rpm_total_bytes", "sections", "comparison_to_baseline")}
        for n, x in summary.items()}, indent=2)[:7500])


if __name__ == "__main__":
    main()
