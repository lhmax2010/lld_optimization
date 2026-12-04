"""Positive DWARF evidence for training identities and Release inline instances."""
from collections import defaultdict
from functools import lru_cache
import posixpath
import re

from shared import file_sha, require
from identity import ELF, catalog

VERIFIED = "VERIFIED_DEBUG_ELF_DWARF_TU"
REFERENCES = ("DW_AT_abstract_origin", "DW_AT_specification")
C_LANG = {1, 2, 12, 29, 44}
C_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


def value(die, attr, default=None):
    entry = die.attributes.get(attr)
    return entry.value if entry else default


def text(die, attr, default=""):
    entry = value(die, attr)
    return entry.decode("utf-8", errors="strict") if isinstance(entry, bytes) else default


def references(die):
    """A concrete DIE may have a specification and an abstract origin."""
    pending, seen = [die], set()
    while pending:
        row = pending.pop()
        if row.offset in seen:
            continue
        seen.add(row.offset)
        yield row
        for attr in reversed(REFERENCES):
            if attr in row.attributes:
                target = row.get_DIE_from_attribute(attr)
                require(target.tag == "DW_TAG_subprogram", "identity reference is not a subprogram")
                pending.append(target)


def namespaces(die):
    chain = list(references(die))
    origin_dies = [row for row in chain if row.tag == "DW_TAG_subprogram"]
    if not origin_dies:
        return None
    terminals = [row for row in origin_dies if not any(key in row.attributes for key in REFERENCES)]
    if not terminals:
        return None
    explicit = {name for row in chain for key in ("DW_AT_linkage_name", "DW_AT_MIPS_linkage_name")
                if (name := text(row, key))}
    if len(explicit) > 1:
        return None
    if explicit:
        name, method = explicit.pop(), "DWARF_LINKAGE_NAME"
    else:
        # C without DW_AT_linkage_name is admissible only for an unmangled exact C spelling.
        # The caller still needs a matching STT_FUNC extent or an identified inline origin.
        names = {name for row in origin_dies if (name := text(row, "DW_AT_name"))}
        if len(names) != 1 or any(value(row.cu.get_top_DIE(), "DW_AT_language") not in C_LANG for row in terminals):
            return None
        name = names.pop()
        if not C_NAME.fullmatch(name):
            return None
        method = "DWARF_C_UNMANGLED_LINKAGE"
    return name, method, terminals


def pc_ranges(die):
    from elftools.dwarf.descriptions import describe_form_class

    attrs = die.attributes
    if "DW_AT_ranges" in attrs:
        ranges = die.cu.dwarfinfo.range_lists().get_range_list_at_offset(attrs["DW_AT_ranges"].value, die.cu)
        base = value(die.cu.get_top_DIE(), "DW_AT_low_pc")
        result = []
        for entry in ranges:
            if hasattr(entry, "base_address"):
                base = entry.base_address
            elif entry.is_absolute:
                result.append((entry.begin_offset, entry.end_offset))
            elif base is None:
                return ()
            else:
                result.append((base + entry.begin_offset, base + entry.end_offset))
    elif "DW_AT_low_pc" in attrs and "DW_AT_high_pc" in attrs:
        low, high = attrs["DW_AT_low_pc"].value, attrs["DW_AT_high_pc"]
        kind = describe_form_class(high.form)
        if kind not in ("address", "constant"):
            return ()
        result = [(low, high.value if kind == "address" else low + high.value)]
    else:
        return ()
    return tuple(sorted(set((a, b) for a, b in result if 0 < a < b)))


def mapped_cu(die, source_roots):
    top = die.cu.get_top_DIE()
    source = text(top, "DW_AT_name")
    directory = text(top, "DW_AT_comp_dir")
    if not source or not posixpath.isabs(posixpath.join(directory, source)):
        return None
    full = posixpath.normpath(posixpath.join(directory, source))
    matches = {full[len(root) + 1:] for root in source_roots if full.startswith(root + "/")}
    return next(iter(matches)) if len(matches) == 1 else None


def checked_symbols(provider, names, *, include_unsized=False):
    """Use exact sized function symbols in executable sections and check both object identities."""
    reference = ELF(provider["elf"])
    debug = ELF(provider["symbols"])
    try:
        require(reference.type == 3 and reference.build_id == debug.build_id == provider["build_id"],
                "ELF / debug GNU Build ID mismatch")
        require((reference.machine, reference.is_64, reference.endian) == (debug.machine, debug.is_64, debug.endian),
                "ELF / debug target mismatch")
        executable = {(s.name, s.address, s.size, s.flags) for s in reference.sections if s.flags & 4}
        result = defaultdict(set)
        for fn in debug.symbols(wanted=names):
            if (fn.type != 2 and not (include_unsized and fn.type == 0)) or not (fn.size or include_unsized) or not 0 < fn.section < len(debug.sections):
                continue
            sec = debug.sections[fn.section]
            start = fn.value & ~1 if reference.machine == 40 else fn.value
            if ((sec.name, sec.address, sec.size, sec.flags) in executable and
                    sec.address <= start < sec.address + sec.size and start + fn.size <= sec.address + sec.size):
                result[fn.name].add((start, start + fn.size, sec.name, start - sec.address))
        return result
    finally:
        reference.data.close()
        debug.data.close()


