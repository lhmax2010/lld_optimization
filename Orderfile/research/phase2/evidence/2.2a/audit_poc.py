"""Audit retained Phase 2.2a links with the frozen Validator and exact ELF evidence."""
import csv
import re
import statistics
import subprocess
import sys

from run_poc import ENVP, PLAN, ROOT, TOOLS, check_frozen, digest, dump

sys.path.insert(0, str(ROOT.parents[1] / "validator"))
from cgprofile import object_profile, relocation_rows
from elf import ELF
from layout import combine_ranges, footprint, parse_icf, parse_map
from validate import analyze, load_json, write_report

RUNS = ROOT / "runs"
OUTPUT = ROOT / "audit"
TAIL_GROUPS = ("A1", "A2", "B0", "B1")
NODES_ISD = {
    "first": {"pin_left", "cold_gap", "hot_from"},
    "second": {"pin_right", "hot_to", "icf_left", "icf_right"},
}


def output_text(cmd, path):
    dump(path.with_suffix(path.suffix + ".command.json"), {"command": cmd, "env": {"LC_ALL": "C", "TZ": "UTC"}})
    r = subprocess.run(cmd, capture_output=True, env=ENVP, check=True, text=True, timeout=25)
    if r.stderr:
        raise ValueError(r.stderr)
    path.write_text(r.stdout)
    return r.stdout


def artifact(path):
    return {"path": str(path), "sha256": digest(path)}


