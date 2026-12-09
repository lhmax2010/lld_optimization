"""K1 ET_REL and vmlinux coordinates and Map checks."""
from contextlib import ExitStack

TARGET_TYPES = {"vmlinux": 2, "object": 1}


def symbols(path, kind, names, build_id, debug_path=None):
    from elf import ELF
    from provenance import descriptor, need

    need(names and len(set(names)) == len(names), "expected distinct requested symbol names")
    with ExitStack() as stack:
        image = ELF(path)
        stack.callback(image.data.close)
        need((image.machine, image.is_64, image.endian, image.type) ==
             (40, False, "<", TARGET_TYPES[kind]), "wrong ARM ELF type")
        flags, = image.unpack("I", 36)
        need(flags & 0xff000000 == 0x05000000 and not flags & 0x400, "wrong ARM EABI")
        need((kind == "object" and build_id is None) or
             (isinstance(build_id, str) and build_id and image.build_id == build_id),
             "ELF Build ID does not match target")
        table = image
        evidence = {"target_type": kind, "elf": descriptor(path), "build_id": image.build_id,
                    "e_flags": flags, "debug_match": []}
        if debug_path:
            need(kind != "object", "use the unstripped input object for ET_REL provenance")
            table = ELF(debug_path)
            stack.callback(table.data.close)
            evidence.update(debug=descriptor(debug_path), debug_match=image.verify_debug(table))
        rows = table.symbols(wanted=set(names))
        need(rows is not None, "full symbol table or matching debuginfo required")
        locations = {}
        for name in names:
            matching = [sym for sym in rows if sym.name == name and sym.type == 2 and sym.section > 0]
            need(len(matching) == 1 and matching[0].size > 0, f"missing or ambiguous sized STT_FUNC: {name}")
            sym, = matching
            need(sym.section < len(image.sections), f"missing linked section for {name}")
            section = table.sections[sym.section]
            actual = image.sections[sym.section]
            start = table.code_address(sym)
            offset = start if image.type == 1 else start - actual.address
            need(actual.name == section.name and actual.flags & 6 == 6 and actual.kind == 1
                 and 0 <= offset < offset + sym.size <= actual.size, f"inconsistent executable range: {name}")
            if image.type == 1:
                need(actual.address == 0, "unexpected nonzero ET_REL section address")
            locations[name] = {"section_index": sym.section, "section": actual.name, "offset": offset,
                               "address": start if image.type == 2 else None, "size": sym.size,
                               "arm_state": "THUMB" if sym.value & 1 else "ARM", "binding": sym.binding}
        return {**evidence, "symbols": locations, "scope": "ELF_SYMBOL_COORDINATES"}


def validate_placement(coordinates, inputs, mapping, order):
    """Prove ordered coordinates from a locked vmlinux Map and ET_REL receipts."""
    from layout import parse_map
    from provenance import need

    need(coordinates["target_type"] == "vmlinux" and len(order) == len(set(order))
         and set(order) == coordinates["symbols"].keys() == inputs.keys(), "target or whitelist differs")
    rows = parse_map(mapping)
    placements = {}
    for name in order:
        final, source = coordinates["symbols"][name], inputs[name]
        code = source["location"]
        need(code["section"] == ".text." + name and code["offset"] == 0
             and final["section"] == ".text" and code["size"] == final["size"]
             and code["arm_state"] == final["arm_state"], f"not a single ordinary function section: {name}")
        matching = [entry for entry in rows.values() if entry.input == source["map_label"]]
        need(len(matching) == 1, f"no unique input row for {name}")
        row, = matching
        map_symbol = [(label, addr) for label, addr, _ in row.symbols if label == name]
        need(row.input.endswith(":(" + code["section"] + ")") and row.output == ".text"
             and row.size == code["size"] and row.address == final["address"]
             and map_symbol == [(name, final["address"])], f"Map and ELF disagree: {name}")
        placements[name] = {"address": row.address, "map_row": row.row, "output_row": row.output_row}
    need(len({row["output_row"] for row in placements.values()}) == 1, "functions occupy distinct output descriptions")
    addresses = [placements[name]["address"] for name in order]
    need(all(x < y for x, y in zip(addresses, addresses[1:])), "requested order not placed")
    return {"scope": "ELF_MAP_PLACEMENT_ONLY", "placements": placements,
            "isd_membership": "REQUIRES_LINKER_SCRIPT_EVIDENCE",
            "kernel_release_admission": "NOT_ESTABLISHED"}
