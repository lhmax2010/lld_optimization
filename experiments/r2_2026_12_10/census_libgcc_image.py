#!/usr/bin/env python3
"""Read-only ELF32 ARM census of selected native libgcc member code patterns.

Results count unique image inodes (inventory primary paths), never hardlink
aliases. Masked matches are static fingerprints, not proof that an ISA change
would remove the complete member or save runtime pages.
"""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

from icf_input_ehabi_audit import Object

MEMBERS = {
    "32-bit division": ("_udivsi3.o", "_divsi3.o"),
    "64-bit division": ("_aeabi_ldivmod.o", "_aeabi_uldivmod.o", "_divmoddi4.o", "_udivmoddi4.o"),
    "conversion": ("_arm_addsubdf3.o", "_arm_addsubsf3.o", "_fixsfdi.o", "_fixdfdi.o",
                   "_fixunssfdi.o", "_fixunsdfdi.o"),
}


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def executable_ranges(data):
    if data[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<H", data, 18)[0] != 40:
        return []
    off = struct.unpack_from("<I", data, 28)[0]
    size, count = struct.unpack_from("<HH", data, 42)
    out = []
    for i in range(count):
        at = off + i * size
        if at + 32 > len(data):
            raise ValueError("program header outside ELF")
        kind, fileoff, _, _, filesz, _, flags, _ = struct.unpack_from("<8I", data, at)
        if kind == 1 and flags & 1:
            if fileoff + filesz > len(data):
                raise ValueError("executable PT_LOAD outside ELF")
            out.append((fileoff, data[fileoff:fileoff + filesz]))
    return out


def load_patterns(archive):
    patterns = []
    for group, members in MEMBERS.items():
        for member in members:
            run = subprocess.run(["ar", "p", str(archive), member], capture_output=True)
            if run.returncode:
                raise ValueError(f"archive member missing: {member}")
            obj = Object(run.stdout)
            text = obj.section(".text")
            blob = obj.content(text)
            relocs = obj.relocs(text["index"])
            mask = bytearray(len(blob))
            for r in relocs:
                off = r["offset"]
                if off + 4 > len(blob):
                    raise ValueError(f"relocation outside {member} .text")
                mask[off:off + 4] = b"\1" * 4
            parts = []
            start = 0
            while start < len(blob):
                while start < len(blob) and mask[start]: start += 1
                end = start
                while end < len(blob) and not mask[end]: end += 1
                if end > start: parts.append((start, blob[start:end]))
                start = end + 1
            if not parts or sum(len(b) for _, b in parts) < 24:
                raise ValueError(f"pattern too short for conservative match: {member}")
            parts.sort(key=lambda p: len(p[1]), reverse=True)
            if relocs and (len(parts) < 2 or len(parts[0][1]) < 8 or len(parts[1][1]) < 8):
                raise ValueError(f"two-anchor false-positive gate failed: {member}")
            symbols = set()
            for section in obj.sec:
                if section["type"] == 2:
                    symbols |= {s["name"] for s in obj.symbols(section["index"])
                                if s["name"] and s["shndx"] == text["index"]}
            patterns.append(dict(group=group, member=member, blob=blob, parts=parts,
                                 relocations=len(relocs), unmasked=sum(len(b) for _, b in parts),
                                 symbols=sorted(symbols), sha256=sha_bytes(blob)))
    return patterns


def find_pattern(ranges, pat, negative=False):
    parts = pat["parts"]
    if negative:
        # Same mask, same length, two changed non-relocation bytes.
        mutated = bytearray(pat["blob"])
        for pos, _ in parts[:2]: mutated[pos] ^= 0x5a
        parts = [(pos, bytes(mutated[pos:pos + len(chunk)])) for pos, chunk in parts]
    anchor_at, anchor = parts[0]
    spans = []
    for base, segment in ranges:
        seek = 0
        while True:
            pos = segment.find(anchor, seek)
            if pos < 0: break
            start = pos - anchor_at
            if start >= 0 and start + len(pat["blob"]) <= len(segment) and (base + start) % 2 == 0 and \
               all(segment[start + at:start + at + len(chunk)] == chunk for at, chunk in parts):
                spans.append((base + start, base + start + len(pat["blob"])))
            seek = pos + 1
    return spans


def union_bytes(spans):
    total = 0
    end = -1
    for start, stop in sorted(spans):
        total += max(0, stop - max(start, end))
        end = max(end, stop)
    return total


def dyn_imports(path):
    run = subprocess.run(["readelf", "-W", "--dyn-syms", str(path)], capture_output=True, text=True)
    if run.returncode:
        raise ValueError("dynamic symbol read failed")
    out = set()
    for line in run.stdout.splitlines():
        m = re.match(r"\s*\d+:\s+\S+\s+\d+\s+\S+\s+\S+\s+\S+\s+UND\s+(\S+)", line)
        if m: out.add(m.group(1).split("@", 1)[0])
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rootfs", type=Path, required=True)
    p.add_argument("--inventory", type=Path, required=True)
    p.add_argument("--libgcc", type=Path, required=True)
    p.add_argument("--per-elf", type=Path, required=True)
    p.add_argument("--summary", type=Path, required=True)
    a = p.parse_args()
    expected_libgcc = "da79f0c5f62aee109eb85fbef8a3881fa38a33bd035d63dc176d223bee8c9fda"
    if sha_file(a.libgcc) != expected_libgcc:
        raise SystemExit("libgcc.a SHA-256 mismatch")
    inventory = json.load(gzip.open(a.inventory, "rt"))
    primary = [r for r in inventory if r["image"] == "rootfs.img"]
    expected_paths = {p for r in primary for p in (r.get("hardlink_paths") or [r["path"]])}
    actual_paths = set()
    unreadable = []
    for base, dirs, files in os.walk(a.rootfs, followlinks=False):
        for name in files:
            path = Path(base) / name
            if path.is_symlink() or not path.is_file(): continue
            try:
                with path.open("rb") as f: head = f.read(4)
            except PermissionError:
                unreadable.append("/" + str(path.relative_to(a.rootfs)))
                continue
            if head == b"\x7fELF": actual_paths.add("/" + str(path.relative_to(a.rootfs)))
    if actual_paths != expected_paths or expected_paths & set(unreadable):
        raise SystemExit(f"rootfs ELF path-set mismatch: expected={len(expected_paths)} actual={len(actual_paths)}")
    patterns = load_patterns(a.libgcc)
    helper_names = {name for pat in patterns for name in pat["symbols"]}
    rows = []
    negative_hits = 0
    for i, entry in enumerate(primary, 1):
        path = a.rootfs / entry["path"].lstrip("/")
        data = path.read_bytes()
        if sha_bytes(data) != entry["sha256"]:
            raise SystemExit(f"ELF SHA mismatch at inventory row {i}")
        ranges = executable_ranges(data)
        imports = dyn_imports(path) & helper_names
        spans_by_group = defaultdict(list)
        member_hits = []
        for pat in patterns:
            matches = find_pattern(ranges, pat)
            if matches:
                spans_by_group[pat["group"]].extend(matches)
                member_hits.append(f"{pat['member']}:{len(matches)}")
            negative_hits += len(find_pattern(ranges, pat, negative=True))
        grouped = {group: union_bytes(spans_by_group[group]) for group in MEMBERS}
        rows.append(dict(path=entry["path"], sha256=entry["sha256"],
                         **{f"{group}_bytes": grouped[group] for group in MEMBERS},
                         static_union_bytes=union_bytes([span for group in MEMBERS for span in spans_by_group[group]]),
                         matched_members=";".join(member_hits),
                         dynamic_helper_imports=";".join(sorted(imports))))
        if i % 500 == 0: print(f"scanned {i}/{len(primary)}", flush=True)
    a.per_elf.parent.mkdir(parents=True, exist_ok=True)
    with a.per_elf.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    summary = {"rootfs_primary_elf": len(primary), "inventory_total_elf_across_images": len(inventory),
               "rootfs_paths_including_hardlinks": len(expected_paths), "extracted_elf_paths": len(actual_paths),
               "unreadable_expected_elf": len(expected_paths & set(unreadable)),
               "hash_verified_primary_elf": len(rows), "libgcc_sha256": expected_libgcc,
               "negative_control_hits": negative_hits,
               "groups": {group: {"elf_with_static_match": sum(r[f"{group}_bytes"] > 0 for r in rows),
                                   "nonoverlapping_member_bytes": sum(r[f"{group}_bytes"] for r in rows),
                                   "elf_with_dynamic_import": sum(any(s in r["dynamic_helper_imports"].split(";")
                                                                       for pat in patterns if pat["group"] == group
                                                                       for s in pat["symbols"]) for r in rows),
                                   "members": [dict(member=pat["member"], text_bytes=len(pat["blob"]),
                                                    relocations=pat["relocations"], unmasked_bytes=pat["unmasked"],
                                                    text_sha256=pat["sha256"])
                                               for pat in patterns if pat["group"] == group]}
                          for group in MEMBERS},
               "all_group_union_bytes": sum(r["static_union_bytes"] for r in rows),
               "elf_with_any_static_match": sum(r["static_union_bytes"] > 0 for r in rows),
               "elf_with_any_dynamic_import": sum(bool(r["dynamic_helper_imports"]) for r in rows)}
    a.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "groups"}))


if __name__ == "__main__":
    main()
