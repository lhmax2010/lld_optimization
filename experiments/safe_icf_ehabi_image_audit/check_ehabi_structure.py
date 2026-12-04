#!/usr/bin/env python3
"""Read-only structural EHABI checks; does not claim unwind equivalence."""
import csv
import json
from pathlib import Path
import struct

OUT = Path(__file__).resolve().parent
SEL = json.loads((OUT / "selection.json").read_text())


def prel31(word, place):
    val = word & 0x7fffffff
    if val & 0x40000000:
        val -= 0x80000000
    return (place + val) & 0xffffffff


def examine(path):
    d = path.read_bytes()
    if d[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<H", d, 18)[0] != 40:
        return {"status": "UNSUPPORTED_ELF", "entries": 0}
    phoff, shoff = struct.unpack_from("<II", d, 0x1c)
    phes, phn, shes, shn, shx = struct.unpack_from("<HHHHH", d, 0x2a)
    ph = [struct.unpack_from("<8I", d, phoff + i * phes) for i in range(phn)]
    sh = [struct.unpack_from("<10I", d, shoff + i * shes) for i in range(shn)]
    st = sh[shx][4]
    def name(s):
        off = st + s[0]
        return d[off:d.index(b"\0", off)].decode(errors="replace")
    sec = {name(s): s for s in sh}
    ex = sec.get(".ARM.exidx")
    if not ex:
        return {"status": "NO_EXIDX", "entries": 0}
    if ex[5] % 8 or ex[4] + ex[5] > len(d):
        return {"status": "BAD_EXIDX_LENGTH", "entries": ex[5] // 8}
    exec_ranges = [(p[2], p[2] + p[5]) for p in ph if p[0] == 1 and p[6] & 1]
    allocated_ranges = [(p[2], p[2] + p[5]) for p in ph if p[0] == 1]
    extabs = [(s[3], s[3] + s[5]) for n, s in sec.items() if n.startswith(".ARM.extab")]
    count = {"cantunwind": 0, "inline": 0, "extab_ref": 0,
             "invalid_target": 0, "invalid_extab_ref": 0, "unordered": 0}
    prev = -1
    for k in range(ex[5] // 8):
        word0, word1 = struct.unpack_from("<II", d, ex[4] + 8 * k)
        vma = ex[3] + 8 * k
        target = prel31(word0, vma)
        if target < prev:
            count["unordered"] += 1
        prev = target
        if not any(start <= target <= end for start, end in exec_ranges):
            count["invalid_target"] += 1
        if word1 == 1:
            count["cantunwind"] += 1
        elif word1 & 0x80000000:
            count["inline"] += 1
        else:
            count["extab_ref"] += 1
            dest = prel31(word1, vma + 4)
            if not any(start <= dest < end for start, end in allocated_ranges):
                count["invalid_extab_ref"] += 1
            elif extabs and not any(start <= dest < end for start, end in extabs):
                count["invalid_extab_ref"] += 1
    status = "STRUCTURE_PASS" if not any(count[k] for k in ("invalid_target", "invalid_extab_ref", "unordered")) else "STRUCTURE_FLAGGED"
    return {"status": status, "entries": ex[5] // 8, "exidx_bytes": ex[5],
            "extab_bytes": sum(s[5] for n, s in sec.items() if n.startswith(".ARM.extab")), **count}


def main():
    rows = []
    for r in SEL:
        values = {variant: examine(OUT / "scratch" / variant / "elf" / f"{r['index']:04d}.elf")
                  for variant in ("baseline", "icf")}
        keys = ["status", "entries", "exidx_bytes", "extab_bytes", "cantunwind",
                "inline", "extab_ref", "invalid_target", "invalid_extab_ref", "unordered"]
        row = {"index": r["index"], "path": r["path"], "package": r["package"], "delta_text": r["delta_text"]}
        for variant, result in values.items():
            row.update({variant + "_" + key: result.get(key, "") for key in keys})
        rows.append(row)
    with (OUT / "ehabi-structure.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    from collections import Counter
    print(json.dumps({variant: dict(Counter(row[variant + "_status"] for row in rows)) for variant in ("baseline", "icf")}))


if __name__ == "__main__":
    main()
