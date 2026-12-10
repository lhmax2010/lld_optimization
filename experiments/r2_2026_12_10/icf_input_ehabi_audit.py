#!/usr/bin/env python3
"""Audit every printed ARM ICF text fold against its relocatable input EHABI.

Manifest JSON is local-only: [{component,target,root,cwd,results}]. No input is
modified.  The CSV deliberately stores object identities relative to the
saved build tree, never an absolute host path.
"""
import argparse
import csv
import json
from functools import lru_cache
from pathlib import Path
import re
import struct
import subprocess

SHT_ARM_EXIDX = 0x70000001
R_ARM_NONE = 0
R_ARM_PREL31 = 42


class ParseError(Exception):
    pass


def cstr(blob, offset):
    if offset >= len(blob):
        raise ParseError("string-table offset outside table")
    return blob[offset:blob.find(b"\0", offset)].decode(errors="replace")


class Object:
    def __init__(self, data):
        if data[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<H", data, 16)[0] != 1:
            raise ParseError("not ARM little-endian ELF32 relocatable object")
        if struct.unpack_from("<H", data, 18)[0] != 40:
            raise ParseError("not EM_ARM")
        self.data = data
        shoff = struct.unpack_from("<I", data, 32)[0]
        entsize, count, names = struct.unpack_from("<HHH", data, 46)
        if not shoff or entsize < 40 or count == 0 or names >= count:
            raise ParseError("invalid section-header table")
        self.sec = []
        for i in range(count):
            off = shoff + i * entsize
            if off + 40 > len(data):
                raise ParseError("section header outside object")
            n, typ, flags, addr, start, size, link, info, align, es = struct.unpack_from("<10I", data, off)
            self.sec.append(dict(index=i, noff=n, type=typ, flags=flags, offset=start,
                                 size=size, link=link, info=info, entsize=es))
        namesec = self.sec[names]
        table = self.content(namesec)
        for s in self.sec:
            s["name"] = cstr(table, s["noff"])

    def content(self, s):
        off, size = s["offset"], s["size"]
        if off + size > len(self.data):
            raise ParseError("section data outside object")
        return self.data[off:off + size]

    def section(self, name):
        matches = [s for s in self.sec if s["name"] == name]
        if len(matches) != 1:
            raise ParseError(f"section {name}: matches={len(matches)}")
        return matches[0]

    def symbols(self, index):
        s = self.sec[index]
        if s["type"] != 2 or s["entsize"] < 16 or s["link"] >= len(self.sec):
            raise ParseError("bad symtab")
        blob = self.content(s)
        names = self.content(self.sec[s["link"]])
        out = []
        for off in range(0, len(blob), s["entsize"]):
            if off + 16 > len(blob):
                raise ParseError("truncated symbol")
            noff, value, size, info, other, shndx = struct.unpack_from("<IIIBBH", blob, off)
            name = cstr(names, noff) if noff else ""
            out.append(dict(name=name, value=value, shndx=shndx,
                            type=info & 15))
        return out

    def relocs(self, target_index):
        out = []
        for s in self.sec:
            if s["info"] != target_index or s["type"] not in (9, 4):
                continue
            if s["link"] >= len(self.sec):
                raise ParseError("bad relocation symbol-table link")
            symbols = self.symbols(s["link"])
            blob = self.content(s)
            width = 8 if s["type"] == 9 else 12
            if len(blob) % width:
                raise ParseError("truncated relocation table")
            for off in range(0, len(blob), width):
                place, info = struct.unpack_from("<II", blob, off)
                si, typ = info >> 8, info & 255
                if si >= len(symbols):
                    raise ParseError("relocation symbol outside symtab")
                addend = struct.unpack_from("<i", blob, off + 8)[0] if width == 12 else None
                out.append(dict(offset=place, type=typ, sym=symbols[si], addend=addend))
        return out

    def target_id(self, r):
        sym = r["sym"]
        if sym["name"]:
            return ("symbol", sym["name"], sym["value"], r["addend"])
        if sym["shndx"] < len(self.sec):
            return ("section", self.sec[sym["shndx"]]["name"], sym["value"], r["addend"])
        return ("special", sym["shndx"], sym["value"], r["addend"])

    def signature(self, text_name):
        text = self.section(text_name)
        ex = [s for s in self.sec if s["type"] == SHT_ARM_EXIDX and s["link"] == text["index"]]
        if not ex:
            return ("GENERATED_CANTUNWIND",), "no input exidx; linker generates CANTUNWIND"
        if len(ex) != 1:
            raise ParseError(f"linked exidx count={len(ex)}")
        ex = ex[0]
        content = self.content(ex)
        if len(content) != 8:
            raise ParseError(f"exidx bytes={len(content)}, expected 8")
        code, desc = struct.unpack("<II", content)
        relocs = self.relocs(ex["index"])
        code_reloc = [r for r in relocs if r["offset"] == 0 and r["type"] == R_ARM_PREL31]
        if len(code_reloc) != 1 or code_reloc[0]["sym"]["shndx"] != text["index"] or code_reloc[0]["sym"]["value"] != 0 or code & 0x7fffffff:
            raise ParseError("exidx first word is not start-of-text PREL31")
        marker = [r for r in relocs if r["type"] == R_ARM_NONE and r["offset"] < 8]
        if len(marker) > 1:
            raise ParseError("multiple exidx personality markers")
        personality = self.target_id(marker[0]) if marker else None
        other = [r for r in relocs if r not in code_reloc and r not in marker]
        if desc == 1:
            if other: raise ParseError("CANTUNWIND has unexpected relocation")
            return ("CANTUNWIND", personality), "explicit CANTUNWIND"
        if desc & 0x80000000:
            if other: raise ParseError("inline unwind has unexpected relocation")
            return ("INLINE", desc, personality), f"inline unwind word=0x{desc:08x}"
        # A PREL31 reference into .ARM.extab, with possible personality/LSDA
        # relocations inside the table. Normalize the relocation sites and
        # compare resolved targets rather than section addresses.
        ref = [r for r in other if r["offset"] == 4 and r["type"] == R_ARM_PREL31]
        if len(ref) != 1 or len(other) != 1:
            raise ParseError("extab descriptor relocation unsupported")
        sym = ref[0]["sym"]
        if sym["shndx"] >= len(self.sec):
            raise ParseError("extab reference target not an input section")
        extab = self.sec[sym["shndx"]]
        if not extab["name"].startswith(".ARM.extab"):
            raise ParseError("exidx second word target is not extab")
        ext = bytearray(self.content(extab))
        ext_rels = self.relocs(extab["index"])
        normalized = []
        for r in ext_rels:
            if r["offset"] + 4 > len(ext):
                raise ParseError("extab relocation outside section")
            implicit = struct.unpack_from("<I", ext, r["offset"])[0]
            normalized.append((r["offset"], r["type"], self.target_id(r), implicit))
            ext[r["offset"]:r["offset"] + 4] = b"\0" * 4
        # Layout-local references to this extab are not semantic identity.
        # Any unresolved offset/range ambiguity remains UNPARSEABLE.
        if desc != 0 or sym["value"] != 0 or ref[0]["addend"] not in (None, 0):
            raise ParseError("nonzero extab entry offset/addend")
        return ("EXTAB", bytes(ext).hex(), tuple(normalized), personality), \
               f"extab bytes={len(ext)}, relocations={len(normalized)}"


def parse_fold_log(path):
    selected = None
    pairs = []
    for line in path.open(errors="replace"):
        if line.startswith("selected section "):
            selected = line[len("selected section "):].strip()
        elif line.lstrip().startswith("removing identical section "):
            removed = line.strip()[len("removing identical section "):]
            if selected is None:
                raise ParseError("removed section without selected section")
            if removed.rsplit(":(", 1)[-1].startswith(".text"):
                pairs.append((selected, removed))
    return pairs


def split_description(desc):
    if ":(" not in desc or not desc.endswith(")"):
        raise ParseError("bad ICF section description")
    obj, section = desc.rsplit(":(", 1)
    return obj, section[:-1]


@lru_cache(maxsize=2048)
def object_bytes(path, member):
    if member is None:
        return path.read_bytes()
    run = subprocess.run(["ar", "p", str(path), member], capture_output=True)
    if run.returncode:
        raise ParseError("archive member extraction failed")
    return run.stdout


def read_signature(root, cwd, desc):
    obj, section = split_description(desc)
    member = None
    marker = obj.rfind(".a(")
    if marker >= 0 and obj.endswith(")"):
        member = obj[marker + 3:-1]
        obj = obj[:marker + 2]
    path = (root / obj.lstrip("/")) if obj.startswith("/") else (root / cwd.lstrip("/") / obj)
    path = path.resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ParseError("input object absent or outside root")
    parsed = Object(object_bytes(path, member))
    return parsed.signature(section)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--arm", choices=("R2", "R3"), required=True)
    a = p.parse_args()
    rows = []
    for item in json.loads(a.manifest.read_text()):
        folder = Path(item["results"])
        root = Path(item["root"])
        cwd = item["cwd"]
        pairs = parse_fold_log(folder / f"{a.arm}.stdout") + parse_fold_log(folder / f"{a.arm}.stderr")
        for selected, removed in pairs:
            if not split_description(removed)[1].startswith(".text"):
                continue
            try:
                left, left_reason = read_signature(root, cwd, selected)
                right, right_reason = read_signature(root, cwd, removed)
                if left[0] == right[0] == "GENERATED_CANTUNWIND":
                    status = "NO_EXIDX_BOTH"
                elif left == right or (left[0] == "GENERATED_CANTUNWIND" and right == ("CANTUNWIND", None)) or (right[0] == "GENERATED_CANTUNWIND" and left == ("CANTUNWIND", None)):
                    status = "SAME"
                else:
                    status = "DIFFERENT"
                reason = f"selected={left_reason}; removed={right_reason}"
            except (ParseError, OSError, struct.error, ValueError) as e:
                status = "UNPARSEABLE"
                reason = str(e)
            rows.append(dict(component=item["component"], target=item["target"], arm=a.arm,
                             selected=selected, removed=removed, status=status, reason=reason))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    counts = {s: sum(x["status"] == s for x in rows) for s in ("SAME", "DIFFERENT", "NO_EXIDX_BOTH", "UNPARSEABLE")}
    print(json.dumps({"arm": a.arm, "printed_text_folds": len(rows), "counts": counts}))


if __name__ == "__main__":
    main()
