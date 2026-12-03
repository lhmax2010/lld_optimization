"""Extended analyses opt in via the manifest. They do not infer identity from names."""

import re
from collections import Counter, defaultdict

from capabilities import last_option, stated_path_matches
from cgprofile import graph_report
from elf import ELF
from layout import combine_ranges, pair_counts


def required_names(config, paths, read_json):
    names = {row["target"] for row in config.get("lineage", [])}
    if config.get("phase0"):
        phase = read_json(paths[config["phase0"]["receipt"]])
        for row in phase["entries"]:
            names.add(row["source"])
            if "event_role" in row:
                events = read_json(paths[row["event_role"]])["events"]
                index = row["event_index"]
                if not isinstance(index, int) or not 0 <= index < len(events):
                    raise ValueError("Invalid Phase 0 identity event index")
                names.add(events[index]["target"])
    return names


def recorded_event(paths, hashes, role, index, read_json):
    receipt = read_json(paths[role])
    if receipt.get("elf_sha256") != hashes["elf"] or receipt.get("map_sha256") != hashes.get("map"):
        raise ValueError("Transform event receipt is not bound to the final ELF/map")
    if not isinstance(index, int) or not 0 <= index < len(receipt["events"]):
        raise ValueError("Invalid transform event index")
    event = receipt["events"][index]
    if not event.get("reference") or event["reference_role"] not in paths:
        raise ValueError("Transform event requires evidence role and reference")
    return event


def promotion(row, paths, argv, cwd, target, sections):
    if row["module_role"] not in paths or row["ir_role"] not in paths or not argv:
        return False
    original = paths[row["module_role"]]
    with original.open("rb") as stream:
        if stream.read(4) not in (b"BC\xc0\xde", b"\xde\xc0\x17\x0b"):
            return False
    if not any(arg and not arg.startswith("-") and stated_path_matches(arg, original, cwd) for arg in argv):
        return False
    ir = paths[row["ir_role"]].read_text()
    source = re.escape(row["source"])
    if not re.search(r"(?m)^define\s+(?:internal|private)\b[^\n]*?@" + source + r"\(", ir):
        return False
    hashes = re.findall(r'(?m)^\^\d+ = module: \(path: "([^"]+)", hash: \((\d+), (\d+), \d+, \d+, \d+\)\)', ir)
    matched = [(int(high), int(low)) for path, high, low in hashes
               if stated_path_matches(path, original, cwd)]
    if len(matched) != 1 or any(not 0 <= n < 1 << 32 for n in matched[0]):
        return False
    high, low = matched[0]
    map_row = target["map_row"]
    return (row["target"] == f"{row['source']}.llvm.{(high << 32) | low}"
            and map_row in sections and sections[map_row].input == row["backend_label"])


def lineage_rows(rows, paths, hashes, argv, cwd, by_name, sections, read_json):
    results = []
    for row in rows:
        source, name = row["source"], row["target"]
        candidates = [c for c in by_name.get(name, []) if c["defined"]]
        target = candidates[0] if len(candidates) == 1 else None
        if target and "target_address" in row and target["address"] != row["target_address"]:
            target = None
        verified = False
        kind = row["kind"]
        if kind == "PROMOTION":
            verified = bool(target and promotion(row, paths, argv, cwd, target, sections))
            evidence = [row["module_role"], row["ir_role"], "map"]
        elif kind in {"CLONE", "INTERNALIZED", "OUTLINED_HELPER", "SPLIT_FRAGMENT"}:
            role, index = row["event_role"], row["event_index"]
            event = recorded_event(paths, hashes, role, index, read_json)
            verified = bool(target and event["kind"] == kind and event["source"] == source
                            and event["target"] == name and event["target_address"] == target["address"]
                            and event.get("map_row") is not None and event["map_row"] == target["map_row"])
            if "source_image" in event:
                verified = verified and event["source_image"] in paths
            evidence = [role, event["reference_role"]]
        else:
            raise ValueError(f"Unsupported identity event kind: {kind}")
        results.append({"source": source, "target": name, "kind": kind,
                        "status": "VERIFIED" if verified else "UNKNOWN",
                        "evidence": "DERIVED" if verified else "UNKNOWN",
                        "refs": evidence, "target_address": target["address"] if target else None,
                        "target_map_row": target["map_row"] if target else None})
    return results


def removed_symbols(config, paths, labels):
    by_name = defaultdict(list)
    for item in config:
        elf = ELF(paths[item["role"]])
        if elf.type != 1:
            raise ValueError("Section discard classification requires an original ET_REL object")
        name_counts = Counter(s.name for s in elf.sections)
        for symbol in elf.symbols() or []:
            if not 0 < symbol.section < len(elf.sections):
                continue
            section = elf.sections[symbol.section]
            label = f"{item['linker_label']}:({section.name})"
            if label in labels and name_counts[section.name] == 1:
                by_name[symbol.name].append({"input_role": item["role"], "section_index": symbol.section,
                                             "diagnostic_label": label, "evidence": "DERIVED"})
    return by_name


