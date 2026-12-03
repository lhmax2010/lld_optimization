"""Audit LLVM CGProfile input records and bounded, evidence-backed link graphs."""

from collections import Counter, defaultdict
from pathlib import Path

from elf import ELF

CG_PROFILE = 0x6FFF4C09
CREL = 0x40000014
UINT64_MASK = (1 << 64) - 1


class UnsupportedProfile(ValueError):
    pass


def crel_rows(data, address_bits):
    """Decode LLVM 22.1.8's experimental CREL record format."""
    cursor = 0

    def byte():
        nonlocal cursor
        if cursor == len(data):
            raise ValueError("Truncated CREL")
        value = data[cursor]
        cursor += 1
        return value

    def leb(signed=False):
        value = 0
        for shift in range(0, 70, 7):
            part = byte()
            value |= (part & 127) << shift
            if not part & 128:
                if signed and part & 64:
                    value -= 1 << (shift + 7)
                if not (-(1 << 63) <= value < (1 << 63) if signed else 0 <= value <= UINT64_MASK):
                    raise ValueError("CREL LEB128 overflow")
                return value
        raise ValueError("CREL LEB128 overflow")

    header = leb()
    count, flags, shift = header // 8, 3 if header & 4 else 2, header & 3
    if count > len(data) - cursor:
        raise ValueError("CREL count exceeds section bytes")
    offset = symbol = kind = 0
    mask = (1 << address_bits) - 1
    for _ in range(count):
        part = byte()
        delta = (part & 127) >> flags
        if part & 128:
            delta += leb() << (7 - flags)
        offset = (offset + delta) & mask
        if part & 1:
            symbol = (symbol + leb(True)) & 0xFFFFFFFF
        if part & 2:
            kind = (kind + leb(True)) & 0xFFFFFFFF
        if part & 4 and header & 4:
            leb(True)  # Explicit addend is not a graph endpoint.
        yield (offset << shift) & mask, symbol, kind
    if cursor != len(data):
        raise ValueError("Trailing bytes in CREL")


def relocation_rows(elf, section):
    if section.kind == CREL:
        return list(crel_rows(elf.slice(section.offset, section.size), 64 if elf.is_64 else 32))
    if elf.machine == 8 and elf.is_64 and elf.endian == "<":
        raise UnsupportedProfile("MIPS64EL relocation packing is outside this reader")
    size = (16 if elf.is_64 else 8) + ((8 if elf.is_64 else 4) if section.kind == 4 else 0)
    if section.entry_size != size or section.size % size:
        raise ValueError("Invalid ELF relocation section size")
    fmt = "QQ" if elf.is_64 else "II"
    shift = 32 if elf.is_64 else 8
    elf.slice(section.offset, section.size)
    result = []
    for offset in range(section.offset, section.offset + section.size, size):
        va, info = elf.unpack(fmt, offset)
        result.append((va, info >> shift, info & ((1 << shift) - 1)))
    return result


def endpoint(elf, symbol, index):
    section = symbol.section
    in_section = 0 < section < len(elf.sections)
    return {
        "index": index, "name": symbol.name, "section_index": section,
        "input_section": elf.sections[section].name if in_section else None,
        "input_executable": bool(in_section and elf.sections[section].flags & 4),
        "input_status": "DEFINED_IN_OBJECT" if in_section else "UND" if section == 0 else "SPECIAL",
    }


