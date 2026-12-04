"""Use the frozen Chromium algorithm with a total order for equal-sized clusters."""
import json
from pathlib import Path
import sys
from types import ModuleType

from provenance import need, sha

HERE = Path(__file__).resolve().parent
VENDOR = HERE.parent/"vendor/chromium"
UPSTREAM = "fdc8620a709c8e84c7fbfb827fe4247b64a640d19a4dc83b9e08e20c8b640db3"
LICENSE_SHA = "368cca1106be99d39ecd32a38d8305585d802a475effb66380b91ffc9bcf709b"
GENERATOR = "chromium-cluster-v1+lexical-cluster-tie-v1"
SORT_KEYS = (
    ("key=lambda c: -c.binary_size", "key=lambda c: (-c.binary_size, tuple(c.syms))"),
    ("key=lambda c: -len(c.syms)", "key=lambda c: (-len(c.syms), tuple(c.syms))"),
)


def upstream_info():
    need(sha(VENDOR/"cluster.py") == UPSTREAM and sha(VENDOR/"LICENSE") == LICENSE_SHA,
         "frozen Chromium source or license differs")
    return {"generator_id": GENERATOR, "upstream_sha256": UPSTREAM,
            "license_sha256": LICENSE_SHA, "adapter_sha256": sha(Path(__file__)), "size_map": None}


def ordered(processes):
    upstream_info()
    source = (VENDOR/"cluster.py").read_text()
    # Neighbor edges already have a total key (distance, source, destination).
    # Preserve cluster internals and size ordering; break only final cluster-size ties.
    for before, after in SORT_KEYS:
        need(source.count(before) == 1, "unexpected Chromium sort expression")
        source = source.replace(before, after)
    derived = ModuleType("orderfile_chromium_derived")
    exec(compile(source, str(VENDOR/"cluster.py"), "exec"), derived.__dict__)
    return derived.Clustering.ClusteredSymbolLists(processes, None)


if __name__ == "__main__":
    print(json.dumps(ordered(json.load(sys.stdin))))
