#!/usr/bin/env python3
"""Attribute linked Thumb thunks using the archived inputs and ARM relocations."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"workflow/vendor/validator"))
from elf import ELF
from layout import parse_map

def signed(word, bits):
    return word - (1 << bits) if word & (1 << (bits - 1)) else word

def thumb_branch(elf, file_at, address, kind):
    hi, lo = elf.unpack("HH", file_at)
    opcode = lo & 0xD000
    if hi & 0xF800 != 0xF000 or opcode != {0x0A: 0xD000, 0x1E: 0x9000, 0x33: 0x8000}[kind]:
        return None
    s, j1, j2 = (hi >> 10) & 1, (lo >> 13) & 1, (lo >> 11) & 1
    if kind == 0x33:
        offset = (s << 20) | (j2 << 19) | (j1 << 18) | ((hi & 0x3F) << 12) | ((lo & 0x7FF) << 1)
        return address + 4 + signed(offset, 21)
    i1, i2 = int(not (j1 ^ s)), int(not (j2 ^ s))
    offset = (s << 24) | (i1 << 23) | (i2 << 22) | ((hi & 0x3FF) << 12) | ((lo & 0x7FF) << 1)
    return address + 4 + signed(offset, 25)

def mov_imm(hi, lo):
    return ((hi & 0xF) << 12) | ((hi & 0x400) << 1) | ((lo & 0x7000) >> 4) | (lo & 0xFF)


def relocation_rows(elf, section):
    size = 12 if section.kind == 4 else 8
    if section.entry_size != size or section.size % size:
        raise ValueError("Invalid ARM relocation record size")
    for offset in range(section.offset, section.offset+section.size, size):
        address, info = elf.unpack("II", offset)
        yield address, info >> 8, info & 255


def audit(bundle, dso, tool):
    binary = bundle/dso
    elf = ELF(binary)
    text = next(s for s in elf.sections if s.name==".text")
    plt = subprocess.check_output([tool,"-d","-j",".plt",binary], text=True)
    plts = {name:int(addr,16) for addr,name in re.findall(r"^([0-9a-f]+) <([^>]+)@plt>:$",plt,re.M)}
    rows = parse_map((bundle/"final.map").read_text()).values()
    physical = (bundle/"build-cwd.txt").read_text().strip().lstrip("/")
    by_obj_sec = defaultdict(list)
    for row in rows:
        if row.output != ".text" or not row.size: continue
        obj, section = row.input.rsplit(":(",1)
        obj=obj.lstrip("/")
        if obj.startswith(physical+"/"): obj=obj[len(physical)+1:]
        by_obj_sec[(obj,section[:-1])].append(row)
    thunks={}
    entries = {(elf.code_address(s), s.size, s.name) for s in elf.symbols()
               if s.type == 2 and s.size and s.name.startswith("__ThumbV7PILongThunk_")}
    for address,size,name in sorted(entries):
        off=text.offset+address-text.address
        h1,l1,h2,l2,add,bx=elf.unpack("HHHHHH",off)
        assert size==12 and h1&0xFBF0==0xF240 and h2&0xFBF0==0xF2C0 and (add,bx)==(0x44FC,0x4760)
        target=(address+12+mov_imm(h1,l1)+(mov_imm(h2,l2)<<16))&0xffffffff
        symbol=name.removeprefix("__ThumbV7PILongThunk_")
        assert plts[symbol]==target and target%2==0
        thunks[address]=(symbol,target)
    sites=[]
    with tarfile.open(bundle/"link-inputs.tar") as archive, TemporaryDirectory() as scratch:
        for item in archive.getmembers():
            if not item.isfile() or not item.name.endswith(".o"): continue
            key=item.name.split("/",1)[1]
            if key.startswith(physical+"/"): key=key[len(physical)+1:]
            if not any(obj==key for obj,_ in by_obj_sec): continue
            temp=Path(scratch)/"obj"
            temp.write_bytes(archive.extractfile(item).read())
            entry=ELF(temp)
            try:
                for rel in entry.sections:
                    if rel.kind not in (4,9) or not 0<rel.info<len(entry.sections): continue
                    source=entry.sections[rel.info]
                    if not source.flags&4: continue
                    matches=by_obj_sec[(key,source.name)]
                    if len(matches)!=1 or matches[0].size!=source.size: continue
                    place=matches[0]
                    rel_syms=entry.indexed_symbols(rel.link)
                    for offset,index,kind in relocation_rows(entry,rel):
                        if kind not in (0x0a,0x1e,0x33) or offset+4>source.size: continue
                        pc=place.address+offset
                        branch=thumb_branch(elf,text.offset+pc-text.address,pc,kind)
                        if branch not in thunks: continue
                        sym,target=thunks[branch]
                        assert rel_syms[index].name==sym
                        delta=target-(pc+4)
                        limit=1<<(20 if kind==0x33 else 24)
                        sites.append({"symbol":sym,"branch_address":pc,"thunk_address":branch,
                                      "plt_address":target,"raw_distance_fits":-limit<=delta<limit,
                                      "thumb_tail_branch":kind in (0x1e,0x33)})
            finally:
                entry.data.close()
    elf.data.close()
    classified={row["thunk_address"] for row in sites if row["raw_distance_fits"] and row["thumb_tail_branch"]}
    return {"total_recognized_thunks": len(thunks), "matched_thumb_to_arm_plt": len(classified),
            "matched_call_sites": len(sites),
            "observed_range_limited_sites": sum(not row["raw_distance_fits"] for row in sites),
            "unclassified_recognized_thunks": len(thunks)-len(classified), "sites": sites}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--dso", default="libavcodec.so.62")
    parser.add_argument("--llvm-objdump", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.evidence, args.dso, args.llvm_objdump), indent=2, sort_keys=True))