def object_profile(path):
    with path.open("rb") as stream:
        magic = stream.read(4)
    if magic in (b"BC\xc0\xde", b"\xde\xc0\x17\x0b"):
        return {"status": "BITCODE_BACKEND_REQUIRED", "records": [],
                "evidence": "UNKNOWN", "detail": "native ThinLTO backend object was not supplied"}
    try:
        elf = ELF(path)
        if elf.type != 1:
            raise UnsupportedProfile("CGProfile input must be ET_REL")
        profiles = [(i, s) for i, s in enumerate(elf.sections) if s.kind == CG_PROFILE]
        if not profiles:
            return {"status": "NO_SECTION", "records": [], "evidence": "DIRECT"}
        if len(profiles) != 1:
            raise ValueError("Multiple CGProfile sections")
        index, profile = profiles[0]
        if profile.size % 8:
            raise ValueError("CGProfile weight array is not a multiple of 8")
        elf.slice(profile.offset, profile.size)
        relocs = [section for section in elf.sections
                  if section.info == index and section.kind in (4, 9, CREL)]
        if len(relocs) != 1:
            raise ValueError("CGProfile requires one associated relocation section")
        reloc = relocs[0]
        rows = relocation_rows(elf, reloc)
        count = profile.size // 8
        if len(rows) != 2 * count:
            raise ValueError("CGProfile relocation count differs from twice the weight count")
        table = elf.indexed_symbols(reloc.link)
        records = []
        for i in range(count):
            (from_offset, from_index, from_type), (to_offset, to_index, to_type) = rows[2*i:2*i+2]
            if from_index not in table or to_index not in table:
                raise ValueError("CGProfile endpoint symbol index is out of range")
            if from_offset != 8*i or to_offset != 8*i:
                raise ValueError("CGProfile endpoint offsets differ from the producer record offset")
            records.append({
                "index": i, "weight": elf.unpack("Q", profile.offset + 8*i)[0],
                "from": endpoint(elf, table[from_index], from_index),
                "to": endpoint(elf, table[to_index], to_index),
                "relocation_types": [from_type, to_type],
            })
        return {"status": "VALID", "records": records, "relocations": len(rows),
                "encoding": {4: "RELA", 9: "REL", CREL: "CREL"}[reloc.kind], "evidence": "DIRECT"}
    except UnsupportedProfile as error:
        return {"status": "UNSUPPORTED", "records": [], "evidence": "UNKNOWN", "detail": str(error)}
    except ValueError as error:
        return {"status": "INVALID", "records": [], "evidence": "DIRECT", "detail": str(error)}


def final_dynsym(path, records):
    if path is None:
        return {}
    elf = ELF(path)
    if elf.type not in (2, 3):
        raise ValueError("CGProfile final dynsym input must be a final ELF")
    names = {endpoint["name"] for record in records for endpoint in (record["from"], record["to"])}
    table = elf.symbols(dynamic=True, wanted=names)
    result = defaultdict(set)
    for symbol in table or []:
        result[symbol.name].add("DEFINED" if symbol.section else "UND")
    return {name: ("ABSENT" if table is not None and not result[name] else
                   "+".join(sorted(result[name])) or "UNKNOWN") for name in names}


def resolved_nodes(receipt, role_nodes, sections, folds, paths, hashes):
    if not receipt:
        return {}
    if not sections or receipt.get("map_sha256") != hashes.get("map"):
        raise ValueError("Graph resolution requires a hash-matched final map")
    result = {}
    for row in receipt["nodes"]:
        key = row["object"], row["symbol_index"]
        if key not in role_nodes or key in result or row["reference_role"] not in paths or not row["reference"]:
            raise ValueError("Invalid graph endpoint evidence")
        state = row["state"]
        if state == "LIVE":
            canonical = row["map_row"]
            if canonical not in sections:
                raise ValueError("Graph row is absent from final map")
            if "folded_input" in row and row["folded_input"] not in folds.get(canonical, []):
                raise ValueError("Canonical graph row requires ICF fold evidence")
        elif state not in ("GC_DISCARDED", "SHARED_IMPORT", "UNDEFINED", "ABSOLUTE", "NOT_EXTRACTED",
                           "COMDAT_DISCARDED", "UNKNOWN"):
            raise ValueError("Invalid graph endpoint state")
        result[key] = row
    return result