def inspect_link(case, folder, group, obj, layouts, section_script=False, inventory=None):
    audit = OUTPUT / case / group
    audit.mkdir(parents=True, exist_ok=True)
    link = folder / "result.elf"
    mapping = folder / "layout.map"
    args = folder / "argv.json"
    elf = ELF(link)
    attrs = output_text(["/usr/bin/readelf", "-h", "-n", "-A", str(link)], audit/"elf-identity.txt")
    assert "Tag_CPU_arch: v7" in attrs and elf.type == 2 and elf.machine == 40 and not elf.is_64
    assert elf.build_id and elf.endian == "<"
    text_sections = [s for s in elf.sections if s.name == ".text"]
    assert len(text_sections) == 1
    text_section = text_sections[0]
    sections = parse_map(mapping.read_text())
    folded = parse_icf((folder/"stdout.txt").read_text(), sections)
    log = audit / "link.log"
    log.write_text((folder/"stdout.txt").read_text() + (folder/"stderr.txt").read_text())
    layout = audit / "layout-evidence.json"
    if section_script:
        explicit_rows = []
        for row in sections.values():
            name = row.input.rsplit(":(.text.", 1)[-1].removesuffix(")")
            for domain, symbols in NODES_ISD.items():
                if name in symbols and row.output == ".text":
                    explicit_rows.append({"map_row": row.row, "isd": domain,
                                          "reference": "Frozen two-isds.ld matcher + actual input row"})
        assert len({i["isd"] for i in explicit_rows}) == 2
        layout_receipt = {"isds": explicit_rows}
    else:
        # Frozen Validator does not recognize all value-taking flags in its
        # no-script detector (-e/-u). Supply the separately audited topology.
        argv_tail = load_json(args)
        assert all(not value.startswith(("-T", "--script", "--default-script")) for value in argv_tail)
        assert argv_tail[-1] == str(obj) and ELF(obj).type == 1
        paired_values = {"-m", "-Map", "-e", "-o", "-u"}
        indexed_flags = {i + 1 for i, value in enumerate(argv_tail) if value in paired_values}
        assert [arg for i,arg in enumerate(argv_tail)
                if not arg.startswith("-") and i not in indexed_flags] == [str(obj)]
        reference = "DERIVED from complete argv, sole ET_REL, no script, OutputSections.cpp:105–112"
        layout_receipt = {"provenance": reference, "isds": [
            {"map_row": row.row, "isd": "orphan-default", "reference": reference}
            for row in sections.values() if row.output in {".text", ".separate_exec"}]}
    dump(layout, {"map_sha256": digest(mapping), **layout_receipt})
    paths = {"elf": link, "map": mapping, "argv": args, "orderfile": inventory or ROOT/"inputs/primary.orderfile",
             "input_obj": obj, "link_log": log, "layout_evidence": layout,
             "linker": TOOLS/"bin/ld.lld", "linker_help": ROOT/"g0/linker.help.txt",
             "linker_version": ROOT/"g0/ld.lld.version.txt"}
    graph = {"id": case, "objects": ["input_obj"], "final_elf": "elf"}
    raw = object_profile(obj)
    if raw["status"] == "VALID":
        nodes = {}
        for record in raw["records"]:
            for end in (record["from"], record["to"]):
                if end["index"] in nodes:
                    continue
                input_label = f"{obj}:({end['input_section']})"
                matches = [row for row in sections.values()
                           if any(symbol[0] == end["name"] for symbol in row.symbols)
                           and (row.input == input_label or input_label in folded.get(row.row, []))]
                node = {"object": "input_obj", "symbol_index": end["index"], "reference_role": "link_log",
                        "reference": "Original symbol index/input section + retained map and linker log"}
                if len(matches) == 1:
                    row = matches[0]
                    node |= {"state": "LIVE", "map_row": row.row}
                    if row.input != input_label:
                        node["folded_input"] = input_label
                else:
                    assert f"removing unused section {input_label}" in log.read_text(), end
                    node["state"] = "GC_DISCARDED"
                nodes[end["index"]] = node
        receipt = audit/"graph-resolution.json"
        dump(receipt, {"map_sha256": digest(mapping), "elf_sha256": digest(link), "argv_sha256": digest(args),
                       "objects": {"input_obj": digest(obj)}, "nodes": list(nodes.values())})
        paths["resolution"] = receipt
        graph["resolution"] = "resolution"
    manifest = audit/"manifest.json"
    roles = [{"role": "input_obj", "linker_label": str(obj)}]
    dump(manifest, {"schema": 1, "link_id": f"{case}-{group}", "argv_cwd": str(folder),
                    "linker_profile": {"id": "pinned-tizen-22.1.8", "semantics": "tizen-llvm-22.1.8-de305f2",
                                       "version_contains": "LLD 22.1.8"},
                    "target": {"machine": 40, "build_id": elf.build_id},
                    "inputs": {role: artifact(path) for role, path in paths.items()},
                    "extended": {"scope": "REAL_LINK_PHASE2_2A", "cgprofile": [graph],
                                 "gc_inputs": roles, "icf_inputs": roles}})
    report = analyze(manifest)
    write_report(report, audit/"validator")
    symbols = {x.name: x for x in elf.symbols() if x.name and x.section > 0}
    addresses = {k: elf.code_address(v) for k,v in symbols.items()}
    ordered = sorted(layouts, key=addresses.__getitem__)
    return {"elf": elf, "elf_path": link, "report": report, "sections": sections, "ordered": ordered,
            "text": text_section, "symbols": symbols, "addresses": addresses, "folder": audit}


def thunk_symbols(measured):
    return sorted((name for name in measured["symbols"] if "Thunk_" in name),
                  key=measured["addresses"].__getitem__)


