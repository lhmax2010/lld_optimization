#!/usr/bin/env python3
"""Validate an existing Orderfile link from a content-addressed manifest."""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from capabilities import evaluate, last_option, read_argv, stated_path_matches, uses_explicit_script
from elf import ELF
from layout import compliance, footprint, parse_icf, parse_map
import extended


def load_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_manifest(path):
    manifest = load_json(path)
    if (not isinstance(manifest, dict) or manifest.get("schema") != 1
            or not isinstance(manifest.get("link_id"), str) or not manifest["link_id"]):
        raise ValueError("Manifest schema 1 and link_id required")
    profile = manifest.get("linker_profile")
    if not isinstance(profile, dict) or not profile.get("id"):
        raise ValueError("Manifest linker_profile.id required")
    inputs = manifest.get("inputs")
    if not isinstance(inputs, dict) or not {"orderfile", "elf"} <= inputs.keys():
        raise ValueError("Manifest requires elf and orderfile inputs")
    if not isinstance(manifest.get("target", {}), dict):
        raise ValueError("Manifest target must be an object")
    paths, hashes = {}, {}
    for role, artifact in inputs.items():
        if not isinstance(artifact, dict) or not all(
                isinstance(artifact.get(field), str) and artifact[field] for field in ("path", "sha256")):
            raise ValueError(f"Manifest role {role} requires path and sha256")
        file = (path.parent / artifact["path"]).resolve()
        expected = artifact["sha256"].lower()
        if not re.fullmatch(r"[a-f0-9]{64}", expected) or sha256(file) != expected:
            raise ValueError(f"SHA256 mismatch for {role}: {file}")
        paths[role], hashes[role] = file, expected
    cwd = (path.parent / manifest["argv_cwd"]).resolve() if "argv_cwd" in manifest else None
    return manifest, paths, hashes, cwd


def parse_orderfile(raw):
    entries = {}
    stats = dict(raw_lines=0, blank=0, comment=0, duplicate=0)
    lines = raw.split(b"\n")
    if lines[-1] == b"":
        lines.pop()
    for line_number, line in enumerate(lines, 1):
        stats["raw_lines"] += 1
        # llvm::StringRef::trim uses these ASCII bytes. Do not strip inline '#'.
        name = line.strip(b" \t\n\v\f\r").decode("utf-8", "surrogateescape")
        if not name:
            stats["blank"] += 1
        elif name.startswith("#"):
            stats["comment"] += 1
        elif name in entries:
            entries[name]["duplicate_lines"].append(line_number)
            stats["duplicate"] += 1
        else:
            entries[name] = dict(name=name, line=line_number, rank=len(entries), duplicate_lines=[])
    return entries, stats


def get_symbol_table(elf, debug, wanted):
    if debug:
        # Detached debug ELF has matching section numbers only within itself.
        symbols = debug.symbols(wanted=wanted)
        if symbols is not None:
            return debug, symbols, "debuginfo .symtab"
    symbols = elf.symbols(wanted=wanted)
    if symbols is not None:
        return elf, symbols, "elf .symtab"
    symbols = elf.symbols(dynamic=True, wanted=wanted)
    if symbols is not None:
        return elf, symbols, "elf .dynsym"
    return elf, [], None


