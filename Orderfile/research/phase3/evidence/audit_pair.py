"""Offline Phase 3.1 audit. No LLVM or Validator changes."""
import csv
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from run_pair import sha256, read_json, write_json

E = Path(__file__).resolve().parent
VALIDATOR = E.parents[1] / "phase2/validator"
sys.path.insert(0, str(VALIDATOR))
from cgprofile import object_profile
from elf import ELF
from layout import combine_ranges, footprint, parse_map

AUDIT = E / "audit"
GROUPS = ("R-A1", "R-A2")
ISD_REF = ("DERIVED: Full consumed inputs inspected; only GNU GROUP/OUTPUT_FORMAT scripts and a "
           "symbol version script. No SECTIONS or text prefix retention; 22.1.8 "
           "lld/ELF/LinkerScript.cpp:77-104 and OutputSections.cpp:105-112.")
WRAP = read_json(E / "g0/experiment.json")["tool_wrapper"]
CWD = Path(read_json(E / "g0/experiment.json")["cwd"])
LOCK = read_json(E / "g0/link-input-lock.json")

def read_run(group):
    return E / "links" / group / "r1"

def section_of(elf, name):
    return next(section for section in elf.sections if section.name == name)

def tsv(path, rows):
    with path.open("w", newline="") as stream:
        output = csv.DictWriter(stream, rows[0].keys(), delimiter="\t", lineterminator="\n")
        output.writeheader()
        output.writerows(rows)

def artifact(path):
    return {"path": str(path), "sha256": sha256(path)}

def inventory():
    all_objects = {entry["token"]: Path(entry["path"]) for entry in LOCK["objects"]}
    archive = AUDIT / "archive-members"
    archive.mkdir()
    runs = [read_run(group) for group in GROUPS]
    trace = (runs[0] / "ld.stdout.txt").read_text()
    assert trace == (runs[1] / "ld.stdout.txt").read_text()
    members = []
    for item in trace.splitlines():
        match = re.fullmatch(r"(.+\.a)\((.+)\)", item)
        if not match:
            continue
        archive_name, name = match.groups()
        archive_path = CWD / archive_name
        toc = subprocess.check_output(["/usr/bin/ar", "t", archive_path], text=True).splitlines()
        assert toc.count(name) == 1
        target = archive / f"{len(members):02}-{Path(name).name}"
        target.write_bytes(subprocess.check_output(["/usr/bin/ar", "p", archive_path, name]))
        assert ELF(target).type == 1
        all_objects[item] = target
        members.append({"label": item, "archive": artifact(archive_path), "member": artifact(target)})
    write_json(AUDIT / "archive-members.json", members)
    frozen_paths = {Path(f["resolved"]): Path(f["path"]) for f in LOCK["library_and_script_member_hashes"]}
    used = list(map(Path, read_json(runs[0] / "dependency-paths.json")))
    assert used == list(map(Path, read_json(runs[1] / "dependency-paths.json")))
    scripts = {}
    provided = defaultdict(set)
    for file in sorted(set(used) & frozen_paths.keys()):
        with file.open("rb") as stream:
            magic = stream.read(8)
        if magic.startswith(b"\x7fELF"):
            elf = ELF(file)
            if elf.type == 3:
                for symbol in elf.symbols(dynamic=True):
                    if symbol.section and symbol.binding in (1, 2, 10):
                        provided[symbol.name].add(str(file))
        elif magic != b"!<arch>\n":
            text = file.read_text()
            tokens = re.sub(r"/\*.*?\*/", "", text, flags=re.S).split()
            assert ("GROUP" in tokens) and not re.search(r"\b(?:SECTIONS|INCLUDE|INSERT|OVERWRITE_SECTIONS)\b", text)
            scripts[str(file)] = text
    assert set(Path(p).name for p in scripts) == {"libc.so", "libgcc_s.so"}
    write_json(AUDIT / "consumed-input-scripts.json", scripts)
    return all_objects, provided

def result(group):
    run = read_run(group)
    elf = ELF(run / "result.elf")
    sections = parse_map((run / "layout.map").read_text())
    by_input = defaultdict(list)
    for section in sections.values():
        by_input[section.input].append(section)
    return elf, sections, by_input