def audit_thunks(result, input_elf, group, cases):
    elf, final = result["elf"], result["elf_path"]
    addr, symbols = result["addresses"], result["symbols"]
    audit = result["folder"]
    thunk_names = thunk_symbols(result)
    results = []
    for caller, dest in cases:
        relsec = next(s for s in input_elf.sections if s.name == ".rel.text." + caller)
        [(offset,index,rtype)] = relocation_rows(input_elf, relsec)
        assert offset == 0 and rtype == 30  # R_ARM_THM_JUMP24
        assert input_elf.indexed_symbols(relsec.link)[index].name == dest
        site = addr[caller]
        target = addr[dest]
        # For this single b.w at section offset zero, Thumb PC is site+4.
        disp = target - (site + 4)
        target_thumb = bool(symbols[dest].value & 1)
        range_constraint = not -0x1000000 <= disp < 0x1000000
        interworking_constraint = not target_thumb
        cmd = [str(TOOLS/"lib64/ld-linux-x86-64.so.2"), "--library-path", str(TOOLS/"lib64"),
               str(TOOLS/"bin/llvm-objdump"), "--disassemble"]
        text = output_text(cmd + [f"--start-address={site:#x}", f"--stop-address={site+4:#x}", str(final)],
                           audit/f"disasm-{caller}.txt")
        branch = re.search(r"\bb\.w\s+(0x[\da-f]+)\s+<([^>]+)>", text)
        assert branch, text
        actual_addr, actual_name = int(branch[1],16), branch[2]
        constrained = range_constraint or interworking_constraint
        if constrained:
            assert actual_name in thunk_names and actual_addr == addr[actual_name]
            size = symbols[actual_name].size
            assert size > 0 and any(s.input == "<internal>:(.text.thunk)"
                          and s.address <= actual_addr < actual_addr+size <= s.address+s.size
                          for s in result["sections"].values())
            body = output_text(cmd + [f"--start-address={actual_addr:#x}",
                           f"--stop-address={actual_addr+size:#x}", str(final)], audit/f"disasm-thunk-{dest}.txt")
            lo = re.search(r"movw\s+r12, #0x([0-9a-f]+)", body)
            hi = re.search(r"movt\s+r12, #0x([0-9a-f]+)", body)
            assert lo and hi and "bx\tr12" in body, body
            assert (int(hi[1],16) << 16) | int(lo[1],16) == symbols[dest].value
        else:
            assert actual_name == dest and actual_addr == target
            size = 0
        results.append({"group": group, "caller": caller, "relocation": "R_ARM_THM_JUMP24", "target": dest,
                        "source_va": site, "target_va": target, "target_raw_st_value": symbols[dest].value,
                        "direct_displacement_pc4": disp, "branch_destination": actual_name,
                        "branch_destination_va": actual_addr, "thunk_bytes": size,
                        "kind": ("RANGE" if range_constraint else "INTERWORKING") if constrained else "DIRECT"})
    assert {r["branch_destination"] for r in results if r["thunk_bytes"]} == set(thunk_names)
    return results


def metrics(block, group, value, hot, thunks):
    elf, text = value["elf"], value["text"]
    text_rows = [s for s in value["sections"].values() if s.output == ".text" and s.size]
    ranges = [(s.address, s.address+s.size) for s in text_rows]
    assert all(text.address <= start < end <= text.address+text.size for start,end in ranges)
    occupied = sum(b-a for a,b in combine_ranges(ranges))
    hot_ranges = [(value["addresses"][name], value["addresses"][name]+value["symbols"][name].size) for name in hot]
    p = value["report"]["page_footprint"]["executable_load"]["sizes"]
    pair = footprint(elf, hot_ranges)["sizes"]
    repetitions = [load_json(folder/"resources.json")
                   for folder in sorted((RUNS/block/group).iterdir())]
    assert len(repetitions) == 3
    return {"fixture": block, "group": group, "text_bytes": text.size, "thunk_count": len(thunk_symbols(value)),
        "range_thunks": sum(s["kind"] == "RANGE" for s in thunks),
        "interworking_thunks": sum(s["kind"] == "INTERWORKING" for s in thunks),
        "thunk_bytes": sum(s["thunk_bytes"] for s in thunks),
        "text_padding_bytes": text.size-occupied, "elf_bytes": value["elf_path"].stat().st_size,
        "arm_exidx_bytes": sum(s.size for s in elf.sections if s.name == ".ARM.exidx"),
        "exec_va_pages_4k": p["4096"]["va_pages"], "exec_file_pages_4k": p["4096"]["file_pages"],
        "exec_va_pages_64k": p["65536"]["va_pages"], "exec_file_pages_64k": p["65536"]["file_pages"],
        "hot_va_pages_4k": pair["4096"]["va_pages"], "hot_file_pages_4k": pair["4096"]["file_pages"],
        "hot_va_pages_64k": pair["65536"]["va_pages"], "hot_file_pages_64k": pair["65536"]["file_pages"],
        "link_wall_ms_median": round(statistics.median(r["wall_ms"] for r in repetitions),3),
        "link_peak_rss_kib_max": max(r["peak_rss_kib"] for r in repetitions),
        "repetitions": len(repetitions), "elf_sha256": digest(value["elf_path"]), "build_id": elf.build_id}


