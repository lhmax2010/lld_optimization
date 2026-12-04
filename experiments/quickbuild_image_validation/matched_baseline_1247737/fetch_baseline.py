#!/usr/bin/env python3
"""Fetch only QuickBuild 1247737 public metadata and its headed ARMv7l archive."""
import hashlib
import json
import pathlib
import re
import shutil
import xml.etree.ElementTree as ET

import requests
from bs4 import BeautifulSoup

OUT = pathlib.Path(__file__).resolve().parent
RAW = OUT / "raw"
RAW.mkdir(exist_ok=True)
ID = 1247737
PAGE = f"https://quickbuild.tizen.org/build/{ID}"


def get(url, file):
    response = requests.get(url, timeout=45)
    response.raise_for_status()
    content = response.content
    if file.exists() and file.read_bytes() != content:
        raise ValueError("published metadata changed: " + str(file))
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(content)
    return dict(url=url, file=str(file.relative_to(OUT)), bytes=len(content),
                sha256=hashlib.sha256(content).hexdigest())


def primary(root, label, evidence):
    meta = get(root + "repos/standard/packages/repodata/repomd.xml", RAW / f"{label}-repomd.xml")
    evidence.append(meta)
    doc = ET.fromstring((OUT / meta["file"]).read_bytes())
    ns = {"r": "http://linux.duke.edu/metadata/repo"}
    item = doc.find('r:data[@type="primary"]', ns)
    href = item.find("r:location", ns).get("href")
    record = get(root + "repos/standard/packages/" + href, RAW / f"{label}-primary.xml.gz")
    if record["sha256"] != item.findtext("r:checksum", namespaces=ns):
        raise ValueError("official repomd primary checksum mismatch: " + label)
    evidence.append(record)


def metadata():
    evidence = []
    page = get(PAGE, RAW / "1247737-build.html")
    evidence.append(page)
    soup = BeautifulSoup((OUT / page["file"]).read_text(), "html.parser")
    rows = {}
    for tr in soup.select("tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) == 2:
            rows[cells[0].get_text(" ", strip=True)] = cells[1].get_text(" ", strip=True)
    output = re.search(r"tizen-unified-toolchain_\d{8}\.\d{6}", rows.get("Download_URL", ""))
    base = re.search(r"tizen-base-toolchain_\d{8}\.\d{6}", rows.get("Base URL", ""))
    if not output or not base or "Build is successful" not in soup.get_text(" ", strip=True) + str(soup):
        raise ValueError("QuickBuild published identity or success unavailable")
    snap, base_snap = output[0], base[0]
    unified_root = f"https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/{snap}/"
    base_root = f"https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Toolchain/{base_snap}/"
    image_root = unified_root + "images/standard/tizen-headed-armv7l/"
    name = snap + "_tizen-headed-armv7l"
    for suffix in ("packages", "files", "ks", "xml", "log"):
        evidence.append(get(image_root + name + "." + suffix, RAW / ("baseline-" + suffix)))
    for filename in ("SHA256SUMS", "manifest.json"):
        evidence.append(get(image_root + filename, RAW / ("baseline-" + filename)))
    evidence.append(get(unified_root + "build.xml", RAW / "baseline-build.xml"))
    evidence.append(get(unified_root + "builddata/manifest/" + snap + "_standard.xml",
                        RAW / "baseline-unified-source-manifest.xml"))
    evidence.append(get(base_root + "builddata/manifest/" + base_snap + "_standard.xml",
                        RAW / "baseline-base-source-manifest.xml"))
    primary(unified_root, "baseline-unified", evidence)
    primary(base_root, "baseline-base", evidence)
    sha_text = (RAW / "baseline-SHA256SUMS").read_text()
    archive_name = name + ".tar.gz"
    digest = next((line.split()[0] for line in sha_text.splitlines() if archive_name in line), None)
    if not digest or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("official image SHA-256 unavailable")
    identity = dict(build_id=ID, status="SUCCESSFUL", snapshot=snap, base_snapshot=base_snap,
                    profile_url=rows.get("Profile URL"), archive_name=archive_name,
                    archive_url=image_root + archive_name, official_sha256=digest,
                    metadata=evidence)
    (OUT / "baseline-identity.json").write_text(json.dumps(identity, indent=2) + "\n")
    return identity


def archive(identity):
    target = OUT / "downloads" / identity["archive_name"]
    target.parent.mkdir(exist_ok=True)
    expected = identity["official_sha256"]
    if target.exists():
        digest = hashlib.file_digest(target.open("rb"), "sha256").hexdigest()
        if digest != expected:
            raise ValueError("existing archive checksum mismatch")
        record = dict(reused=True, bytes=target.stat().st_size, sha256=digest)
    else:
        head = requests.head(identity["archive_url"], allow_redirects=True, timeout=30)
        head.raise_for_status()
        expected_bytes = int(head.headers.get("Content-Length", "0"))
        free = shutil.disk_usage(OUT).free
        if expected_bytes <= 0 or free < expected_bytes * 3:
            raise RuntimeError(f"insufficient space or unknown archive size: free={free}, archive={expected_bytes}")
        temporary = target.with_name(target.name + ".partial")
        h = hashlib.sha256()
        count = 0
        with requests.get(identity["archive_url"], stream=True, timeout=90) as response:
            response.raise_for_status()
            with temporary.open("wb") as out:
                for chunk in response.iter_content(1 << 20):
                    if chunk:
                        out.write(chunk)
                        h.update(chunk)
                        count += len(chunk)
        digest = h.hexdigest()
        if digest != expected or count != expected_bytes:
            raise ValueError("download differs from official SHA-256 or size")
        temporary.rename(target)
        record = dict(reused=False, bytes=count, sha256=digest)
    record.update(file=str(target.relative_to(OUT)), official_sha256=expected,
                  url=identity["archive_url"])
    (OUT / "baseline-download.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


if __name__ == "__main__":
    item = metadata()
    print(json.dumps({k: item[k] for k in ("snapshot", "base_snapshot", "official_sha256")}))
    print(json.dumps(archive(item)))
