"""Bind shared identities using the existing positive ET_REL/Map/ELF proof."""
import sys

from shared import DSOS, WORKFLOW, require

sys.path.insert(0, str(WORKFLOW/"llvm"))
from release import ELF, rank_evidence
from layout import parse_map


def catalog(provider, names):
    binary = ELF(provider["elf"])
    symbols = ELF(provider["symbols"]) if provider["symbols"] else binary
    try:
        require(binary.build_id == symbols.build_id == provider["build_id"] and binary.type == 3,
                "provider DSO or symbol-table Build ID mismatch")
        binary_text, symbol_text = ([(s.address, s.size) for s in image.sections if s.name == ".text"]
                                    for image in (binary, symbols))
        require(len(binary_text) == 1 and binary_text == symbol_text, "ELF/symbol .text mismatch")
        objects = {label: (path, digest) for label, (path, digest, _) in provider["objects"].items()}
        rows = [row for row in parse_map(provider["map"].read_text()).values() if row.output == ".text" and row.size]
        require(len(rows) == len({row.input for row in rows}), "ambiguous Map input labels")
        for path, _ in objects.values():
            obj = ELF(path)
            try:
                require(obj.type == 1 and obj.machine == binary.machine, "ET_REL target ABI mismatch")
            finally:
                obj.data.close()
        evidence = rank_evidence(objects, symbols, rows, names)
        placement = {row.input: row for row in rows}
        return {name: [{"name": name, "section": label, "section_offset": offset,
                        "address": placement[label].address + offset, "size": size,
                        "tu": provider["objects"][label.rsplit(":(", 1)[0]][2],
                        "kind": "EXACT_ET_REL_ELF_MAP"} for label, offset, size in matches]
                for name, matches in evidence.items()}
    finally:
        if symbols is not binary:
            symbols.data.close()
        binary.data.close()


def source_names(event):
    if "profile_identity" in event:
        return [event["profile_identity"].rsplit(";", 1)[-1]]
    return sorted({alias for extent in event["candidates"] for alias in extent["aliases"]})


def event_identity(event, train, release, profile_tus, inline):
    names = source_names(event)
    anomaly = sorted({name for name in names if name.startswith("llvm.")})
    result = {"status": "UNKNOWN", "training_candidates": [], "release_candidates": [],
              "inline_instances": [], "llvm_endpoints": anomaly, "selected": None}
    if anomaly:
        return {**result, "status": "LLVM_ENDPOINT_DIAGNOSTIC"}
    native = "profile_identity" in event
    if not native and event["address_status"] != "EXACT_EXTENT":
        return {**result, "status": event["address_status"]}
    declared = None
    if native:
        prefix, sep, _ = event["profile_identity"].partition(";")
        if sep:
            declared = profile_tus.get(prefix)
            if declared is None:
                return {**result, "status": "UNKNOWN_PROFILE_TU"}
    for name in names:
        targets = train.get(name, [])
        if not native:
            extent = event["candidates"][0]
            targets = [row for row in targets if (row["address"], row["size"]) == (extent["entry_va"], extent["size"])]
        if declared is not None:
            targets = [row for row in targets if row["tu"] == declared]
        result["training_candidates"].extend(targets)
        for origin in targets:
            result["release_candidates"].extend(
                row for row in release.get(name, []) if row["tu"] == origin["tu"])
            if (name, origin["tu"]) in inline:
                result["inline_instances"].append(inline[name, origin["tu"]])
        if native and not targets:
            # Temporal can observe a before-inlining identity with no sized training ELF definition.
            proof = inline.get((name, declared))
            if proof and proof["profile_identity"] == event["profile_identity"]:
                result["inline_instances"].append(proof)
    # Multiple spellings are equivalent only after direct binding to the same Release section/range/TU.
    targets = result["release_candidates"]
    extents = {(row["section"], row["section_offset"], row["size"], row["tu"]) for row in targets}
    origins = {(row["section"], row["section_offset"], row["size"], row["tu"]) for row in result["training_candidates"]}
    if result["inline_instances"] and targets:
        result["status"] = "AMBIGUOUS_INLINE_AND_OUT_OF_LINE"
    elif len(extents) > 1 or len(origins) > 1:
        result["status"] = "AMBIGUOUS_IDENTITY"
    elif len(extents) == len(origins) == 1:
        result["selected"] = min(targets, key=lambda row: row["name"])["name"]
        result["status"] = "ALIAS_EXTENT_PROVEN" if len({row["name"] for row in targets}) > 1 else "EXACT_TU_BINDING"
    elif len(result["inline_instances"]) == 1 and (len(origins) == 1 or native and declared):
        result["status"] = "VERIFIED_INLINE_ONLY"
    elif not origins:
        result["status"] = "UNKNOWN_TRAINING_DEFINITION"
    else:
        result["status"] = "UNKNOWN_RELEASE_DEFINITION_OR_TU"
    return result


def bind(traces, training, release, profile_tus, inline):
    pending = {dso: set() for dso in DSOS}
    for dso in DSOS:
        identities = []
        for provider in (training[dso], release[dso]):
            elf = ELF(provider["elf"])
            try:
                identities.append((elf.machine, elf.is_64, elf.endian))
            finally:
                elf.data.close()
        require(identities[0] == identities[1], f"{dso}: actual training and Release ELF target differs")
    for trace in traces:
        pending[trace["dso"]].update(name for event in trace["events"] for name in source_names(event))
    training_evidence = {dso: catalog(training[dso], names) for dso, names in pending.items()}
    release_evidence = {dso: catalog(release[dso], names) for dso, names in pending.items()}
    for trace in traces:
        dso = trace["dso"]
        for event in trace["events"]:
            event["identity"] = event_identity(event, training_evidence[dso], release_evidence[dso],
                                               profile_tus.get(dso, {}), inline.get(dso, {}))
    return traces
