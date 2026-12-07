#!/usr/bin/env python3
"""Inventory delivered ARM/noarch .a/.o from frozen Base+Unified RPM metadata."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
RAW = HERE.parents[1] / "quickbuild_image_validation/matched_baseline_1247737/raw"
OUT = HERE / "archive-audit"
NS = {"c": "http://linux.duke.edu/metadata/common",
      "r": "http://linux.duke.edu/metadata/rpm"}


def primary(repo):
    result = {}
    with gzip.open(RAW / f"baseline-{repo}-primary.xml.gz", "rb") as stream:
        for _, elem in ET.iterparse(stream, events=("end",)):
            if elem.tag != "{http://linux.duke.edu/metadata/common}package":
                continue
            checksum = elem.findtext("c:checksum", namespaces=NS)
            ver = elem.find("c:version", NS)
            result[checksum] = {
                "rpm": elem.findtext("c:name", namespaces=NS),
                "arch": elem.findtext("c:arch", namespaces=NS),
                "version": ver.attrib["ver"] + "-" + ver.attrib["rel"],
                "vcs": ver.attrib.get("vcs", ""),
                "source_rpm": elem.findtext("c:format/r:sourcerpm", namespaces=NS) or "UNKNOWN",
            }
            elem.clear()
    return result


def category(rpm, path):
    if rpm.startswith(("gcc", "glibc", "libgcc", "libstdc++", "clang", "llvm", "compiler-rt")):
        return "TOOLCHAIN_RUNTIME_OR_SDK"
    if rpm.endswith(("-devel", "-static")) or "/include/" in path:
        return "DELIVERED_SDK_LINK_INPUT"
    return "DELIVERED_OTHER_LINK_INPUT"


def main():
    OUT.mkdir(exist_ok=True)
    rows = []
    metadata = {}
    for repo in ("base", "unified"):
        details = primary(repo)
        path = HERE / "repo-filelists" / f"{repo}-filelists.xml.gz"
        metadata[repo] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                          "primary_count": len(details)}
        with gzip.open(path, "rb") as stream:
            for _, elem in ET.iterparse(stream, events=("end",)):
                if elem.tag != "{http://linux.duke.edu/metadata/filelists}package":
                    continue
                arch = elem.attrib["arch"]
                if arch in ("armv7l", "noarch"):
                    info = details.get(elem.attrib["pkgid"])
                    if info is None:
                        raise ValueError((repo, elem.attrib["pkgid"]))
                    for f in elem.findall("{http://linux.duke.edu/metadata/filelists}file"):
                        if f.text and re.search(r"\.(?:a|o)$", f.text):
                            rows.append({"repo": repo, **info, "path": f.text,
                                         "kind": ".a" if f.text.endswith(".a") else ".o",
                                         "delivery_class": category(info["rpm"], f.text)})
                elem.clear()
    rows.sort(key=lambda x: (x["repo"], x["source_rpm"], x["rpm"], x["path"]))
    with (OUT / "delivered-archives.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    sources = {}
    for r in rows:
        key = (r["repo"], r["source_rpm"])
        x = sources.setdefault(key, {"repo": r["repo"], "source_rpm": r["source_rpm"],
                                     "rpm_names": set(), "archive_count": 0, "object_count": 0,
                                     "delivery_classes": set(), "vcs": set()})
        x["rpm_names"].add(r["rpm"])
        x["delivery_classes"].add(r["delivery_class"])
        x["vcs"].add(r["vcs"])
        x["archive_count" if r["kind"] == ".a" else "object_count"] += 1
    source_rows = []
    for x in sources.values():
        source_rows.append({**x, "rpm_names": ";".join(sorted(x["rpm_names"])),
                            "vcs": ";".join(sorted(x["vcs"])),
                            "delivery_classes": ";".join(sorted(x["delivery_classes"]))})
    source_rows.sort(key=lambda x: (x["repo"], x["source_rpm"]))
    with (OUT / "source-packages.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, source_rows[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(source_rows)
    rsp = HERE.parents[1] / "thinlto_platform/lwe/thinlto/rpmbuild/BUILD/lightweight-web-engine-1.5.11/out_tizen/build_29810086/unified_common/release/CMakeFiles/starfish.shared_library.rsp"
    internal = sorted(set(re.findall(r"\S+\.a", rsp.read_text())))
    (OUT / "internal-link-input-example.json").write_text(json.dumps({
        "response_file": str(rsp.relative_to(HERE.parents[2])), "archive_inputs": internal,
        "scope": "Build-tree link inputs, not automatically delivered files; compare RPM file list before classifying as public."
    }, indent=2) + "\n")
    summary = {"metadata": metadata, "delivered_file_entries": len(rows),
               "rpm_names": len({(r["repo"], r["rpm"]) for r in rows}),
               "source_packages": len(sources),
               "armv7l_or_noarch_only": True,
               "scope": "Repository filelists identify delivery, not archive member format."
               }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
