"""Fetch only the published metadata needed for this three-image comparison."""
import hashlib
import json
import pathlib
import requests
import xml.etree.ElementTree as ET

OUT = pathlib.Path(__file__).resolve().parents[1]
RAW = OUT / "raw"
RAW.mkdir(parents=True, exist_ok=True)
UNIFIED = "https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/"
BASE = "https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Toolchain/"
CASES = {
    "baseline": ("20261202.093440", "20261127.122133"),
    "icf": ("20261202.093331", "20261202.015614"),
    "relr": ("20261201.090353", "20261201.012629"),
}


def fetch(url, path):
    response = requests.get(url, timeout=45)
    response.raise_for_status()
    data = response.content
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() != data:
        raise ValueError(f"metadata changed: {path}")
    path.write_bytes(data)
    return {"url": url, "file": str(path.relative_to(OUT)), "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}


def repo(label, root):
    meta_url = root + "repos/standard/packages/repodata/repomd.xml"
    meta = fetch(meta_url, RAW / f"{label}-repomd.xml")
    node = ET.fromstring((OUT / meta["file"]).read_bytes())
    ns = {"r": "http://linux.duke.edu/metadata/repo"}
    primary = node.find('r:data[@type="primary"]', ns)
    href = primary.find("r:location", ns).get("href")
    record = fetch(root + "repos/standard/packages/" + href,
                   RAW / f"{label}-primary.xml.gz")
    expected = primary.findtext("r:checksum", namespaces=ns)
    if record["sha256"] != expected:
        raise ValueError(f"repomd primary checksum mismatch: {label}")
    return [meta, record]


def main():
    evidence = []
    for label, (unified, base) in CASES.items():
        if label == "relr":
            # Phase 4A already preserved this metadata and its checksums.
            continue
        u = f"{UNIFIED}tizen-unified-toolchain_{unified}/"
        b = f"{BASE}tizen-base-toolchain_{base}/"
        name = f"tizen-unified-toolchain_{unified}_tizen-headed-armv7l"
        image = u + "images/standard/tizen-headed-armv7l/"
        for suffix in ("packages", "files", "ks", "xml", "log"):
            evidence.append(fetch(image + name + "." + suffix,
                                  RAW / f"{label}-images_tizen-headed-armv7l.{suffix}"))
        for extra in ("SHA256SUMS", "manifest.json"):
            evidence.append(fetch(image + extra, RAW / f"{label}-image-{extra}"))
        evidence.append(fetch(u + "build.xml", RAW / f"{label}-build.xml"))
        evidence.append(fetch(u + "builddata/manifest/" +
                              f"tizen-unified-toolchain_{unified}_standard.xml",
                              RAW / f"{label}-unified-source-manifest.xml"))
        evidence.append(fetch(b + "builddata/manifest/" +
                              f"tizen-base-toolchain_{base}_standard.xml",
                              RAW / f"{label}-base-source-manifest.xml"))
        evidence.extend(repo(label + "-unified", u))
        evidence.extend(repo(label + "-base", b))
        print(label, "metadata fetched", flush=True)
    (OUT / "metadata-evidence.json").write_text(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
