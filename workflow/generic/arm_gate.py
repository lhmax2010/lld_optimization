"""Check ARM instruction state, LLD thunks and EHABI records against real ELF/Map data."""
from bisect import bisect_right
from collections import defaultdict
import re

from identity import ELF, parse_map
from provenance import command, need


def defining_states(elf, names):
    markers = defaultdict(list)
    functions = defaultdict(set)
    for symbol in elf.symbols():
        if not 0 < symbol.section < len(elf.sections) or not elf.sections[symbol.section].flags & 4:
            continue
        if re.fullmatch(r"\$[atd](?:\..*)?", symbol.name) and symbol.type == 0:
            markers[symbol.section].append((symbol.value, symbol.name[1]))
        if symbol.type == 2 and symbol.size and symbol.name in names:
            functions[symbol.name].add((symbol.section, symbol.value, symbol.size))
    result = {}
    for name, definitions in functions.items():
        states = set()
        for section, value, _ in definitions:
            entries = sorted(set(markers[section]))
            offset = value & ~1
            index = bisect_right(entries, (offset, "z")) - 1
            expected = "t" if value & 1 else "a"
            need(index >= 0 and entries[index][1] == expected,
                 f"ARM mapping symbols disagree with STT_FUNC state: {name}")
            states.add(expected)
        need(len(states) == 1, f"ambiguous ARM state: {name}")
        result[name] = next(iter(states))
    return result


def states_for_file(elf_path, names):
    elf = ELF(elf_path)
    try:
        return defining_states(elf, names)
    finally:
        elf.data.close()


def arm_attributes(path, readelf, *, require_neon=False):
    text = command([readelf, "-A", path]).stdout
    attrs = dict(re.findall(r"^\s*(Tag_\w+):\s*(.*?)\s*$", text, re.M))
    need(attrs.get("Tag_CPU_arch") == "v7" and attrs.get("Tag_THUMB_ISA_use") == "Thumb-2"
         and (not require_neon or "NEON" in attrs.get("Tag_Advanced_SIMD_arch", ""))
         and attrs.get("Tag_ABI_VFP_args", "AAPCS") in ("AAPCS", "Base AAPCS"),
         f"ARMv7-A/Thumb-2/NEON softfp attributes differ: {path.name}")
    return {key: attrs.get(key, "NOT_RECORDED") for key in ("Tag_CPU_arch", "Tag_THUMB_ISA_use", "Tag_Advanced_SIMD_arch")}


def thunks(elf, rows):
    spans = [row for row in rows.values() if row.size and row.input == "<internal>:(.text.thunk)"]
    symbols = {(elf.code_address(sym), sym.size, sym.name) for sym in elf.symbols()
               if sym.name.startswith(("__ARM", "__Thumb")) and "Thunk_" in sym.name
               and sym.type == 2 and sym.size and 0 < sym.section < len(elf.sections)}
    need(all(any(row.address <= address and address+size <= row.address+row.size for row in spans)
             for address, size, _ in symbols), "LLD thunk symbol is outside recorded thunk section")
    need(sum(row.size for row in spans) == sum(size for _, size, _ in symbols),
         "LLD thunk bytes lack exact symbol accounting")
    return {"count": len(symbols), "bytes": sum(size for _, size, _ in symbols),
            "symbols": sorted(symbols), "range_vs_interworking": "UNKNOWN" if symbols else "NO_THUNKS"}


def prel31(addr, word):
    offset = word & 0x7fffffff
    return (addr + offset - (0x80000000 if offset & 0x40000000 else 0)) & 0xffffffff


def ehabi(elf, rows):
    exidx = next((s for s in elf.sections if s.name == ".ARM.exidx"), None)
    need(exidx is not None and exidx.size > 0 and exidx.size % 8 == 0, "missing or malformed ARM.exidx")
    extab = [row for row in rows.values() if row.output == ".ARM.extab" and row.size]
    addresses, descriptors = [], []
    for offset in range(0, exidx.size, 8):
        ptr, word = elf.unpack("II", exidx.offset+offset)
        address = prel31(exidx.address+offset, ptr)
        need(not addresses or address > addresses[-1], "ARM.exidx addresses are not strictly increasing")
        addresses.append(address)
        if word == 1 or word & 0x80000000:
            desc = ("cantunwind" if word == 1 else "compact", word)
        else:
            target = prel31(exidx.address+offset+4, word)
            owners = [row for row in extab if row.address <= target and target+4 <= row.address+row.size]
            need(len(owners) == 1, "ARM.extab reference has no unique Map owner")
            owner, = owners
            desc = ("extab", owner.input, target-owner.address)
        descriptors.append(desc)
    coverage = {}
    for row in rows.values():
        if row.output != ".text" or not row.size or row.input.startswith("<internal>"):
            continue
        prev = bisect_right(addresses, row.address)-1
        need(prev >= 0 and row.input not in coverage, "ARM.exidx is missing unique input-section coverage")
        changes = [(0, descriptors[prev])]
        for index in range(prev+1, bisect_right(addresses, row.address+row.size-1)):
            if descriptors[index] != changes[-1][1]:
                changes.append((addresses[index]-row.address, descriptors[index]))
        coverage[row.input] = changes
    need(coverage, "no ARM input-section unwind coverage")
    return coverage, {"entries": len(addresses), "text_sections": len(coverage), "exidx_bytes": exidx.size,
                      "extab_bytes": sum(s.size for s in elf.sections if s.name == ".ARM.extab"),
                      "functional_unwind": "NOT_MEASURED"}


def compare(base, ordered, names, readelf):
    results = {}
    coverage = {}
    for directory in (base, ordered):
        path, map_path = directory
        rows = parse_map(map_path.read_text())
        elf = ELF(path)
        try:
            state = defining_states(elf, set(names))
            need(set(state) == set(names), "ranked ARM symbol definition missing")
            attrs = arm_attributes(path, readelf)
            coverage[path], unwind = ehabi(elf, rows)
            results[path] = {"states": state, "attributes": attrs, "thunks": thunks(elf, rows),
                             "unwind": unwind, "elf_bytes": len(elf.data),
                             "text_bytes": next(s.size for s in elf.sections if s.name == ".text")}
        finally:
            elf.data.close()
    before, after = results[base[0]], results[ordered[0]]
    need(before["states"] == after["states"], "ranked ARM instruction state changed")
    need(before["attributes"] == after["attributes"], "ARM EABI attributes changed")
    need(coverage[base[0]] == coverage[ordered[0]], "ARM unwind descriptors changed for a linked input section")
    need(all(after["thunks"][k] <= before["thunks"][k] for k in ("count", "bytes")), "orderfile increased ARM thunks")
    return {"baseline": before, "candidate": after,
            "unwind_scope": "Map-relative descriptor and extab-reference equivalence"}