def collect_isds(paths, map_sections, capability, argv, elf, cwd):
    if elf.type == 1 or not capability["argv_complete"]:
        return {}
    if last_option(argv, "--relocatable") is not None or {"-r", "--relocatable"}.intersection(argv):
        return {}
    domains = {}
    if "layout_evidence" in paths:
        receipt = load_json(paths["layout_evidence"])
        if receipt.get("map_sha256") != sha256(paths["map"]):
            raise ValueError("ISD evidence is not bound to this map")
        for item in receipt.get("isds", []):
            row = item["map_row"]
            if row not in map_sections or row in domains or not item.get("reference"):
                raise ValueError("Invalid or duplicate explicit ISD row")
            domains[row] = (str(item["isd"]), "DIRECT", item["reference"])
        if domains:
            return domains
        # No -T is insufficient. LLD can also accept an implicit script as input.
        if (receipt.get("script_state") != "no_sections" or not receipt.get("reference")
                or not capability["semantics"] or uses_explicit_script(argv)):
            return {}
        recorded_inputs = receipt.get("positional_inputs", [])
        if not recorded_inputs:
            return {}
        checked_paths = {}
        for item in recorded_inputs:
            role, arg = item["role"], item["arg"]
            if role not in paths or arg not in argv or not stated_path_matches(arg, paths[role], cwd):
                raise ValueError("ISD receipt input does not match expanded argv and manifest")
            with paths[role].open("rb") as stream:
                if stream.read(4) not in (b"\x7fELF", b"BC\xc0\xde", b"\xde\xc0\x17\x0b"):
                    raise ValueError("ISD receipt requires inspected ELF or LLVM bitcode inputs")
            checked_paths[arg] = paths[role]
        # The reviewed receipt binds the complete positional set. Reject library
        # lookup or an unreviewed positional file even when the map looks simple.
        takes_value = {"-o", "-L", "-m", "-z", "-Map", "--Map", "--symbol-ordering-file",
                       "--call-graph-profile-sort", "--irpgo-profile", "--bp-startup-sort",
                       "--bp-compression-sort", "--print-symbol-order"}
        index = 0
        while index < len(argv):
            arg = argv[index]
            if arg in takes_value:
                index += 2
                continue
            if (arg.startswith(("-l", "--library", "--default-script", "--reproduce"))
                    or arg == "--" or (not arg.startswith("-") and arg not in checked_paths)):
                return {}
            index += 1
        for row, section in map_sections.items():
            domains[row] = ("orphan-default", "DERIVED", receipt["reference"])
    return domains


def get_diagnostics(paths):
    text = paths["link_log"].read_text(encoding="utf-8", errors="surrogateescape") if "link_log" in paths else ""
    by_name = defaultdict(list)
    for row, line in enumerate(text.splitlines(), 1):
        for label, pattern in (("LINKER_MISSING", "symbol ordering file: no such symbol: "),
                               ("LINKER_DUPLICATE", ": duplicate ordered symbol: ")):
            if pattern in line:
                by_name[line.split(pattern, 1)[1]].append({"kind": label, "line": row, "evidence": "DIRECT"})
    return text, by_name


def candidate(symbol, symbols_elf, mappings):
    address = symbols_elf.code_address(symbol)
    defined = symbol.section != 0
    indexed = 0 < symbol.section < len(symbols_elf.sections)
    output = symbols_elf.sections[symbol.section].name if indexed else None
    executable = bool(indexed and symbols_elf.sections[symbol.section].flags & 6 == 6)
    named_rows = mappings.get((symbol.name, symbol.value), [])
    if address != symbol.value:
        named_rows = named_rows + mappings.get((symbol.name, address), [])
    name_match = {item.row: item for item in named_rows
                  if item.output == output and item.address <= address < item.address + item.size}
    row = next(iter(name_match)) if len(name_match) == 1 and executable else None
    return {
        "value": symbol.value, "address": address, "size": symbol.size, "type": symbol.type,
        "binding": symbol.binding, "section": symbol.section, "output": output,
        "defined": defined, "executable": executable,
        "map_row": row, "map_evidence": "DIRECT" if row else "UNKNOWN",
        "evidence": "DIRECT",
    }