def classify_entries(entries, paths, hashes, link_text, folds, lineage, cfg, read_json):
    removed = {line.split("removing unused section ", 1)[1]
               for line in link_text.splitlines() if "removing unused section " in line}
    gc = removed_symbols(cfg.get("gc_inputs", []), paths, removed)
    labels = {label for members in folds.values() for label in members}
    folded = removed_symbols(cfg.get("icf_inputs", []), paths, labels)
    observations = defaultdict(list)
    for row in lineage:
        observations[row["source"]].append(row)
    reasons = defaultdict(list)
    for row in cfg.get("retention_events", []):
        event = recorded_event(paths, hashes, row["event_role"], row["event_index"], read_json)
        if event["kind"] not in {"FULLY_INLINED", "COMDAT_DISCARDED", "NOT_EXTRACTED",
                                 "SCRIPT_DISCARDED"}:
            raise ValueError("Unsupported retention event")
        if event["source"] != row["source"] or event.get("source_input_role") not in paths:
            raise ValueError("Retention event source mismatch")
        reasons[row["source"]].append({"status": event["kind"], "evidence": "DIRECT",
                                       "refs": [row["event_role"], event["reference_role"]]})
    # Final dynsym imports are a final-ELF observation, independent of the original lookup.
    wanted = {entry["name"] for entry in entries if not any(c["defined"] for c in entry["candidates"])}
    final_elf = ELF(paths["elf"])
    imports = {sym.name for sym in final_elf.symbols(dynamic=True, wanted=wanted) or [] if sym.section == 0}
    counts = Counter()
    for entry in entries:
        name = entry["name"]
        definitions = [c for c in entry["candidates"] if c["defined"]]
        statuses = []
        if entry["match"] == "CONFLICT":
            statuses.append({"status": "UNKNOWN", "evidence": "UNKNOWN"})
        elif definitions:
            if all(symbol["section"] == -0xFFF1 for symbol in definitions):
                statuses.append({"status": "ABSOLUTE", "evidence": "DIRECT"})
            else:
                statuses.append({"status": "LIVE_LOCAL" if all(s["binding"] == 0 for s in definitions)
                                 else "LIVE", "evidence": "DIRECT"})
            for candidate in definitions:
                if candidate["map_row"] in folds:
                    matching = [item for item in folded[name]
                                if item["diagnostic_label"] in folds[candidate["map_row"]]]
                    if matching:
                        statuses.append({"status": "ICF_ALIAS", "evidence": "DERIVED",
                                         "map_row": candidate["map_row"], "matches": matching})
                    else:
                        statuses.append({"status": "ICF_REPRESENTATIVE_SECTION", "evidence": "DIRECT",
                                         "map_row": candidate["map_row"]})
        elif name in imports:
            statuses.append({"status": "FINAL_DYNSYM_UNDEFINED", "evidence": "DIRECT"})
        else:
            statuses.extend(reasons[name])
            if gc[name]:
                statuses.append({"status": "GC_DISCARDED_INPUT", "evidence": "DERIVED", "matches": gc[name]})
        if not statuses:
            statuses.append({"status": "UNKNOWN", "evidence": "UNKNOWN"})
        entry["extended"] = {"retention": statuses, "identity": observations[name]}
        for label in {s["status"] for s in statuses}:
            counts[label] += 1
    return dict(sorted(counts.items()))


