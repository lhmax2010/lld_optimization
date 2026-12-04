#!/usr/bin/env python3
"""Verify the retained EHABI entry for six observed mdnsd fold groups."""
import bisect
import csv
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
row = next(r for r in json.loads((HERE / "selection.json").read_text())
           if r["path"] == "/usr/sbin/mdnsd")
d = (HERE / "scratch/icf/elf" / f"{row['index']:04d}.elf").read_bytes()
shoff = struct.unpack_from("<I", d, 0x20)[0]
entsize, count, names_index = struct.unpack_from("<HHH", d, 0x2e)
sections = [struct.unpack_from("<10I", d, shoff + i * entsize) for i in range(count)]
names_offset = sections[names_index][4]
def name(sec):
    off = names_offset + sec[0]
    return d[off:d.index(b"\0", off)].decode()
exidx = next(s for s in sections if name(s) == ".ARM.exidx")
def prel31(word, place):
    offset = word & 0x7fffffff
    if offset & 0x40000000:
        offset -= 0x80000000
    return (place + offset) & 0xffffffff
entries = []
for k in range(exidx[5] // 8):
    address = exidx[3] + 8 * k
    target, unwind = struct.unpack_from("<II", d, exidx[4] + 8 * k)
    entries.append((prel31(target, address), unwind))
entries.sort()
starts = [x[0] for x in entries]
baseline = {x["icf_address"]: x for x in csv.DictReader((HERE / "mdnsd-ehabi-groups.csv").open())}
rows = []
for group in csv.DictReader((HERE / "scratch/mdnsd-groups.csv").open()):
    address = int(group["icf_address_hex"], 16) & ~1
    index = bisect.bisect_right(starts, address) - 1
    if index < 0:
        raise ValueError("no candidate exidx entry")
    unwind = entries[index][1]
    old = baseline[group["icf_address_hex"]]
    result = "EQUIVALENT_CANTUNWIND" if old["status"] == "SAME" and old["kinds"] == f"CANTUNWIND={old['members']}" and unwind == 1 else "NOT_VERIFIED"
    rows.append({"path": group["path"], "group": group["icf_address_hex"],
                 "members": old["members"], "baseline_kinds": old["kinds"],
                 "candidate_unwind_word": f"0x{unwind:x}", "classification": result})
with (HERE / "mdnsd-group-semantics.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
assert len(rows) == 6 and all(x["classification"] == "EQUIVALENT_CANTUNWIND" for x in rows)
print(json.dumps({"groups": len(rows), "result": "EQUIVALENT_CANTUNWIND"}))
