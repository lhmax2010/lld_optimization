#!/usr/bin/env python3
"""Pair existing ELF detail inventories; optionally inspect saved ELF samples.

All page counts are static 4 KiB *virtual/file mapping extents*, never RSS/PSS.
The focused relocation decoder handles ELF32 little-endian ARM REL and RELR.
"""
import argparse
import csv
import gzip
import json
import pathlib
import struct

PAGE = 4096
FIELDS = [
    "path", "package", "source_equal", "package_version_equal", "baseline_sha256",
    "icf_sha256", "baseline_data_rel_ro_bytes", "icf_data_rel_ro_bytes",
    "delta_data_rel_ro_bytes", "baseline_data_rel_ro_span_pages",
    "icf_data_rel_ro_span_pages", "delta_data_rel_ro_span_pages",
    "baseline_load_file_pages", "icf_load_file_pages", "delta_load_file_pages",
    "baseline_relro_covered_pages", "icf_relro_covered_pages",
    "delta_relro_covered_pages", "baseline_target_relocations",
    "icf_target_relocations", "baseline_target_relative", "icf_target_relative",
    "baseline_target_pages", "icf_target_pages", "relocation_evidence",
]


def pages(start, size):
    return set(range(start // PAGE, (start + size + PAGE - 1) // PAGE)) if size else set()


def read_details(path):
    with gzip.open(path, "rt") as stream:
        return {x["path"]: x for x in json.load(stream) if not x.get("separate_debug")}


def section(record):
    return next((s for s in record["sections"] if s["name"] == ".data.rel.ro"), None)


def load_pages(record):
    result = set()
    for seg in record["loads"]:
        result.update(pages(seg["vaddr"], seg["filesz"]))
    return len(result)


def relro_pages(record):
    result = set()
    for seg in record["relro"]:
        result.update(pages(seg["vaddr"], seg["memsz"]))
    return len(result)


def sample_for(record, directory):
    if not directory:
        return None
    matches = list(directory.glob("*-" + pathlib.PurePosixPath(record["path"]).name))
    for path in matches:
        import hashlib
        if hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"]:
            return path
    return None


def target_relocations(blob, target):
    """Count dynamic targets within a section; reject unsupported ELF formats.

    r_info low byte is the ARM relocation type. R_ARM_RELATIVE is 23. REL
    carries the addend in the target word; this function counts targets only.
    """
    if blob[:6] != b"\x7fELF\x01\x01" or len(blob) < 52:
        raise ValueError("expected ELF32 little-endian")
    machine = struct.unpack_from("<H", blob, 18)[0]
    if machine != 40:
        raise ValueError("expected EM_ARM")
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shentsize, shnum = struct.unpack_from("<HH", blob, 46)
    lo, hi = target["addr"], target["addr"] + target["size"]
    hits = []
    for index in range(shnum):
        o = shoff + index * shentsize
        if o + 40 > len(blob):
            raise ValueError("section header outside ELF")
        _, typ, flags, _, offset, size, _, _, _, entsize = struct.unpack_from("<10I", blob, o)
        if not flags & 2 or typ not in (9, 19):
            continue
        if offset + size > len(blob):
            raise ValueError("relocation section outside ELF")
        if typ == 9:
            if entsize != 8 or size % 8:
                raise ValueError("invalid ARM REL entry size")
            for p in range(offset, offset + size, 8):
                addr, info = struct.unpack_from("<II", blob, p)
                if lo <= addr < hi:
                    hits.append((addr, info & 255))
        else:
            if entsize not in (0, 4) or size % 4:
                raise ValueError("invalid ARM RELR entry size")
            where = 0
            for p in range(offset, offset + size, 4):
                value = struct.unpack_from("<I", blob, p)[0]
                if value & 1:
                    for bit in range(1, 32):
                        if value & (1 << bit):
                            addr = where + (bit - 1) * 4
                            if lo <= addr < hi:
                                hits.append((addr, 23))
                    where += 31 * 4
                else:
                    if lo <= value < hi:
                        hits.append((value, 23))
                    where = value + 4
    if len({x[0] for x in hits}) != len(hits):
        raise ValueError("duplicate relocation target in .data.rel.ro")
    return len(hits), sum(t == 23 for _, t in hits), len({a // PAGE for a, _ in hits})


def make_row(a, b, a_dir, b_dir):
    sa, sb = section(a), section(b)
    av, bv = sa["size"] if sa else 0, sb["size"] if sb else 0
    ap, bp = len(pages(sa["addr"], av)) if sa else 0, len(pages(sb["addr"], bv)) if sb else 0
    al, bl = load_pages(a), load_pages(b)
    ar, br = relro_pages(a), relro_pages(b)
    row = dict(path=a["path"], package=a.get("package"),
               source_equal=a.get("source") == b.get("source"),
               package_version_equal=a.get("package_version") == b.get("package_version"),
               baseline_sha256=a["sha256"], icf_sha256=b["sha256"],
               baseline_data_rel_ro_bytes=av, icf_data_rel_ro_bytes=bv,
               delta_data_rel_ro_bytes=bv-av,
               baseline_data_rel_ro_span_pages=ap, icf_data_rel_ro_span_pages=bp,
               delta_data_rel_ro_span_pages=bp-ap,
               baseline_load_file_pages=al, icf_load_file_pages=bl,
               delta_load_file_pages=bl-al,
               baseline_relro_covered_pages=ar, icf_relro_covered_pages=br,
               delta_relro_covered_pages=br-ar,
               baseline_target_relocations="UNKNOWN", icf_target_relocations="UNKNOWN",
               baseline_target_relative="UNKNOWN", icf_target_relative="UNKNOWN",
               baseline_target_pages="UNKNOWN", icf_target_pages="UNKNOWN",
               relocation_evidence="NO_SAVED_ELF_PAIR")
    pa, pb = sample_for(a, a_dir), sample_for(b, b_dir)
    if pa and pb:
        aa = target_relocations(pa.read_bytes(), sa) if sa else (0, 0, 0)
        bb = target_relocations(pb.read_bytes(), sb) if sb else (0, 0, 0)
        for prefix, counts in (("baseline", aa), ("icf", bb)):
            row[prefix + "_target_relocations"] = counts[0]
            row[prefix + "_target_relative"] = counts[1]
            row[prefix + "_target_pages"] = counts[2]
        row["relocation_evidence"] = "SHA256_MATCHED_ELF_PAIR"
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-details", type=pathlib.Path, required=True)
    parser.add_argument("--icf-details", type=pathlib.Path, required=True)
    parser.add_argument("--baseline-samples", type=pathlib.Path)
    parser.add_argument("--icf-samples", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    left, right = read_details(args.baseline_details), read_details(args.icf_details)
    rows = [make_row(left[p], right[p], args.baseline_samples, args.icf_samples)
            for p in sorted(left.keys() & right.keys())]
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"paired_elf": len(rows),
                      "matched_raw_relocation_pairs": sum(r["relocation_evidence"] == "SHA256_MATCHED_ELF_PAIR" for r in rows),
                      "same_source_version": sum(r["source_equal"] and r["package_version_equal"] for r in rows),
                      "output": str(args.output)}))


if __name__ == "__main__":
    main()
