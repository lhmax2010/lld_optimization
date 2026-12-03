"""Fetch published package buildlogs for the two new QuickBuild snapshots."""
import concurrent.futures
import gzip
import hashlib
import json
import pathlib
import re
import requests

OUT = pathlib.Path(__file__).resolve().parents[1]
CASES = {"baseline": "20261202.093440", "icf": "20261202.093331"}


def fetch(job):
    label, name, url = job
    path = OUT / "logs" / label / (name + ".gz")
    try:
        if path.is_file():
            data = gzip.decompress(path.read_bytes())
        else:
            response = requests.get(url, timeout=45)
            response.raise_for_status()
            data = response.content
            path.write_bytes(gzip.compress(data, mtime=0))
        return {"label": label, "name": name, "url": url,
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    except Exception as error:
        return {"label": label, "name": name, "url": url,
                "error": str(error)}


def main():
    jobs = []
    for label, snap in CASES.items():
        (OUT / "logs" / label).mkdir(parents=True, exist_ok=True)
        root = ("https://download.tizen.org/RBS/TIZEN/Tizen/"
                "Tizen-Unified-Toolchain/" +
                f"tizen-unified-toolchain_{snap}/builddata/buildlogs/standard/armv7l/")
        for state in ("succeeded", "failed"):
            index = requests.get(root + state + "/", timeout=30)
            if index.status_code == 404:
                continue
            index.raise_for_status()
            (OUT / "raw" / f"{label}-{state}-buildlogs-index.html").write_bytes(index.content)
            names = re.findall(r'href="([^"/]+\.txt)"', index.text)
            jobs.extend((label, name, root + state + "/" + name)
                        for name in names)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for i, result in enumerate(pool.map(fetch, jobs), 1):
            results.append(result)
            if i % 100 == 0:
                print("logs", i, "/", len(jobs), flush=True)
    (OUT / "logs-manifest.json").write_text(json.dumps(results, indent=2))
    print("logs_done", len(results), "errors",
          sum("error" in x for x in results), flush=True)


if __name__ == "__main__":
    main()