def inventory_profiles(objects):
    profiles = {token: object_profile(file) for token, file in objects.items()}
    rollup = []
    for token, entry in profiles.items():
        assert entry["status"] in ("VALID", "NO_SECTION"), (token, entry)
        records = entry["records"]
        rollup.append({"object": token, "sha256": sha256(objects[token]), "status": entry["status"],
                       "encoding": entry.get("encoding", "NA"), "records": len(records),
                       "relocations": entry.get("relocations", 0),
                       "weight": sum(r["weight"] for r in records)})
        assert all(record["relocation_types"] == [0, 0] for record in records)
    tsv(AUDIT / "cgprofile-objects.tsv", rollup)
    return profiles

def resolve_nodes(objects, profiles, exec_elf, map_by_input, providers):
    inputs = {token: ELF(file) for token, file in objects.items()}
    wanted = {record[end]["name"] for p in profiles.values()
              for record in p["records"] for end in ("from","to")}
    global_defs = defaultdict(list)
    for token, elf in inputs.items():
        for symbol in elf.symbols(wanted=wanted) or []:
            if symbol.binding in (1, 2) and 0 < symbol.section < len(elf.sections):
                global_defs[symbol.name].append((token, symbol))
    final = defaultdict(set)
    for symbol in exec_elf.symbols(wanted=wanted):
        if 0 < symbol.section < len(exec_elf.sections):
            final[symbol.name].add((exec_elf.code_address(symbol), exec_elf.sections[symbol.section].name))
    und = {s.name for s in exec_elf.symbols(dynamic=True, wanted=wanted) if s.section == 0}
    nodes = {}

    def find_live(token, symbol):
        if not 0 < symbol.section < len(inputs[token].sections):
            return None
        sec = inputs[token].sections[symbol.section]
        label = f"{token}:({sec.name})"
        rows = map_by_input[label]
        # Require unambiguous input section label and verify exact final symbol/address.
        # ARM STT_FUNC bit 0 is the Thumb state bit, not part of the address.
        if len(rows) != 1 or not rows[0].size or rows[0].size != sec.size:
            return None
        relative = inputs[token].code_address(symbol)
        row = rows[0]
        point = row.address + relative
        if relative >= row.size or (point, row.output) not in final[symbol.name]:
            return None
        return row, point

    for token, data in profiles.items():
        if not data["records"]:
            continue
        elf = inputs[token]
        table_index = next(i for i, section in enumerate(elf.sections) if section.kind == 2)
        symbols = elf.indexed_symbols(table_index)
        for entry in data["records"]:
            for endpoint in (entry["from"], entry["to"]):
                index = endpoint["index"]
                if (token, index) in nodes:
                    continue
                sym = symbols[index]
                if sym.binding == 0:
                    candidates = [(token, sym)]
                else:
                    candidates = global_defs[sym.name]
                live = [(origin, match) for origin, definition in candidates if (match := find_live(origin, definition))]
                if len(live) == 1:
                    origin, (row, address) = live[0]
                    node = {"state": "LIVE", "row": row, "address": address, "origin": origin,
                            "name": sym.name, "reference": "ET_REL definition index, exact final .symtab name/VA, unique input Map row"}
                elif not candidates and sym.name in und and providers[sym.name]:
                    node = {"state": "SHARED_IMPORT", "name": sym.name,
                            "reference": "Final dynsym UND and used DSO export: " + ", ".join(sorted(providers[sym.name]))}
                else:
                    node = {"state": "UNKNOWN", "name": sym.name,
                            "reference": "No unique live Map/final-symbol resolution and no proven DSO import"}
                nodes[token, index] = node
    return nodes

