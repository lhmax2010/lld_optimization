#!/usr/bin/env python3
"""Search exact libgcc member .text bytes in saved ARM ELF executable segments."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

MEMBERS = ("_udivsi3.o", "_divsi3.o", "_aeabi_ldivmod.o", "_aeabi_uldivmod.o",
           "_divmoddi4.o", "_udivmoddi4.o")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def executable_segments(data):
    if data[:6] != b"\x7fELF\x01\x01":
        return []
    phoff = struct.unpack_from("<I", data, 28)[0]
    entsize, count = struct.unpack_from("<HH", data, 42)
    out = []
    for i in range(count):
        pos = phoff + i * entsize
        p_type, p_offset, _, _, p_filesz, _, p_flags = struct.unpack_from("<IIIIIII", data, pos)
        if p_type == 1 and p_flags & 1 and p_offset + p_filesz <= len(data):
            out.append(data[p_offset:p_offset+p_filesz])
    return out


def text_section(data):
    """Return ELF32 little-endian .text and its relocation presence."""
    if data[:6] != b"\x7fELF\x01\x01":
        raise ValueError("expected ELF32 little-endian archive member")
    shoff = struct.unpack_from("<I", data, 32)[0]
    entsize, count, strings = struct.unpack_from("<HHH", data, 46)
    headers = [struct.unpack_from("<IIIIIIIIII", data, shoff+i*entsize) for i in range(count)]
    string_header = headers[strings]
    names = data[string_header[4]:string_header[4]+string_header[5]]
    def name(h):
        start = h[0]
        return names[start:names.find(b"\0", start)].decode("ascii", "replace")
    sections = {name(h): h for h in headers}
    h = sections[".text"]
    return data[h[4]:h[4]+h[5]], any(x in sections for x in (".rel.text", ".rela.text"))


def member_patterns(archive, output):
    patterns = {}
    for member in MEMBERS:
        obj = subprocess.run(["ar", "p", str(archive), member],
                             check=True, capture_output=True).stdout
        raw, relocated = text_section(obj)
        patterns[member] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                            "has_text_relocations": relocated, "blob": raw}
    return patterns


def count(haystack, needle):
    n = 0
    start = 0
    while needle and (idx := haystack.find(needle, start)) >= 0:
        n += 1
        start = idx + len(needle)
    return n


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--libgcc", type=Path, required=True)
    p.add_argument("--elf-raw", type=Path, required=True)
    p.add_argument("--extracted-root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    patterns = member_patterns(a.libgcc, a.output)
    doc = json.loads(a.elf_raw.read_text())
    results = []
    for key in sorted(doc["baseline"]["elf"].keys() & doc["candidate"]["elf"].keys()):
        side = {}
        rpm = doc["baseline"]["elf"][key]["rpm"].removesuffix(".rpm")
        for variant in ("baseline", "candidate"):
            path = a.extracted_root/variant/rpm/key
            if not path.is_file():
                side[variant] = {"status": "MISSING"}
                continue
            expected = doc[variant]["elf"][key]["sha256"]
            actual = sha(path)
            if actual != expected:
                side[variant] = {"status": "HASH_MISMATCH"}
                continue
            segs = executable_segments(path.read_bytes())
            side[variant] = {"status": "OK", "matches": {name: sum(count(seg, item["blob"]) for seg in segs)
                                                             for name, item in patterns.items()}}
        results.append({"elf": key, **side})
    meta = {name: {k: v for k, v in row.items() if k != "blob"} for name, row in patterns.items()}
    summary = {name: {side: sum(row.get(side, {}).get("matches", {}).get(name, 0) for row in results)
                      for side in ("baseline", "candidate")} for name in patterns}
    a.output.write_text(json.dumps({"schema": "exact-libgcc-member-text-v1", "libgcc_sha256": sha(a.libgcc),
                                    "members": meta, "summary": summary,
                                    "paired_elf": len(results), "files": results}, indent=2) + "\n")
    print(json.dumps({"paired_elf": len(results), "matches": summary}))


if __name__ == "__main__":
    main()