def coverage(config, paths, hashes, elf, by_name, ordered_rows, read_json):
    if not config:
        return {"evidence": "UNKNOWN", "reason": "no Phase 0 receipt"}
    receipt = read_json(paths[config["receipt"]])
    ref_role = receipt["reference_elf"]
    if receipt.get("reference_sha256") != hashes[ref_role] or receipt.get("elf_sha256") != hashes["elf"]:
        raise ValueError("Phase 0 receipt does not bind the training and consumption ELF")
    reference = ELF(paths[ref_role])
    symbols_elf = reference
    debug_role = receipt.get("reference_debug")
    if debug_role:
        symbols_elf = ELF(paths[debug_role])
        reference.verify_debug(symbols_elf)
    wanted = {r["source"] for r in receipt["entries"]}
    reference_symbols = defaultdict(list)
    for symbol in symbols_elf.symbols(wanted=wanted) or []:
        reference_symbols[symbol.name].append(symbol)
    same_build = hashes[ref_role] == hashes["elf"]
    known, covered, details = [], [], []
    unknown_ranges = unknown_mappings = 0
    for record in receipt["entries"]:
        name, address = record["source"], record["address"]
        matching = [s for s in reference_symbols[name] if symbols_elf.code_address(s) == address]
        ranges = {symbols_elf.code_range(s, reference) for s in matching}
        training = next(iter(ranges)) if len(ranges) == 1 else None
        state = "UNKNOWN_REFERENCE_RANGE"
        if training is None:
            unknown_ranges += 1
        else:
            known.append(training)
            targets = []
            if same_build:
                targets = [c for c in by_name.get(name, []) if c["defined"] and c["address"] == address]
            elif record.get("event_role"):
                event = recorded_event(paths, hashes, record["event_role"], record["event_index"], read_json)
                if (event["kind"] == "PHASE_IDENTITY" and event["source"] == name
                        and event["source_address"] == address and event["source_image"] == ref_role):
                    targets = [c for c in by_name.get(event["target"], []) if c["defined"]
                               and c["address"] == event["target_address"] and c["map_row"] == event["map_row"]]
            if len(targets) == 1 and targets[0]["map_row"] is not None:
                if targets[0]["map_row"] in ordered_rows:
                    covered.append(training)
                    state = "COVERED"
                else:
                    state = "UNKNOWN_ORDERING"
            else:
                state = "UNKNOWN_MAPPING"
            unknown_mappings += state != "COVERED"
        details.append({"name": name, "address": address, "range": training, "status": state})
    denominator = sum(b-a for a, b in combine_ranges(known))
    numerator = sum(b-a for a, b in combine_ranges(covered))
    complete = bool(receipt.get("complete")) and not unknown_ranges and denominator > 0
    return {"evidence": ("DERIVED" if complete and not unknown_mappings else "PARTIAL" if known else "UNKNOWN"),
            "complete_reference": complete, "known_reference_bytes": denominator,
            "reference_bytes": denominator if complete else None, "covered_reference_bytes": numerator,
            "coverage_lower_bound": numerator / denominator if complete else None,
            "unknown_ranges": unknown_ranges, "not_confirmed_covered": unknown_mappings,
            "entries": details}


def bp_checks(capability, argv):
    result = {"condition": "UNKNOWN", "evidence": "UNKNOWN"}
    if not capability["argv_complete"] or not capability["semantics"]:
        return result
    startup = last_option(argv, "--bp-startup-sort")
    compression = last_option(argv, "--bp-compression-sort")
    profile = last_option(argv, "--irpgo-profile")
    errors = []
    if startup not in (None, "none", "function") or compression not in (None, "none", "function", "data", "both"):
        errors.append("invalid_bp_mode")
    if startup == "function" and not profile:
        errors.append("startup_requires_irpgo")
    startup_compression = [a for a in argv if a in {
        "--bp-compression-sort-startup-functions", "--no-bp-compression-sort-startup-functions"}]
    if startup_compression and not startup_compression[-1].startswith("--no-") and not profile:
        errors.append("startup_compression_requires_irpgo")
    explicit = last_option(argv, "--call-graph-ordering-file")
    if explicit is not None and (startup == "function" or compression not in (None, "none")):
        errors.append("bp_conflicts_with_explicit_graph")
    if explicit is not None and last_option(argv, "--symbol-ordering-file") is not None:
        errors.append("orderfile_conflicts_with_explicit_graph")
    result.update(condition="INVALID_CONFIGURATION" if errors else "CONFIGURATION_ONLY",
                  evidence="DERIVED", diagnostics=errors,
                  first_layout_branch="BP" if startup == "function" or compression in ("function", "data", "both") else "NON_BP",
                  orderfile_overrides_base_rank=True, membership="UNKNOWN")
    return result


def arm_insert_index(total_bytes, unordered_sizes, ranked_count, executable, j1j2):
    spacing = 0xFD0000 if j1j2 else 0x3F8B00
    if not executable or not ranked_count or total_bytes < spacing:
        return 0
    midpoint = sum(unordered_sizes) // 2
    running = 0
    for index, size in enumerate(unordered_sizes):
        running += size
        if running > midpoint:
            return index
    return len(unordered_sizes)