def validator_run(group, objects, target, nodes):
    run = read_run(group)
    out = AUDIT / group
    out.mkdir()
    elf, sections, _ = target
    orderfile = AUDIT / "graph-symbol-probe.txt"
    tokens = {token: f"object_{i:03}" for i, token in enumerate(objects)}
    raw_argv = read_json(run / "ld.argv.json")
    read_only_argv = raw_argv.copy()
    i = raw_argv.index("-o") + 1
    map_index = next(i for i, value in enumerate(raw_argv) if value.startswith("--Map="))
    read_only_argv[i] = str(run / "result.elf")
    read_only_argv[map_index] = f"--Map={run / 'layout.map'}"
    argv = out / "validator-archive-paths.argv.json"
    write_json(argv, read_only_argv)
    mapping = {"raw_argv": artifact(run / "ld.argv.json"), "validator_argv": artifact(argv),
               "relocated_output_values": [{"index": i, "recorded": raw_argv[i], "archived": read_only_argv[i]},
                                           {"index": map_index, "recorded": raw_argv[map_index],
                                            "archived": read_only_argv[map_index]}],
               "captured_output_hashes": read_json(run / "hashes.json")}
    write_json(out / "archive-binding.json", mapping)
    roles = {tokens[token]: artifact(file) for token, file in objects.items()}
    roles.update({role: artifact(path) for role, path in {
        "elf": run / "result.elf", "map": run / "layout.map", "argv": argv, "orderfile": orderfile,
        "linker": Path(WRAP[-1]), "linker_version": E / "g0/lld.version.txt",
        "linker_help": E / "g0/lld.help.txt", "link_log": run / "ld.stderr.txt",
    }.items()})
    rows = {n["row"].row for n in nodes.values() if n["state"] == "LIVE" and n["row"].output == ".text"}
    topology = out / "layout-evidence.json"
    write_json(topology, {"map_sha256": roles["map"]["sha256"], "provenance": ISD_REF,
                          "isds": [{"map_row": row, "isd": "default-.text", "reference": ISD_REF} for row in sorted(rows)]})
    receipt = out / "graph-resolution.json"
    receipt_nodes = []
    for (token, index), state in sorted(nodes.items()):
        node = {"object": tokens[token], "symbol_index": index, "state": state["state"],
                "reference": state["reference"], "reference_role": "map" if state["state"] == "LIVE" else "elf"}
        if state["state"] == "LIVE":
            node["map_row"] = state["row"].row
        receipt_nodes.append(node)
    write_json(receipt, {"elf_sha256": roles["elf"]["sha256"], "argv_sha256": roles["argv"]["sha256"],
                         "map_sha256": roles["map"]["sha256"], "nodes": receipt_nodes,
                         "objects": {role: roles[role]["sha256"] for role in tokens.values()}})
    roles.update(layout_evidence=artifact(topology), graph_resolution=artifact(receipt))
    manifest = {"schema": 1, "link_id": f"FFmpeg-8.0.1-AFDO-{group}", "target": {"machine": 40, "build_id": elf.build_id},
                "argv_cwd": str(CWD), "linker_profile": {"id": "phase3.1-lld", "semantics": "tizen-llvm-22.1.8-de305f2"},
                "inputs": roles, "extended": {"cgprofile": [{"id": "libavcodec-complete-linked-ET_REL",
                    "objects": list(tokens.values()), "final_elf": "elf", "resolution": "graph_resolution"}]}}
    write_json(out / "manifest.json", manifest)
    for suffix in ("validator", "validator-repeat"):
        subprocess.run([sys.executable, "-B", str(VALIDATOR / "validate.py"), "--manifest",
                        str(out / "manifest.json"), "--out", str(out / suffix)], check=True)
    compare = {}
    for file in sorted((out / "validator").iterdir()):
        digest = sha256(file)
        assert digest == sha256(out / "validator-repeat" / file.name)
        compare[file.name] = digest
    write_json(out / "validator-repeat.sha256.json", compare)
    report = read_json(out / "validator/report.json")
    return report

def logical_edges(profiles, nodes):
    pairs = Counter()
    record_classes = Counter()
    weight_classes = Counter()
    for token, data in profiles.items():
        for edge in data["records"]:
            f, t = [nodes[token, edge[end]["index"]] for end in ("from", "to")]
            weight = edge["weight"]
            states = {f["state"], t["state"]}
            if states == {"LIVE"}:
                src, dst = f["row"], t["row"]
                if src.output != dst.output:
                    status = "CROSS_OUTPUT"
                elif not weight:
                    status = "ZERO_WEIGHT"
                elif src.input == dst.input:
                    status = "SELF_EDGE"
                elif src.output != ".text":
                    status = "ISD_UNKNOWN"
                else:
                    status = "SAME_ISD_POSITIVE"
                    pairs[src.input, dst.input] += weight
            elif "UNKNOWN" in states:
                status = "UNKNOWN"
            else:
                status = "SHARED_IMPORT"
            record_classes[status] += 1
            weight_classes[status] += weight
    return pairs, record_classes, weight_classes

def one_row(by_input, name):
    entries = by_input[name]
    if len(entries) != 1:
        raise ValueError(f"Ambiguous input-section key {name}")
    return entries[0]

def pages_for(elf, rows):
    return footprint(elf, [(row.address, row.address + row.size) for row in rows])

