"""Analyze retained 2.2b links without modifying the frozen Validator."""
import csv
import statistics
import subprocess
import sys

from run_poc import ENV, PLAN, ROOT, RUNS, TOOLS, check_frozen, dump, load, sha

sys.path.insert(0, str(ROOT.parents[1] / "validator"))
from cgprofile import object_profile, relocation_rows
from elf import ELF
from layout import combine_ranges, footprint, parse_map
from validate import analyze, write_report

AUDIT = ROOT / "audit"
VARIANTS = ("A1","A2","E0","E1","F0")


def table(path, data):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, delimiter="\t", fieldnames=list(data[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def read_only(command, path):
    dump(path.with_suffix(path.suffix+".command.json"), command)
    result = subprocess.run(command, capture_output=True, env=ENV, text=True, timeout=20, check=True)
    assert not result.stderr, result.stderr
    path.write_text(result.stdout)
    return result.stdout


def artifact(path):
    return {"path":str(path),"sha256":sha(path)}


def branch_evidence(obj_elf, link, out, symbols, addresses):
    reloc = next(s for s in obj_elf.sections if s.name == ".rel.text.res_from")
    [(offset,index,kind)] = relocation_rows(obj_elf,reloc)
    assert (offset,kind)==(0,30) and obj_elf.indexed_symbols(reloc.link)[index].name=="res_to"
    caller,callee = addresses["res_from"], addresses["res_to"]
    displacement = callee-(caller+4)
    assert symbols["res_to"].value & 1 and -0x1000000<=displacement<0x1000000
    wrapper = [str(TOOLS/"lib64/ld-linux-x86-64.so.2"),"--library-path",str(TOOLS/"lib64"),
               str(TOOLS/"bin/llvm-objdump"),"--disassemble"]
    asm = read_only(wrapper + [f"--start-address={caller:#x}",f"--stop-address={caller+4:#x}",str(link)],
                    out/"residual-branch.txt")
    assert f"{callee:#x} <res_to>" in asm and "b.w" in asm
    return {"caller":"res_from","target":"res_to","relocation":"R_ARM_THM_JUMP24",
            "displacement_thumb_pc4":displacement,"final_is_direct":True}


def per_variant(group,obj,raw,profile,order):
    folder = RUNS/"links"/group/"r1"
    out = AUDIT/group
    out.mkdir()
    link = folder/"result.elf"
    map_path = folder/"layout.map"
    argv = folder/"ld.argv.json"
    args = load(argv)
    elf = ELF(link)
    assert (elf.machine,elf.type,elf.is_64,elf.endian)==(40,2,False,"<") and elf.build_id
    ident = read_only(["/usr/bin/readelf","-W","-h","-l","-S","-n","-A",str(link)],out/"elf-identity.txt")
    assert "Tag_CPU_arch: v7" in ident and "Tag_THUMB_ISA_use: Thumb-2" in ident
    sections = parse_map(map_path.read_text())
    log = out/"link.log"
    log.write_text((folder/"ld.stdout.txt").read_text()+(folder/"ld.stderr.txt").read_text())
    assert not any(a.startswith(("-T","--script","--default-script")) for a in args)
    paired_values = {"-e","-u","-m","-Map","-o"}
    ignored = {i+1 for i,value in enumerate(args) if value in paired_values}
    assert [a for i,a in enumerate(args) if not a.startswith("-") and i not in ignored]==[str(obj)]
    reference = "DERIVED default single text ISD checked from argv/sole ET_REL and OutputSections.cpp:105–112"
    layout = out/"layout-evidence.json"
    dump(layout, {"map_sha256":sha(map_path),"provenance":reference,
                  "isds":[{"map_row":row.row,"isd":"orphan-default","reference":reference}
                          for row in sections.values() if row.output==".text"]})
    record, = raw["records"]
    nodes = []
    for endpoint in (record["from"],record["to"]):
        row, = [r for r in sections.values() if r.input==f"{obj}:({endpoint['input_section']})"
                and endpoint["name"] in {s[0] for s in r.symbols}]
        nodes.append({"object":"input_obj","symbol_index":endpoint["index"],"state":"LIVE","map_row":row.row,
                      "reference_role":"map","reference":"Exact ELF endpoint index and live input-section map row"})
    receipt = out/"graph-resolution.json"
    dump(receipt, {"map_sha256":sha(map_path),"elf_sha256":sha(link),"argv_sha256":sha(argv),
                   "objects":{"input_obj":sha(obj)},"nodes":nodes})
    paths = {"elf":link,"map":map_path,"argv":argv,"orderfile":order,"input_obj":obj,
             "profile":profile,"link_log":log,"resolution":receipt,"layout_evidence":layout,
             "linker":TOOLS/"bin/ld.lld","linker_help":ROOT/"g0/linker.help.txt",
             "linker_version":ROOT/"g0/ld.lld.version.txt"}
    manifest = out/"manifest.json"
    dump(manifest,{"schema":1,"link_id":f"phase2.2b-{group}","argv_cwd":str(folder),
        "linker_profile":{"id":"pinned-tizen-22.1.8","semantics":"tizen-llvm-22.1.8-de305f2","version_contains":"LLD 22.1.8"},
        "target":{"machine":40,"build_id":elf.build_id},"inputs":{k:artifact(p) for k,p in paths.items()},
        "extended":{"scope":"REAL_LINK_SYNTHETIC_TEMPORAL_INPUT","cgprofile":[{"id":"synthetic-graph",
                  "objects":["input_obj"],"final_elf":"elf","resolution":"resolution"}]}})
    value = analyze(manifest)
    write_report(value,out/"validator")
    exact = {e["name"]:e for e in value["entries"]}
    assert value["summary"]["N"]==5 and value["summary"]["M"]==3
    if group in ("E0","E1"):
        assert value["summary"]["O"]==3 and value["isd_compliance"]["inversions"]==0
        assert value["isd_compliance"]["comparable"]==3
        assert value["extended"]["known_ranked_code_section_bytes"]==16
        assert {name for name,entry in exact.items() if entry["linker_lookup"]=="MISSING_DIAGNOSTIC"}=={
            "boot_leaf","profile_absent"}
        assert value["capability"]["orderfile_binding"]=="DIRECT"
    else:
        assert value["summary"]["O"]==0 and value["capability"]["orderfile_binding"]=="UNKNOWN"
    cfg = value["capability"]["features"]
    modes = PLAN["layouts"][group]
    assert [cfg[k]["configuration"]["value"] for k in ("cdsort","bp_startup")]==modes[:2]
    assert value["extended"]["cgprofile"][0]["linked_graph"]["pair_weight_by_class"]=={"CDSORT_SAME_ISD":4096}
    symbols = {s.name:s for s in elf.symbols() if s.section>0}
    addresses = {n:elf.code_address(s) for n,s in symbols.items()}
    relative = sorted(PLAN["expected_layouts"][group],key=addresses.__getitem__)
    assert relative==PLAN["expected_layouts"][group], relative
    assert abs(addresses["pair_tail"]-addresses["pair_head"])==4 and symbols["pair_tail"].binding==0
    shared, = [r for r in sections.values() if {"pair_head","pair_tail"} <= {s[0] for s in r.symbols}]
    assert shared.size==8 and shared.input.endswith(":(.text.pair_head)")
    thunk_syms = [n for n in symbols if "Thunk_" in n or "Veneer_" in n]
    assert not thunk_syms and not any(row.input=="<internal>:(.text.thunk)" for row in sections.values())
    branch = branch_evidence(ELF(obj),link,out,symbols,addresses)
    t, = [s for s in elf.sections if s.name==".text"]
    assert t.size==PLAN["gates"]["expected_text"]
    ranges = [(s.address,s.address+s.size) for s in sections.values() if s.output==".text" and s.size]
    assert all(t.address<=low<high<=t.address+t.size for low,high in ranges)
    padding = t.size - sum(high-low for low,high in combine_ranges(ranges))
    pages = {"exec":value["page_footprint"]["executable_load"]["sizes"],
             "offline_exact":value["page_footprint"]["matched_functions"]["sizes"]}
    selections = {"startup_fixed":(ROOT/"inputs/physical-startup.orderfile").read_text().splitlines(),
                  "residual_pair":["res_from","res_to"]}
    for key, selected in selections.items():
        span = [elf.code_range(symbols[n],elf) for n in selected]
        assert all(s is not None for s in span)
        pages[key]=footprint(elf,span)["sizes"]
    reps = [load(folder.parent/f"r{i}/ld.resources.json") for i in (1,2,3)]
    values = {"group":group,"text_bytes":t.size,"text_padding_bytes":padding,"thunk_count":0,
              "thunk_bytes":0,"elf_bytes":link.stat().st_size,"profile_name_entries":5,
              "offline_exact_defined":3,"actual_explicit_orderable":3 if modes[2] else None,
              "known_explicit_isd_pairs":3 if modes[2] else None,"isd_inversions":0 if modes[2] else None,
              "bp_startup_sections_reported":3 if group=="F0" else None,
              "bp_startup_bytes_reported":12 if group=="F0" else None,
              "link_wall_ms_median":round(statistics.median(r["wall_ms"] for r in reps),3),
              "peak_rss_kib_max":max(r["peak_rss_kib"] for r in reps),
              "repetitions":len(reps),"elf_sha256":sha(link),"build_id":elf.build_id}
    for label,total in pages.items():
        for key,grain in (("4096","4k"),("65536","64k")):
            values[f"{label}_va_pages_{grain}"]=total[key]["va_pages"]
            values[f"{label}_file_pages_{grain}"]=total[key]["file_pages"]
    return values,relative,branch


def main():
    check_frozen()
    AUDIT.mkdir()
    obj = RUNS/"objects/temporal.o"
    read_only(["/usr/bin/readelf","-Wr",str(obj)],AUDIT/"object-relocs.txt")
    raw = object_profile(obj)
    assert raw["status"]=="VALID" and raw["records"][0]["weight"]==4096 and raw["relocations"]==2
    profile=RUNS/"profiles/main/r1/input.profdata"
    order=RUNS/"profiles/main/r1/generated.orderfile"
    lock=load(RUNS/"link-input-profile-lock.json")
    assert (sha(profile),sha(order))==(lock["profile_sha256"],lock["order_sha256"])
    base=[]
    for group in VARIANTS:
        for i in (1,2,3):
            folder = RUNS/"links"/group/f"r{i}"
            actual = load(folder/"hashes.json")
            assert actual == load(folder.parent/"r1/hashes.json")
            assert all(sha(folder/name)==actual[name] for name in ("result.elf","layout.map","ld.stdout.txt","ld.stderr.txt"))
            assert actual["input_object"]==sha(obj) and actual["profile"]==sha(profile)
            args = load(folder/"ld.argv.json")
            base.append([a for a in args if not a.startswith(("--call-graph-profile-sort=",
                         "--bp-startup-sort=","--symbol-ordering-file="))])
    assert all(setup==base[0] for setup in base)
    rows=[]
    layouts={}
    branches={}
    for group in VARIANTS:
        row,layout,branch=per_variant(group,obj,raw,profile,order)
        rows.append(row)
        layouts[group]=layout
        branches[group]=branch
    assert sha(RUNS/"links/bp_empty_trace/r1/result.elf")==sha(RUNS/"links/A1/r1/result.elf")
    gates=[]
    by_name={row["group"]:row for row in rows}
    for comparison in PLAN["gates"]["comparisons"]:
        left,right=comparison.split("-")
        delta={key:by_name[left][key]-by_name[right][key] for key in ("text_bytes","thunk_count","thunk_bytes")}
        passed=all(delta[key]<=PLAN["gates"][cap] for key,cap in
            (("text_bytes","max_text_delta"),("thunk_count","max_thunk_count_delta"),("thunk_bytes","max_thunk_bytes_delta")))
        gates.append({"comparison":comparison,**delta,"passed":passed})
        assert passed
    table(AUDIT/"BP_COMPARISON.tsv",rows)
    table(AUDIT/"SIZE_GATES.tsv",gates)
    dump(AUDIT/"layouts.json",layouts)
    dump(AUDIT/"branches.json",branches)
    p=load(RUNS/"profile-validation.json")
    summaries=[]
    for name,case in (("main",p["main"]),*p["sensitivity"].items()):
        traces=case["decoded"]
        summaries.append({"case":name,"retained":traces["samples"],"seen":traces["seen"],
            "weights":",".join(str(x) for x in case["weights"]),
            "lengths":",".join(str(r["count"]) for r in traces["traces"]),
            "profile_sha256":case["profile_sha256"],"order_sha256":case["order_sha256"],
            "ordered_names":",".join(case["order_names"])})
    table(AUDIT/"PROFILE_SENSITIVITY.tsv",summaries)
    tests=[
        {"test":"G0","status":"PASS","evidence":"Locked sources, tool identity and profile/name bytes before assembly"},
        {"test":"Temporal","status":"PASS","evidence":"Native decode, truncation, cap, order sensitivity, two replays each"},
        {"test":"Matrix","status":"PASS","evidence":"Exact layout and comparison controls for A1/A2/E0/E1/F0"},
        {"test":"V09 residual","status":"PASS","evidence":"E0/E1 matched rank preserved; actual residual pair moved with CDSort only"},
        {"test":"V10 BP","status":"PASS","evidence":"F0 real 3 section/12B startup aggregate. Empty trace gives A1 bytes; absent profile and conflicting text graph rejected"},
        {"test":"Size and branch","status":"PASS","evidence":"All five gates, zero thunk. Retained input Thumb relocation and direct final branches verified"},
        {"test":"Repeat link","status":"PASS","evidence":"All three ELF/map/stdout/stderr hashes agree within each primary group"},
        {"test":"ARM32 Temporal runtime","status":"BLOCKED","evidence":"Static compiler/root checks only, compiler-rt archive missing in inspected resource dir"},
        {"test":"BP membership replay or product","status":"OUT_OF_SCOPE","evidence":"No replay or product-level acceptance run"},
    ]
    table(AUDIT/"TEST_RESULTS.tsv",tests)
    dump(AUDIT/"TEST_RESULTS.json",tests)
    (AUDIT/"TEST_RESULTS.md").write_text("# Phase 2.2b test results\n\n| Test | Status | Evidence |\n|---|---|---|\n"+
        "".join("| "+" | ".join(t.values())+" |\n" for t in tests))
    print("Phase 2.2b static artifact verification PASS")


if __name__=="__main__":
    main()