def analyze(manifest_path):
    manifest, paths, hashes, cwd = read_manifest(manifest_path)
    elf = ELF(paths["elf"])
    identity = manifest.get("target", {})
    if "build_id" in identity and identity["build_id"] != elf.build_id:
        raise ValueError("Expected ELF Build ID mismatch")
    if "machine" in identity and identity["machine"] != elf.machine:
        raise ValueError("Expected ELF machine mismatch")
    debug = ELF(paths["debuginfo"]) if "debuginfo" in paths else None
    debug_checks = elf.verify_debug(debug) if debug else []
    entries, counts = parse_orderfile(paths["orderfile"].read_bytes())
    if not entries:
        raise ValueError("Orderfile has no symbols")
    config = manifest.get("extended")
    if config is not None and not isinstance(config, dict):
        raise ValueError("Manifest extended must be an object")
    wanted = set(entries) | extended.required_names(config, paths, load_json) if config is not None else entries
    table_elf, table, source = get_symbol_table(elf, debug, wanted)
    argv = read_argv(paths.get("argv"), load_json)
    capability = evaluate(manifest["linker_profile"], paths, hashes, argv, cwd)
    bound = capability["orderfile_binding"] == "DIRECT"
    known_semantics = capability["semantics"] is not None
    sections = parse_map(paths["map"].read_text(encoding="utf-8", errors="surrogateescape")) if "map" in paths else {}
    if "map" in paths and capability["argv_complete"]:
        map_arg = last_option(argv, "-Map") or last_option(argv, "--Map")
        if map_arg and not stated_path_matches(map_arg, paths["map"], cwd):
            raise ValueError("Linker argv map path does not bind to manifest map")
    output_arg = last_option(argv, "-o") if capability["argv_complete"] else None
    output_binding = ("DIRECT" if output_arg and stated_path_matches(output_arg, paths["elf"], cwd)
                      else "UNKNOWN")
    if "layout_evidence" in paths and "map" not in paths:
        raise ValueError("Layout evidence requires a map")
    mappings = defaultdict(list)
    outputs = {(s.name, s.address, s.size) for s in elf.sections if s.flags & 6 == 6}
    for item in sections.values():
        if any(item.output == name and start <= item.address < item.address + item.size <= start + size
               for name, start, size in outputs) and not item.input.startswith("<internal>:"):
            for name, address, _ in item.symbols:
                mappings[name, address].append(item)
    # A map can map a final symbol and canonical input row without recovering ICF history.
    link_text, diagnostics = get_diagnostics(paths)
    folds = parse_icf(link_text, sections)
    domains = collect_isds(paths, sections, capability, argv, elf, cwd)
    table_by_name = defaultdict(list)
    for symbol in table:
        table_by_name[symbol.name].append(symbol)
    ranked, function_ranges = {}, []
    stats = Counter()
    for name, entry in entries.items():
        symbols = table_by_name.get(name, [])
        candidates = [candidate(s, table_elf, mappings) for s in symbols]
        definitions = [c for c in candidates if c["defined"]]
        status = ("EXACT_AMBIGUOUS" if len(definitions) > 1 else
                  "EXACT_UNIQUE" if definitions else "EXACT_UNDEFINED" if candidates else
                  "NOT_IN_FINAL_SYMTAB" if source and source.endswith(" .symtab") else "UNKNOWN")
        warnings = diagnostics.get(name, [])
        present = ("MISSING_DIAGNOSTIC" if any(w["kind"] == "LINKER_MISSING" for w in warnings)
                   else "UNKNOWN")
        if present == "MISSING_DIAGNOSTIC" and bound and definitions:
            status = "CONFLICT"
        entry.update(match=status, candidates=candidates, linker_lookup=present, diagnostics=warnings,
                     layout="UNKNOWN", survival="DEFINED_IN_FINAL_ELF" if definitions else "UNKNOWN",
                     layout_evidence="UNKNOWN", alias="UNKNOWN")
        stats[status] += 1
        if definitions:
            stats["M"] += 1
        if len(definitions) == 1:
            sym = next(s for s in symbols if s.section != 0)
            code = table_elf.code_range(sym, elf)
            # The executable file and debug copy share VA, but only the former has file bytes.
            if code:
                function_ranges.append(code)
        if not definitions or status == "CONFLICT":
            if present == "UNKNOWN" or status == "CONFLICT":
                stats["U"] += 1
            continue
        rows = [d["map_row"] for d in definitions if d["executable"] and d["map_row"] is not None
                and d["output"] not in {".init", ".fini"}]
        if rows and known_semantics and bound and elf.type != 1:
            for row in rows:
                ranked[row] = min(ranked.get(row, entry["rank"]), entry["rank"])
        if len(definitions) == 1 and rows and rows[0] in domains and known_semantics and bound:
            entry["layout"] = "ORDERABLE_CODE"
            entry["layout_evidence"] = "DERIVED"
            stats["O"] += 1
        elif not any(d["executable"] and elf.type != 1 and d["output"] not in {".init", ".fini"}
                     for d in definitions):
            entry["layout"] = "PRESENT_NOT_ORDERABLE"
            entry["layout_evidence"] = "DERIVED"
        else:
            stats["U"] += 1
        if len(definitions) == 1 and rows and rows[0] in folds:
            entry["icf_representative"] = {"map_row": rows[0], "removed_inputs": folds[rows[0]],
                                           "evidence": "DIRECT"}
    aliases = Counter((d["output"], d["address"]) for entry in entries.values()
                      for d in entry["candidates"] if d["defined"] and d["executable"])
    for entry in entries.values():
        if any(aliases[d["output"], d["address"]] > 1 for d in entry["candidates"]
               if d["defined"] and d["executable"]):
            entry["alias"] = "COLOCATED_ADDRESS"
    n = len(entries)
    summary = dict(counts, N=n, M=stats["M"], O=stats["O"], U=stats["U"],
                   raw_exact=stats["M"] / n, effective_lower_bound=stats["O"] / n,
                   effective_evidence=("UNKNOWN" if not stats["O"] and stats["U"] else "DERIVED"),
                   unresolved=stats["U"] / n,
                   matches={key: stats[key] for key in sorted(stats) if len(key) > 1})
    if not source or source == "elf .dynsym":
        summary["raw_exact_is_lower_bound"] = True
    placements = compliance(ranked, domains, sections)
    placements["unmapped_or_ambiguous_entries"] = sum(
        entry["layout"] == "UNKNOWN" and any(d["executable"] for d in entry["candidates"])
        for entry in entries.values())
    placements["source"] = "DERIVED"
    placements["ranked_sections"] = [{"map_row": row, "rank": rank, "output": sections[row].output,
                                      "input": sections[row].input, "address": sections[row].address}
                                     for row, rank in sorted(ranked.items())]
    if not bound or not known_semantics or not sections or not ranked:
        placements["status"] = "UNKNOWN" if elf.type != 1 else "NOT_APPLICABLE"
    elif placements["comparable"] and placements["unmapped_or_ambiguous_entries"]:
        placements["status"] = "PARTIAL"
    exact_footprint = footprint(elf, function_ranges)
    executable = footprint(elf, [(address, address + size) for address, _, size in elf.exec_segments])
    if elf.type == 1 or not elf.exec_segments:
        executable = {"evidence": "UNKNOWN", "reason": "no final executable PT_LOAD"}
        exact_footprint = executable
    elif not source:
        exact_footprint = {"evidence": "UNKNOWN", "reason": "no final symbol table"}
    else:
        exact_footprint["scope"] = "unique final exact function ranges with known nonzero size"
        exact_footprint["lower_bound"] = (
            source == "elf .dynsym" or any(e["match"] != "EXACT_UNIQUE" for e in entries.values())
            or len(function_ranges) < stats["M"])
    report = {
        "schema": 1, "link_id": manifest["link_id"], "manifest_sha256": sha256(manifest_path),
        "inputs": hashes, "identity": {
            "evidence": "DIRECT", "machine": elf.machine, "elf_class": 64 if elf.is_64 else 32,
            "elf_type": elf.type, "build_id": elf.build_id, "debuginfo_checks": debug_checks,
            "symbol_source": source, "argv_output_path_binding": output_binding,
        },
        "capability": capability,
        "summary": summary,
        "isd_compliance": placements,
        "page_footprint": {"executable_load": executable, "matched_functions": exact_footprint},
        "entries": list(entries.values()),
    }
    if config is not None:
        by_name = {name: [candidate(s, table_elf, mappings) for s in symbols]
                   for name, symbols in table_by_name.items() if name not in entries}
        by_name.update({entry["name"]: entry["candidates"] for entry in entries.values()})
        report["extended"] = extended.analysis(config, report["entries"], by_name, sections, folds,
            domains, elf, table_elf, paths, hashes, capability, argv, cwd, link_text, ranked, load_json)
    return report


