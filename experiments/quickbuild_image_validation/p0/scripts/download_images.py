"""Download two published headed ARMv7l archives into this experiment only."""
import concurrent.futures
import hashlib
import json
import pathlib
import requests
import sys
import time

OUT = pathlib.Path(__file__).resolve().parents[1]
BASE = "https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/"
CASES = {"baseline": "20261202.093440", "icf": "20261202.093331"}


def one(label, snap):
    root = f"{BASE}tizen-unified-toolchain_{snap}/images/standard/tizen-headed-armv7l/"
    filename = f"tizen-unified-toolchain_{snap}_tizen-headed-armv7l.tar.gz"
    checksum_text = requests.get(root + "SHA256SUMS", timeout=30).text
    expected = next((line.split()[0] for line in checksum_text.splitlines()
                     if line.split() and filename in line), None)
    if not expected or len(expected) != 64:
        raise ValueError(f"missing published SHA-256 for {label}")
    dest = OUT / "downloads" / filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file():
        digest = hashlib.file_digest(dest.open("rb"), "sha256").hexdigest()
        if digest == expected:
            return {"label": label, "file": str(dest), "url": root + filename,
                    "sha256": digest, "official_sha256": expected,
                    "bytes": dest.stat().st_size, "reused": True}
        raise ValueError(f"existing file hash mismatch: {dest}")
    temp = dest.with_name(dest.name + ".partial")
    h = hashlib.sha256()
    count = 0
    start = time.monotonic()
    with requests.get(root + filename, stream=True, timeout=60) as response:
        response.raise_for_status()
        with temp.open("wb") as file:
            for chunk in response.iter_content(1 << 20):
                if chunk:
                    file.write(chunk)
                    h.update(chunk)
                    count += len(chunk)
    digest = h.hexdigest()
    if digest != expected:
        raise ValueError(f"download hash mismatch: {label} {digest} != {expected}")
    temp.rename(dest)
    return {"label": label, "file": str(dest), "url": root + filename,
            "sha256": digest, "official_sha256": expected,
            "bytes": count, "seconds": round(time.monotonic()-start, 2),
            "reused": False}


def main():
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {pool.submit(one, label, snap): label for label, snap in CASES.items()}
        for future in concurrent.futures.as_completed(tasks):
            result = future.result()
            print(json.dumps(result, sort_keys=True), flush=True)
            results.append(result)
    (OUT / "download-verification.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