def graph_metrics(pairs, results):
    rows = [result[2] for result in results]
    order = sorted(pairs, key=lambda pair: (-pairs[pair], pair))
    total = sum(pairs.values())
    if not total:
        raise ValueError("No confirmed CDSort input graph")
    hot = []
    measured = {}
    records = []
    covered = 0
    for src, dst in order:
        weight = pairs[src, dst]
        if covered * 5 < total * 4:
            hot.append((src, dst))
            covered += weight
        row = {"caller_input": src, "callee_input": dst, "weight": weight}
        for name, index in zip(GROUPS, (0, 1)):
            f, t = one_row(rows[index], src), one_row(rows[index], dst)
            row[f"{name}_caller_va"] = f.address
            row[f"{name}_callee_va"] = t.address
            row[f"{name}_start_distance"] = abs(f.address - t.address)
            row[f"{name}_midpoint_distance"] = abs(f.address + (f.size + 1) // 2 - t.address)
            row[f"{name}_gap"] = max(0, t.address - f.address - f.size, f.address - t.address - t.size)
        records.append(row)
    for idx, group in enumerate(GROUPS):
        elf, _, by_input = results[idx]
        def distance(field):
            return sum(r["weight"] * r[f"{group}_{field}"] for r in records)
        def endpoint_rows(edges):
            names = {node for pair in edges for node in pair}
            return [one_row(by_input, name) for name in sorted(names)]
        topology = sorted((r.address, r.row, r.input) for r in endpoint_rows(order))
        measured[group] = {
            "weighted_midpoint_distance_sum": distance("midpoint_distance"),
            "weighted_start_distance_sum": distance("start_distance"),
            "weighted_midpoint_distance_mean": distance("midpoint_distance") / total,
            "weighted_start_distance_mean": distance("start_distance") / total,
            "adjacent_pairs": sum(r[f"{group}_gap"] == 0 for r in records),
            "hot_pages": pages_for(elf, endpoint_rows(hot)),
            "all_pages": pages_for(elf, endpoint_rows(order)),
            "endpoint_order": [name for _, _, name in topology],
        }
    tsv(AUDIT / "weighted-edges.tsv", records)
    return {"eligible_pairs": len(pairs), "eligible_weight": total, "eligible_sections": len(measured[GROUPS[0]]["endpoint_order"]),
            "hot_prefix_pairs": len(hot), "hot_sections": len({n for pair in hot for n in pair}),
            "hot_weight": covered, "moved_edge_distances": sum(r["R-A1_midpoint_distance"] != r["R-A2_midpoint_distance"] for r in records),
            "improved_edge_distances": sum(r["R-A1_midpoint_distance"] > r["R-A2_midpoint_distance"] for r in records),
            "worsened_edge_distances": sum(r["R-A1_midpoint_distance"] < r["R-A2_midpoint_distance"] for r in records),
            "endpoint_order_changed": measured[GROUPS[0]]["endpoint_order"] != measured[GROUPS[1]]["endpoint_order"],
            "groups": measured}

DYNSYM = re.compile(r"^\s*\d+:\s+(\w+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*)$")

def dynamic_contract(text):
    symbols = []
    for line in text.splitlines():
        if match := DYNSYM.fullmatch(line):
            value, size, kind, bind, vis, ndx, name = match.groups()
            if not name:
                continue
            name = re.sub(r"\s+\(\d+\)$", "", name)
            # Record Thumb state on defined functions, omit address.
            state = int(value, 16) & 1 if kind == "FUNC" and ndx.isdigit() else None
            symbols.append((name, kind, bind, vis, "SECTION" if ndx.isdigit() else ndx, int(size), state))
    return sorted(symbols)

def abi(group):
    run = read_run(group)
    args = ["/usr/bin/readelf", "-W", "-h", "-l", "-d", "-A", "--dyn-syms", "--version-info", "--unwind"]
    text = subprocess.check_output([*args, run / "result.elf"], text=True)
    (AUDIT / group / "readelf-abi.txt").write_text(text)
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", text)
    soname = re.findall(r"\(SONAME\).*?\[(.*?)\]", text)
    defs = next((block for block in text.split("\n\n") if "Version definition section" in block), "")
    needs = next((block for block in text.split("\n\n") if "Version needs section" in block), "")
    stack = [line.split()[-3:-1] for line in text.splitlines() if line.lstrip().startswith("GNU_STACK")]
    return {
        "needed": needed,
        "soname": soname,
        "dynsymbols": dynamic_contract(text),
        "relr": bool(re.search(r"\(RELRSZ\)|\(RELR\)", text)),
        "bind_now": "BIND_NOW" in text,
        "relro": bool(re.search(r"^\s*GNU_RELRO\s", text, re.M)),
        "gnu_stack": stack,
        "load_align": [line.split()[-1] for line in text.splitlines() if line.lstrip().startswith("LOAD ")],
        "elf_identity": re.findall(r"^\s*(?:Class|Data|Type|Machine|Flags):\s*(.+)$", text, re.M),
        "elf_attributes": re.findall(r"^\s*Tag_.+$", text, re.M),
        "versions_defined": re.findall(r"(?:Flags:\s+\S+\s+Index:\s+\d+|Name:)\s+(.*)$", defs, re.M),
        "versions_required": re.findall(r"(?:File|Name):\s+(\S+)", needs),
    }

def size_metrics(group, item):
    elf, sections, _ = item
    text = section_of(elf, ".text")
    parts = [row for row in sections.values() if row.output == ".text" and row.size]
    for row in parts:
        assert text.address <= row.address < row.address + row.size <= text.address + text.size
    ranges = combine_ranges((row.address, row.address + row.size) for row in parts)
    accounted = sum(end - start for start, end in ranges)
    padding = text.size - accounted
    assert padding >= 0 and accounted == sum(row.size for row in parts)
    thunks = [row for row in parts if row.input == "<internal>:(.text.thunk)"]
    thunk_total = sum(row.size for row in thunks)
    symbols = []
    for sym in elf.symbols():
        address = elf.code_address(sym)
        if sym.type == 2 and any(row.address <= address < row.address + row.size for row in thunks):
            symbols.append({"name": sym.name, "address": address, "size": sym.size, "thumb": bool(sym.value & 1)})
    assert sum(row["size"] for row in symbols) == thunk_total
    tsv(AUDIT / group / "thunks.tsv", sorted(symbols, key=lambda s: s["address"]))
    resources = [read_json(E / "links" / group / f"r{i}" / "resources.json") for i in (1, 2, 3)]
    return {
        "text_bytes": text.size, "text_padding_bytes": padding, "thunk_count": len(symbols),
        "thunk_bytes": thunk_total, "thunk_section_count": len(thunks),
        "thunk_names": sorted((row["name"], row["size"], row["thumb"]) for row in symbols),
        "arm_exidx_bytes": section_of(elf, ".ARM.exidx").size,
        "arm_extab_bytes": section_of(elf, ".ARM.extab").size,
        "elf_bytes": (read_run(group) / "result.elf").stat().st_size,
        "exec_pages": footprint(elf, [(va, va + size) for va, _, size in elf.exec_segments]),
        "link_wall_ms_median": statistics.median(x["wall_ms"] for x in resources),
        "link_peak_rss_kib_max": max(x["peak_rss_kib"] for x in resources),
        "elf_sha256": sha256(read_run(group) / "result.elf"), "build_id": elf.build_id,
    }

def main():
    AUDIT.mkdir()
    objects, providers = inventory()
    profiles = inventory_profiles(objects)
    results = [result(group) for group in GROUPS]
    names = sorted({end["name"] for p in profiles.values() for raw in p["records"]
                    for end in [raw["from"], raw["to"]] if end["name"]})
    assert names
    (AUDIT / "graph-symbol-probe.txt").write_text("# Offline Validator input. Never passed to ld.lld.\n" + "\n".join(names) + "\n")
    edge_details, sizes, contracts = {}, {}, {}
    for group, target in zip(GROUPS, results):
        elf, _, sections = target
        nodes = resolve_nodes(objects, profiles, elf, sections, providers)
        edge_details[group] = logical_edges(profiles, nodes)
        validator_run(group, objects, target, nodes)
        sizes[group] = size_metrics(group, target)
        contracts[group] = abi(group)
        write_json(AUDIT / group / "abi-contract.json", contracts[group])
        print(group, "ELF", elf.build_id, "classified records/weight", edge_details[group][1:], flush=True)
    off, on = [edge_details[g] for g in GROUPS]
    assert off == on
    pairs, record_counts, weight_counts = off
    graph = graph_metrics(pairs, results)
    write_json(AUDIT / "graph-metrics.json", dict(graph, records_by_class=record_counts, weight_by_class=weight_counts))
    write_json(AUDIT / "size-metrics.json", sizes)
    eq = {key: contracts["R-A1"][key] == contracts["R-A2"][key] for key in contracts["R-A1"]}
    write_json(AUDIT / "abi-contract-match.json", eq)
    print("Graph", graph["eligible_pairs"], graph["eligible_weight"], "ABI", eq, flush=True)

if __name__ == "__main__":
    main()