def section_graph(records, nodes, sections, isds, ranked_rows):
    pairs, endpoints, missing = defaultdict(int), Counter(), 0
    live_records = live_weight = 0
    for role, record in records:
        resolved = [nodes.get((role, record[end]["index"])) for end in ("from", "to")]
        for end in resolved:
            endpoints[end["state"] if end else "UNKNOWN"] += 1
        if any(not row or row["state"] == "UNKNOWN" for row in resolved):
            missing += 1
        if all(row and row["state"] == "LIVE" for row in resolved):
            key = tuple(row["map_row"] for row in resolved)
            pairs[key] = (pairs[key] + record["weight"]) & UINT64_MASK
            live_records += 1
            live_weight += record["weight"]
    dispositions, disposition_weights = Counter(), Counter()
    filtered = []
    for (left, right), weight in sorted(pairs.items()):
        row1, row2 = sections[left], sections[right]
        if row1.output_row != row2.output_row:
            status = "CROSS_OUTPUT"
        elif not weight:
            status = "ZERO_WEIGHT"
        elif left == right:
            status = "SELF_EDGE"
        elif left not in isds or right not in isds:
            status = "CDSORT_ISD_UNKNOWN"
        elif isds[left][0] != isds[right][0]:
            status = "CDSORT_CROSS_ISD"
        else:
            status = "CDSORT_SAME_ISD"
        dispositions[status] += 1
        disposition_weights[status] += weight
        filtered.append({"from_map_row": left, "to_map_row": right, "weight": weight, "status": status,
                         "known_explicit_ranked_endpoints": int(left in ranked_rows) + int(right in ranked_rows)})
    return {"resolution": "PARTIAL" if nodes and missing else
                          "EVIDENCED" if nodes else "UNKNOWN",
            "unresolved_records": missing, "endpoint_states": dict(sorted(endpoints.items())),
            "resolved_live_records": live_records if nodes else None,
            "resolved_live_weight_before_merge": live_weight if nodes else None,
            "live_canonical_pairs": len(pairs) if nodes else None, "pair_classes": dict(sorted(dispositions.items())),
            "pair_weight_by_class": dict(sorted(disposition_weights.items())),
            "pairs": filtered, "actual_cdsort_ranked_sections": None,
            "effect": "UNKNOWN", "evidence": "DERIVED" if nodes else "UNKNOWN"}


def graph_report(config, paths, hashes, sections, folds, isds, ranked, read_json, linked_capability):
    target_id = config["id"]
    roles = config["objects"]
    if not roles or len(roles) != len(set(roles)):
        raise ValueError("Graph dataset requires unique object roles")
    objects, combined = [], []
    for role in roles:
        object_data = object_profile(paths[role])
        records = object_data.pop("records")
        objects.append({"role": role, "path_name": Path(paths[role]).name,
                        "parsed_records": len(records), **object_data})
        combined.extend((role, r) for r in records)
    dynsym_role = config.get("final_elf")
    observed = final_dynsym(paths[dynsym_role] if dynsym_role else None, [r for _, r in combined])
    for role, record in combined:
        record["input_role"] = role
        for end in ("from", "to"):
            record[end]["final_dynsym_evidence"] = observed.get(record[end]["name"], "UNKNOWN")
    counts = Counter(obj["status"] for obj in objects)
    cfg = {key: linked_capability["features"][key]["configuration"]["value"]
           for key in ("cdsort", "bp_startup", "bp_compression")}
    resolution_role = config.get("resolution")
    nodes = {}
    if resolution_role:
        if (dynsym_role != "elf" or not linked_capability["argv_complete"]
                or not linked_capability["semantics"]):
            raise ValueError("Graph resolution requires the analyzed ELF, argv, and locked linker semantics")
        receipt = read_json(paths[resolution_role])
        if (receipt.get("elf_sha256") != hashes["elf"] or receipt.get("argv_sha256") != hashes["argv"]
                or receipt.get("objects") != {role: hashes[role] for role in roles}):
            raise ValueError("Graph resolution hashes do not match ELF/argv/object inputs")
        candidates = {(role, r[end]["index"]) for role, r in combined for end in ("from", "to")}
        nodes = resolved_nodes(receipt, candidates, sections, folds, paths, hashes)
    scope = section_graph(combined, nodes, sections, isds, ranked)
    incomplete = any(s not in ("VALID", "NO_SECTION") for s in counts)
    if incomplete and scope["resolution"] == "EVIDENCED":
        scope["resolution"] = "PARTIAL"
    return {
        "id": target_id, "status": "INCOMPLETE" if incomplete
                                 else "INPUT_RECORDS" if combined else "NO_RECORDS_IN_PROVIDED_OBJECTS",
        "objects": objects, "record_count_known": len(combined),
        "weight_sum_known": sum(r["weight"] for _, r in combined),
        "nonpositive_records": sum(r["weight"] == 0 for _, r in combined),
        "distinct_executable_input_sections": sum(
            r["from"]["input_executable"] and r["to"]["input_executable"]
            and r["from"]["section_index"] != r["to"]["section_index"] for _, r in combined),
        "callee_final_dynsym_counts": dict(sorted(Counter(r["to"]["final_dynsym_evidence"] for _, r in combined).items())),
        "records": [r for _, r in combined], "link_configuration": cfg if dynsym_role == "elf" else None,
        "linked_graph": scope,
    }