def arm_direct_branch(reloc, site, destination_with_state, addend, j1j2, has_blx):
    """Interpret direct STT_FUNC branch inputs under the locked LLD ARM rules."""
    arm_jump = {"R_ARM_PC24", "R_ARM_PLT32", "R_ARM_JUMP24"}
    thumb_jump = {"R_ARM_THM_JUMP19", "R_ARM_THM_JUMP24"}
    if reloc not in arm_jump | thumb_jump | {"R_ARM_CALL", "R_ARM_THM_CALL"}:
        return {"evidence": "UNKNOWN"}
    thumb = bool(destination_with_state & 1)
    target = destination_with_state + addend
    if target & 1:
        target &= ~1
    else:
        site &= ~3
    distance = ((target - site + (1 << 31)) & 0xFFFFFFFF) - (1 << 31)
    width = (26 if reloc in arm_jump | {"R_ARM_CALL"} else
             21 if reloc == "R_ARM_THM_JUMP19" else 25 if j1j2 else 23)
    return {"evidence": "DERIVED", "range_constraint": not (-(1 << (width-1)) <= distance < 1 << (width-1)),
            "interworking_constraint": ((reloc in arm_jump and thumb) or
                (reloc in thumb_jump and not thumb) or
                (reloc == "R_ARM_CALL" and not has_blx and thumb) or
                (reloc == "R_ARM_THM_CALL" and not has_blx and not thumb))}


def arm_layout(elf, table_elf, config, paths, hashes, read_json):
    if elf.machine != 40 or elf.type not in (2, 3):
        return {"status": "NOT_APPLICABLE"}
    names = elf.sections
    observed = {name: sum(s.size for s in names if s.name == name) for name in (".text", ".ARM.exidx")
                if any(s.name == name for s in names)}
    candidates = [s for s in table_elf.symbols() or []
                  if re.match(r"^__.*(?:Thunk|Veneer)_", s.name) and table_elf.code_range(s, elf)]
    result = {"status": "PARTIAL", "section_bytes": observed,
            "candidate_thunk_ranges": [{"name": s.name, "address": table_elf.code_address(s), "size": s.size,
                                         "reason": "UNKNOWN"} for s in candidates],
            "candidate_evidence": "DERIVED_NAME_AND_RANGE", "confirmed_thunk_count": None,
            "confirmed_thunk_bytes": None, "legal_ordered_midpoint": "UNKNOWN",
            "missing": "actual pre-placement ISD sizes and caller/target relocations with ARM/Thumb state"}
    if config:
        receipt = read_json(paths[config["receipt"]])
        if receipt.get("elf_sha256") != hashes["elf"]:
            raise ValueError("ARM layout receipt does not bind the final ELF")
        result["modeled_constraints"] = []
        for item in receipt["cases"]:
            if item["reference_role"] not in paths or not item["reference"]:
                raise ValueError("ARM constraints require an evidence reference")
            kind = item["kind"]
            if kind == "ISD_INSERTION":
                sizes, total = item["unordered_sizes"], item["total_bytes"]
                if min(sizes, default=0) < 0 or total < sum(sizes) or item["ranked_count"] < 0:
                    raise ValueError("Invalid ARM ISD size receipt")
                model = {"expected_insert_index": arm_insert_index(
                    total, sizes, item["ranked_count"], item["executable"], item["j1j2"])}
            elif kind == "DIRECT_STT_FUNC_BRANCH":
                model = arm_direct_branch(item["relocation"], item["site"], item["destination_with_state"],
                                          item["addend"], item["j1j2"], item["has_blx"])
            else:
                raise ValueError("Unsupported ARM layout case")
            result["modeled_constraints"].append({"id": item["id"], "kind": kind,
                "reference": item["reference"], "evidence": "DERIVED", **model})
    return result


def analysis(config, entries, by_name, sections, folds, domains, elf, table_elf, paths, hashes,
             capability, argv, cwd, link_text, ranked, read_json):
    lineage = lineage_rows(config.get("lineage", []), paths, hashes, argv, cwd,
                           by_name, sections, read_json)
    counts = classify_entries(entries, paths, hashes, link_text, folds, lineage, config, read_json)
    ordered_rows = {c["map_row"] for e in entries if e["layout"] == "ORDERABLE_CODE" for c in e["candidates"]
                    if c["defined"] and c["map_row"] in ranked}
    groups = defaultdict(list)
    for row in ranked:
        if row in domains:
            groups[sections[row].output_row, domains[row][0]].append(row)
    inverted = {row for members in groups.values()
                if pair_counts([(ranked[row], sections[row].address) for row in members])["inversions"]
                for row in members}
    ranges = combine_ranges((sections[row].address, sections[row].address + sections[row].size)
                            for row in ordered_rows)
    return {
        "version": "v0b", "scope": config.get("scope", "UNSPECIFIED"), "retention_counts": counts, "identity": lineage,
        "phase0": coverage(config.get("phase0"), paths, hashes, elf, by_name,
                           ordered_rows - inverted, read_json),
        "known_ranked_code_section_bytes": (sum(b-a for a, b in ranges) if ordered_rows else None),
        "cgprofile": [graph_report(g, paths, hashes, sections, folds, domains, ranked, read_json, capability)
                      for g in config.get("cgprofile", [])],
        "bp_configuration": bp_checks(capability, argv),
        "arm_layout": arm_layout(elf, table_elf, config.get("arm_layout"), paths, hashes, read_json),
    }