def write_report(report, out):
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    cols = ("rank", "line", "name", "duplicate_lines", "match", "survival", "layout", "layout_evidence",
            "alias", "linker_lookup", "diagnostics", "candidates", "icf_representative")
    if "extended" in report:
        cols += ("extended",)
    with (out / "entries.tsv").open("w", newline="", encoding="utf-8", errors="backslashreplace") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(cols)
        for entry in report["entries"]:
            writer.writerow([json.dumps(entry[c], sort_keys=True) if isinstance(entry.get(c), (list, dict))
                             else entry.get(c, "") for c in cols])
    s, isd, features = report["summary"], report["isd_compliance"], report["capability"]["features"]
    lines = [
        f"# Orderfile validation · {report['link_id']}", "",
        f"- Manifest SHA256: `{report['manifest_sha256']}`",
        f"- Entries: {s['N']}; exact final definitions: {s['M']}; "
        f"confirmed sortable: {s['O']}; unresolved: {s['U']}; duplicate lines: {s['duplicate']}",
        f"- ISD: {isd['status']}; {isd['inversions']}/{isd['comparable']} known comparable pairs; "
        f"{isd['rank_ties']} rank ties; {isd['unknown_isd_sections']} sections with unknown ISD.",
        "", "| Feature | Support | Configuration | Effect |", "|---|---|---|---|",
    ]
    for key, feature in features.items():
        lines.append(f"| {key} | {feature['support']['status']} | "
                     f"{feature['configuration']['value'] if feature['configuration']['value'] is not None else 'UNKNOWN'} | "
                     f"{feature['effect']['status']} |")
    lines.extend(["", "| Static footprint scope | 4 KiB VA/file | 64 KiB VA/file |", "|---|---|---|"])
    for label, measure in report["page_footprint"].items():
        cells = []
        for size in ("4096", "65536"):
            row = measure.get("sizes", {}).get(size)
            cells.append(f"{row['va_pages']}/{row['file_pages'] if row['file_pages'] is not None else 'UNKNOWN'}"
                         if row else "UNKNOWN")
        lines.append(f"| {label} | {cells[0]} | {cells[1]} |")
    lines.extend(["", "See report.json for evidence levels and entries.tsv for per-symbol results."])
    if "extended" in report:
        result = report["extended"]
        phase = result["phase0"]
        reference = phase.get("reference_bytes")
        covered = phase.get("covered_reference_bytes")
        lines.extend(["", "## Extended evidence", "",
                      f"- Input scope: {result['scope']}",
                      f"- Phase 0 evidence: {phase['evidence']}",
                      f"- Phase 0 reference bytes / covered bytes: {reference if reference is not None else 'UNKNOWN'} / "
                      f"{covered if covered is not None else 'UNKNOWN'}",
                      f"- Identity links verified: {sum(i['status'] == 'VERIFIED' for i in result['identity'])}",
                      f"- Retention classes: {', '.join(f'{k}={v}' for k,v in result['retention_counts'].items())}",
                      f"- BP check: {result['bp_configuration']['condition']}",
                      "", "| CGProfile dataset | Input records | Weight | Final graph evidence |",
                      "|---|---:|---:|---|"])
        for graph in result["cgprofile"]:
            lines.append(f"| {graph['id']} | {graph['record_count_known']} | "
                         f"{graph['weight_sum_known']} | {graph['linked_graph']['resolution']} |")
        with (out / "cgprofile.tsv").open("w", newline="", encoding="utf-8", errors="backslashreplace") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(("dataset", "object_role", "index", "weight", "from_name", "to_name",
                             "from_section_index", "to_section_index", "callee_dynsym"))
            for graph in result["cgprofile"]:
                for row in graph["records"]:
                    writer.writerow((graph["id"], row["input_role"], row["index"], row["weight"],
                                     row["from"]["name"], row["to"]["name"], row["from"]["section_index"],
                                     row["to"]["section_index"], row["to"]["final_dynsym_evidence"]))
        with (out / "phase0.tsv").open("w", newline="", encoding="utf-8", errors="backslashreplace") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(("name", "address", "reference_range", "status"))
            for row in phase.get("entries", []):
                writer.writerow((row["name"], row["address"], json.dumps(row["range"]), row["status"]))
    (out / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8", errors="backslashreplace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="A new or empty report directory")
    args = parser.parse_args()
    try:
        if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
            raise ValueError("Output directory must be new or empty")
        write_report(analyze(args.manifest), args.out)
    except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
        print(f"validate: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