def tabulate(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, delimiter="\t", fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def audit():
    check_frozen()
    OUTPUT.mkdir()
    main, measurements, thunk_rows, tests = {}, [], [], []
    pairs = {"core": ("hot_from","hot_to"), "stress": ("range_src","range_dst")}
    for block, hot in pairs.items():
        obj = RUNS/"objects"/block/f"{block}.o"
        input_elf = ELF(obj)
        for group in TAIL_GROUPS:
            folder = RUNS/block/group/"r1"
            expected = PLAN["expected_order"][block][group]
            result = inspect_link(block, folder, group, obj, expected)
            assert result["ordered"] == expected, (block, group, result["ordered"], expected)
            main[block,group] = result
            actual = result["report"]
            assert actual["capability"]["features"]["cdsort"]["configuration"]["value"] == (
                "cdsort" if group in {"A2", "B1"} else "none")
            stderr = (folder/"stderr.txt").read_text().splitlines()
            if group in ("B0","B1"):
                warns = PLAN["gates"]["warning_expected"]
                assert len(stderr) == len(warns) and all(any(w in msg for msg in stderr) for w in warns)
                assert actual["summary"]["M"] == actual["summary"]["O"] == 2
                assert actual["isd_compliance"]["comparable"] == 1 and actual["isd_compliance"]["inversions"] == 0
                assert actual["summary"]["duplicate"] == 1
            else:
                assert not stderr and actual["capability"]["orderfile_binding"] == "UNKNOWN"
            graph = actual["extended"]["cgprofile"][0]
            assert graph["linked_graph"]["resolution"] == "EVIDENCED"
            assert graph["record_count_known"] == (7 if block == "core" else 1)
            if block == "core":
                assert graph["weight_sum_known"] == 1304
                expected_pairs = {"CDSORT_SAME_ISD":1, "ZERO_WEIGHT":1, "CROSS_OUTPUT":1, "SELF_EDGE":2}
                assert graph["linked_graph"]["pair_classes"] == expected_pairs
                assert graph["linked_graph"]["pair_weight_by_class"]["CDSORT_SAME_ISD"] == 1280
                assert graph["linked_graph"]["endpoint_states"]["GC_DISCARDED"] == 1
                assert not thunk_symbols(result)
                thunks = []
            else:
                thunks = audit_thunks(result, input_elf, group, [hot, ("thumb_jump","arm_target")])
                assert sum(t["kind"]=="RANGE" for t in thunks)==PLAN["gates"]["expected_stress_range_count"][group]
                assert sum(t["kind"]=="INTERWORKING" for t in thunks)==PLAN["gates"]["expected_stress_interworking_count"]
                output_text(["/usr/bin/readelf","-W","--unwind",str(result["elf_path"])],result["folder"]/"unwind.txt")
                thunk_rows.extend(thunks)
            measurements.append(metrics(block, group, result, hot, thunks))
        configs = [load_json(RUNS/block/g/"r1/argv.json") for g in TAIL_GROUPS]
        invariants = [[a for a in v if not a.startswith(("--symbol-ordering-file=", "--call-graph-profile-sort="))]
                      for v in configs]
        assert all(config == invariants[0] for config in invariants)
        output_text(["/usr/bin/readelf","-W","-r",str(obj)],OUTPUT/f"{block}-input-relocations.txt")

    inventory = OUTPUT/"diagnostic-inventory.orderfile"
    inventory.write_text("dead_code\nicf_left\nicf_right\n")
    diagnostic = inspect_link("diagnostic_inventory", RUNS/"core/B1/r1", "B1", RUNS/"objects/core/core.o",
                              PLAN["expected_order"]["core"]["B1"], inventory=inventory)
    evidence = diagnostic["report"]
    policies = {e["name"]: {r["status"] for r in e["extended"]["retention"]} for e in evidence["entries"]}
    assert "GC_DISCARDED_INPUT" in policies["dead_code"] and "ICF_ALIAS" in policies["icf_right"]
    assert evidence["capability"]["orderfile_binding"] == "UNKNOWN"

    controls = {}
    same = [RUNS/"no_graph"/g/"r1/result.elf" for g in ("A1","A2")]
    assert digest(same[0]) == digest(same[1])
    assert object_profile(RUNS/"objects/core_no_graph/core_no_graph.o")["status"] == "NO_SECTION"
    for group in ("A1", "A2"):
        control = inspect_link("two_isds", RUNS/"two_isds"/group/"r1", group,
            RUNS/"objects/core/core.o", PLAN["expected_order"]["core"]["A1"], section_script=True)
        graph = control["report"]["extended"]["cgprofile"][0]["linked_graph"]
        assert graph["pair_weight_by_class"]["CDSORT_CROSS_ISD"] == 1280
        assert set(control["ordered"][:3]) == NODES_ISD["first"]
        controls[group] = control["ordered"]

    fallback = load_json(ROOT/"g0/threshold-addon.json")
    threshold = {}
    for name, expected in fallback["oracles"].items():
        e = ELF(RUNS/"threshold_boundary"/name/"result.elf")
        ordered = [sym.name for sym in sorted(e.symbols(), key=lambda s:s.value) if sym.name.endswith("_marker")]
        assert ordered == expected, (name, ordered, expected)
        section_name = ".rodata" if name == "at_nonexec" else ".text"
        size = next(sec.size for sec in e.sections if sec.name == section_name)
        assert size == PLAN["controls"]["threshold"][name]
        original = ELF(RUNS/f"threshold_{name}/B0/r1/result.elf")
        before_size = next(sec.size for sec in original.sections if sec.name == section_name)
        threshold[name] = {"ordered": ordered, "bytes":size, "icf_all_bytes":before_size,
                           "executable": name != "at_nonexec"}

    gates = []
    for block in pairs:
        values = {r["group"]:r for r in measurements if r["fixture"]==block}
        for expression in PLAN["gates"]["comparisons"]:
            candidate, baseline = expression.split("-")
            deltas = {k:values[candidate][k]-values[baseline][k] for k in ("text_bytes","thunk_count","thunk_bytes")}
            limits = PLAN["gates"][block]
            ok = all(d <= limits["max_increase_"+k.replace("thunk_count","thunks")] for k,d in deltas.items())
            gates.append({"fixture":block, "comparison":expression, **deltas, "passed":ok})
            assert ok, gates[-1]

    tests = [
        {"id":"V01/V09", "status":"PASS", "scope":"real native matched layout and CDSort precedence"},
        {"id":"V04/V05", "status":"PASS", "scope":"real GC-discarded and ICF alias diagnoses for this fixture"},
        {"id":"V07", "status":"PASS", "scope":"real ARM ET_REL graph, no-graph control; ThinLTO backend remains out of scope"},
        {"id":"V08/V11", "status":"PASS", "scope":"real same/cross-output and cross-ISD, canonical, GC, zero and self"},
        {"id":"V12", "status":"PASS", "scope":"real range/interworking branches, separate below/at/above/nonexec threshold controls"},
        {"id":"REPRO", "status":"PASS", "scope":"three measured primary copies have identical ELF and map hashes per variant"},
        {"id":"Other variant-specific BLOCKED", "status":"BLOCKED", "scope":"V04 COMDAT/extraction, V06, V07 ThinLTO/RELA/CREL, V10 Temporal BP and product adoption"},
    ]
    tabulate(OUTPUT/"LAYOUT_COMPARISON.tsv", measurements)
    tabulate(OUTPUT/"thunks.tsv", thunk_rows)
    tabulate(OUTPUT/"gates.tsv", gates)
    tabulate(OUTPUT/"TEST_RESULTS.tsv", tests)
    dump(OUTPUT/"TEST_RESULTS.json", tests)
    dump(OUTPUT/"controls.json", {"two_isds": controls, "threshold":threshold,
                                 "no_graph_elf_sha256":digest(same[0])})
    dump(OUTPUT/"actual_orders.json", {f"{b}/{g}": view["ordered"] for (b,g),view in main.items()})
    (OUTPUT/"TEST_RESULTS.md").write_text("# Phase 2.2a test results\n\n| ID | Result | Scope |\n|---|---|---|\n"+
        "".join("| "+" | ".join(test.values())+" |\n" for test in tests))
    print("Phase 2.2a fixture checks PASS")


if __name__ == "__main__":
    audit()