def dwarf_index(debug_path, names, roots, *, inline=False):
    from elftools.elf.elffile import ELFFile

    roots = tuple(posixpath.normpath(root) for root in roots)
    require(roots and len(set(roots)) == len(roots) and all(root != "/" and posixpath.isabs(root) for root in roots),
            "missing or ambiguous frozen DWARF source roots")
    result = defaultdict(list)
    with debug_path.open("rb") as debug:
        elf = ELFFile(debug)
        require(elf.has_dwarf_info(strict=True), "matching debug ELF has no DWARF")
        dwarf = elf.get_dwarf_info(follow_links=False)

        @lru_cache(maxsize=4096)
        def resolve(die):
            detail = namespaces(die)
            if detail:
                name, method, terminal = detail
                origin_tus = {mapped_cu(item, roots) for item in terminal}
                if len(origin_tus) == 1 and None not in origin_tus:
                    return name, method, origin_tus.pop(), tuple(sorted(item.offset for item in terminal))
            return None

        wanted = "DW_TAG_inlined_subroutine" if inline else "DW_TAG_subprogram"
        for cu in dwarf.iter_CUs():
            for die in cu.iter_DIEs():
                if die.tag != wanted:
                    continue
                info = resolve(die)
                if not info or info[0] not in names:
                    continue
                name, method, tu, offsets = info
                own_tu = mapped_cu(die, roots)
                row = {"name": name, "tu": tu, "instance_tu": own_tu, "die": die.offset,
                       "origin_dies": offsets, "linkage_evidence": method, "ranges": pc_ranges(die)}
                if inline:
                    if "DW_AT_abstract_origin" not in die.attributes or not own_tu or not row["ranges"]:
                        continue
                    caller = die.get_parent()
                    while caller and caller.tag != "DW_TAG_subprogram":
                        caller = caller.get_parent()
                    parent = resolve(caller) if caller else None
                    if not parent:
                        continue
                    row.update(caller=parent[0], caller_tu=parent[2], caller_ranges=pc_ranges(caller))
                result[name].append(row)
    return result


def training_catalog(provider, names):
    spans = checked_symbols(provider, names)
    dw = dwarf_index(provider["symbols"], names, provider["source_roots"])
    result = defaultdict(list)
    for name, candidates in spans.items():
        for start, end, section, offset in sorted(candidates):
            rows = [row for row in dw[name] if row["ranges"] == ((start, end),) and row["tu"] == row["instance_tu"]]
            groups = {(row["tu"], row["origin_dies"]) for row in rows}
            if len(groups) != 1:
                continue
            tu, _ = next(iter(groups))
            result[name].append({"name": name, "tu": tu, "section": section, "section_offset": offset,
                                 "address": start, "size": end - start, "kind": VERIFIED,
                                 "build_id": provider["build_id"], "dwarf_dies": [row["die"] for row in rows]})
    return result


def profile_namespaces(provider, profile_names):
    """Bind a full source prefix to an actual DWARF CU for each exact IRPGO name."""
    local = [name for name in profile_names if ";" in name]
    names = {name.rsplit(";", 1)[1] for name in local}
    evidence = dwarf_index(provider["symbols"], names, provider["source_roots"])
    result = {}
    for full in local:
        prefix, name = full.rsplit(";", 1)
        candidates = {prefix}
        if posixpath.isabs(prefix):
            candidates = {prefix[len(root)+1:] for root in provider["source_roots"] if prefix.startswith(root+"/")}
        matching = {row["tu"] for row in evidence[name] if row["tu"] in candidates}
        if len(matching) == 1:
            result[full] = next(iter(matching))
    return result


def verified_inline_instances(image, wanted, instances=None):
    """Return receipts indexed by (exact linkage name, origin TU), with no inference from absence."""
    if instances is None:
        instances = dwarf_index(image["symbols"], {name for name, _ in wanted}, image["source_roots"], inline=True)
    names = {name for name, _ in wanted}
    callers = {row["caller"] for rows in instances.values() for row in rows}
    outline = checked_symbols(image, names, include_unsized=True)
    definitions = catalog(image, names | callers)
    receipts = {}
    for name, tu in sorted(wanted):
        # A separately named/located outline could be admitted only by the normal binding gate.
        if outline.get(name) or definitions.get(name):
            continue
        proven = []
        for item in instances.get(name, []):
            if item["tu"] != tu:
                continue
            matched = [row for row in definitions.get(item["caller"], []) if row["tu"] == item["caller_tu"]
                       and all(any(begin <= lo < hi <= end for begin, end in item["caller_ranges"]) and
                               row["address"] <= lo < hi <= row["address"] + row["size"]
                               for lo, hi in item["ranges"])]
            if len(matched) == 1:
                proven.append({**item, "caller_map_section": matched[0]["section"]})
        if proven:
            receipts[name, tu] = proven
    return receipts


def inline_proof(dso, training, release, wanted):
    return {key: {
        "schema": "validator-inline-only-v1", "verdict": "VERIFIED_INLINE_ONLY",
        "dso": dso, "training_build_id": training["build_id"], "release_build_id": release["build_id"],
        "release_map_sha256": file_sha(release["map"]), "release_elf_sha256": file_sha(release["elf"]),
        "release_debug_sha256": file_sha(release["symbols"]),
        "linkage_name": key[0], "origin_tu": key[1], "instances": instances,
        "independent_definition": "NO_EXACT_EXECUTABLE_SYMBOL_OR_MAP_BOUND_ET_REL_RANK",
    } for key, instances in verified_inline_instances(release, wanted).items()}
