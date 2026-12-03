"""Find symbol names that acquire the same code address in the ICF LWE DSO.

This confirms address folding for one sampled DSO; it does not establish
whole-image ICF coverage or causal byte savings.
"""
import collections
import csv
import json
import pathlib
import subprocess
import sys
import zlib

OUT = pathlib.Path(__file__).resolve().parents[1]
DEBUG = OUT / "debug"
NAME = "liblightweight-web-engine.common-impl.so.debug"
sys.path.insert(0, str(OUT.parents[2] / "analysis"))
from elf_audit import parse_elf


def verify_debuglink(label):
    main = (OUT / "samples" / label /
            "17477-liblightweight-web-engine.common-impl.so").read_bytes()
    debug = (DEBUG / (label + "-" + NAME)).read_bytes()
    section = next(x for x in parse_elf(main)["sections"]
                   if x["name"] == ".gnu_debuglink")
    contents = main[section["offset"]:section["offset"] + section["size"]]
    end = contents.index(0)
    crc_offset = (end + 4) & ~3
    expected = int.from_bytes(contents[crc_offset:crc_offset+4], "little")
    actual = zlib.crc32(debug)
    if expected != actual:
        raise ValueError(f"debuglink CRC mismatch: {label}")
    return {"name": contents[:end].decode(), "crc32": f"{actual:08x}",
            "verified": True}


def symbols(path):
    result = collections.defaultdict(list)
    output = subprocess.check_output(["readelf", "-Ws", str(path)], text=True)
    for line in output.splitlines():
        cols = line.split(maxsplit=7)
        if len(cols) != 8 or cols[3] != "FUNC" or cols[6] != "13":
            continue
        address, size = int(cols[1], 16), int(cols[2])
        if address == 0 or size == 0:
            continue
        result[cols[7]].append({"address": address, "size": size,
                                 "bind": cols[4], "visibility": cols[5]})
    return result


def main():
    debuglink = {label: verify_debuglink(label)
                 for label in ("baseline", "icf")}
    baseline = symbols(DEBUG / ("baseline-" + NAME))
    candidate = symbols(DEBUG / ("icf-" + NAME))
    uniquely_named = {name for name in baseline.keys() & candidate.keys()
                      if len(baseline[name]) == len(candidate[name]) == 1}
    by_address = collections.defaultdict(list)
    for name in uniquely_named:
        item = candidate[name][0]
        by_address[item["address"]].append(name)
    rows = []
    for address, names in by_address.items():
        if len(names) < 2:
            continue
        before = {baseline[name][0]["address"] for name in names}
        if len(before) < 2:
            continue
        rows.append({"icf_address_hex": f"0x{address:x}",
                     "symbol_count": len(names),
                     "distinct_baseline_addresses": len(before),
                     "baseline_addresses_hex": " ".join(f"0x{x:x}" for x in sorted(before)),
                     "candidate_symbol_sizes": " ".join(str(candidate[x][0]["size"])
                                                        for x in sorted(names)),
                     "symbols": " | ".join(sorted(names))})
    rows.sort(key=lambda x: (-x["symbol_count"], x["icf_address_hex"]))
    with (OUT / "icf-lwe-folded-symbol-groups.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]) if rows else
                                ["icf_address_hex", "symbol_count",
                                 "distinct_baseline_addresses",
                                 "baseline_addresses_hex", "candidate_symbol_sizes",
                                 "symbols"])
        writer.writeheader()
        writer.writerows(rows)
    summary = {"baseline_unique_function_names": len(baseline),
               "candidate_unique_function_names": len(candidate),
               "names_unique_in_both": len(uniquely_named),
               "new_shared_address_groups": len(rows),
               "names_in_new_shared_groups": sum(x["symbol_count"] for x in rows),
               "debuglink": debuglink,
               "sample_dso": "/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so",
               "scope": "symbol-address evidence for one DSO; exact bytes folded UNKNOWN"}
    (OUT / "icf-lwe-fold-summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
