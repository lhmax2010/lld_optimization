"""Correlate retained ARM input relocs, linked thunks, PLT, and EHABI coverage."""
import csv
import re
import subprocess
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path

from audit_pair import AUDIT, CWD, GROUPS, LOCK, WRAP, read_run, result, section_of, tsv, write_json
from cgprofile import relocation_rows
from elf import ELF

BRANCH_TYPES = {0x0A: "R_ARM_THM_CALL", 0x1E: "R_ARM_THM_JUMP24", 0x33: "R_ARM_THM_JUMP19"}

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

def branch_receipts(group, result_data, all_inputs):
    elf, _, by_input = result_data
    start = section_of(elf, ".text")
    dest = AUDIT / group
    with (dest / "thunks.tsv").open() as stream:
        thunk_rows = {int(x["address"]): x for x in csv.DictReader(stream, delimiter="\t")}
    plt = subprocess.check_output([*WRAP[:-1], str(Path(WRAP[-1]).with_name("llvm-objdump")),
                                   "-d", "-j", ".plt", read_run(group) / "result.elf"], text=True)
    (dest / "plt-disassembly.txt").write_text(plt)
    plt_symbols = {name: int(address, 16) for address, name in
                   re.findall(r"^([0-9a-f]+) <([^>]+)@plt>:$", plt, re.M)}
    thunk_targets = {}
    for address, row in thunk_rows.items():
        assert row["name"].startswith("__ThumbV7PILongThunk_") and row["size"] == "12"
        h1, l1, h2, l2, add, bx = elf.unpack("HHHHHH", start.offset + address - start.address)
        assert h1 & 0xFBF0 == 0xF240 and h2 & 0xFBF0 == 0xF2C0 and (add, bx) == (0x44FC, 0x4760)
        actual_target = (address + 12 + mov_imm(h1, l1) + (mov_imm(h2, l2) << 16)) & 0xFFFFFFFF
        sym = row["name"].removeprefix("__ThumbV7PILongThunk_")
        assert plt_symbols[sym] == actual_target
        assert elf.symbols(wanted={sym})  # DSO import name is represented in retained symtab.
        thunk_targets[address] = sym, actual_target

    observations = []
    for token, source in all_inputs.items():
        origin = ELF(source)
        tables = {}
        for rel in origin.sections:
            if rel.kind not in (4, 9, 0x40000014) or not 0 < rel.info < len(origin.sections):
                continue
            s = origin.sections[rel.info]
            if (s.flags & 6) != 6:
                continue
            rows = by_input.get(f"{token}:({s.name})", [])
            if len(rows) != 1 or rows[0].size != s.size or rows[0].output != ".text":
                continue
            placed = rows[0]
            for offset, symbol_index, kind in relocation_rows(origin, rel):
                if kind not in BRANCH_TYPES or offset + 4 > s.size:
                    continue
                pc = placed.address + offset
                target = thumb_branch(elf, start.offset + pc - start.address, pc, kind)
                if target not in thunk_targets:
                    continue
                if rel.link not in tables:
                    tables[rel.link] = origin.indexed_symbols(rel.link)
                name, plt_addr = thunk_targets[target]
                original_name = tables[rel.link][symbol_index].name
                assert name == original_name, (name, original_name)
                distance = plt_addr - (pc + 4)
                in_range = -(1 << (20 if kind == 0x33 else 24)) <= distance < (1 << (20 if kind == 0x33 else 24))
                observations.append({"file": token, "input_section": s.name, "input_offset": offset,
                    "relocation": BRANCH_TYPES[kind], "symbol": name, "branch_va": f"0x{pc:x}",
                    "thunk_va": f"0x{target:x}", "arm_plt_va": f"0x{plt_addr:x}", "distance_to_plt": distance,
                    "direct_range_ok": in_range,
                    "cause": "THUMB_TO_ARM_PLT" if kind != 0x0A and in_range else "REVIEW"})
    tsv(dest / "thunk-callers.tsv", observations)
    by_thunk = Counter(row["thunk_va"] for row in observations if row["cause"] == "THUMB_TO_ARM_PLT")
    assert all(row["cause"] == "THUMB_TO_ARM_PLT" for row in observations)
    assert len(by_thunk) == len(thunk_rows)
    return {"verified_interworking_thunks": len(by_thunk), "known_range_only_thunks": 0,
            "sites": len(observations), "relocations": dict(Counter(row["relocation"] for row in observations))}

def unwind_rows(target):
    elf, sections, by_input = target
    exidx = section_of(elf, ".ARM.exidx")
    extab = [row for row in sections.values() if row.output == ".ARM.extab" and row.size]
    extab.sort(key=lambda row: row.address)
    extab_starts = [row.address for row in extab]
    table = {}
    for i in range(0, exidx.size, 8):
        pointer, unwind = elf.unpack("II", exidx.offset + i)
        address = (exidx.address + i + signed(pointer & 0x7FFFFFFF, 31)) & 0xFFFFFFFF
        if unwind == 1:
            value = "CANTUNWIND"
        elif unwind & 0x80000000:
            value = f"INLINE_0x{unwind:08x}"
        else:
            pointer = exidx.address + i + 4 + signed(unwind & 0x7FFFFFFF, 31)
            row = extab[bisect_right(extab_starts, pointer) - 1]
            assert row.address <= pointer < row.address + row.size
            value = f"EXTAB_{row.input}+{pointer-row.address}"
        assert not table or address > last_key
        table[address] = value
        last_key = address
    addresses = list(table)
    checks = {}
    for token, rows in by_input.items():
        placed = [r for r in rows if r.size and r.output == ".text" and not r.input.startswith("<internal>")]
        if not placed:
            continue
        assert len(placed) == 1, token
        r = placed[0]
        preceding = bisect_right(addresses, r.address) - 1
        assert preceding >= 0
        covered = [(0, table[addresses[preceding]])]
        high = bisect_left(addresses, r.address + r.size)
        for address in addresses[preceding + 1:high]:
            if table[address] != covered[-1][1]:
                covered.append((address - r.address, table[address]))
        checks[token] = covered
    return table, checks

def main():
    all_inputs = {entry["token"]: Path(entry["path"]) for entry in LOCK["objects"]}
    from audit_pair import read_json
    all_inputs.update({entry["label"]: Path(entry["member"]["path"])
                       for entry in read_json(AUDIT / "archive-members.json")})
    results = [result(group) for group in GROUPS]
    branch = {group: branch_receipts(group, target, all_inputs) for group, target in zip(GROUPS, results)}
    write_json(AUDIT / "thunk-attribution.json", branch)
    (off, off_by_input), (on, on_by_input) = [unwind_rows(target) for target in results]
    assert off_by_input.keys() == on_by_input.keys()
    mismatches = {name: {"R-A1": off_by_input[name], "R-A2": on_by_input[name]}
                  for name in off_by_input if off_by_input[name] != on_by_input[name]}
    summary = {"entries": {"R-A1": len(off), "R-A2": len(on)}, "matched_text_sections": len(off_by_input),
               "mismatched_descriptors": mismatches}
    for group, table in zip(GROUPS, (off, on)):
        tsv(AUDIT / group / "exidx.tsv", [{"va": hex(k), "unwind": v} for k,v in table.items()])
    write_json(AUDIT / "unwind-coverage.json", summary)
    print("Thunk", branch, "EHABI entries", summary["entries"], "sections", len(off_by_input),
          "mismatches", len(mismatches))

if __name__ == "__main__":
    main()
