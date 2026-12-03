#!/usr/bin/env python3
"""Validate the fresh LLVM Temporal order and run the bounded FFmpeg Release comparison."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
import shutil
import subprocess
import sys
import time

from preflight import PHASE3, check, read, sha
from run_h1 import check_inputs, context, write_json
from audit_h1 import abi_extra, load_layout, summarize_size
from verify_qemu import UTIL_SHA, codec_path, oracle
from audit_rank_names import original_objects
from simulate import Fixture, Placement, interval_bytes, write_tsv
from elf import ELF

sys.path.insert(0,str(PHASE3/"evidence/3.2b1"))
from map_identity import parse_order

HERE = Path(__file__).resolve().parent
ARCHIVE = PHASE3 / "evidence"


def ordered_names(path):
    names = [line for line in path.read_text().splitlines() if line and not line.startswith("#")]
    check(len(set(names)) == len(names) and all(not any(c.isspace() for c in n) for n in names),
          "invalid or duplicate LLVM Orderfile names")
    return names


def verify_frozen_layout(group, actual, frozen):
    for artifact in ("result.elf", "layout.map"):
        check(actual.get(artifact) == frozen[artifact],
              f"{group}: fixed-input byte regression failed for {artifact}")


def rank_evidence(inputs, baseline, rows, names):
    """Prove each name via ET_REL offset, frozen Map input span, and final ELF."""
    final = defaultdict(list)
    definitions = defaultdict(list)
    by_label = {r.input: r for r in rows}
    for symbol in baseline.symbols(wanted=names):
        if symbol.type == 2 and symbol.size > 0 and 0 < symbol.section < len(baseline.sections):
            if baseline.sections[symbol.section].name == ".text":
                final[symbol.name].append((baseline.code_address(symbol), symbol.size))
    for token, (path, expected) in inputs.items():
        check(sha(path) == expected, "original ET_REL hash mismatch")
        obj = ELF(path)
        for symbol in obj.symbols(wanted=names) or []:
            if symbol.type != 2 or symbol.size <= 0 or not 0 < symbol.section < len(obj.sections):
                continue
            section = obj.sections[symbol.section]
            label = f"{token}:({section.name})"
            if label in by_label:
                row = by_label[label]
                offset = obj.code_address(symbol)
                if offset + symbol.size <= row.size and final[symbol.name] == [(row.address + offset, symbol.size)]:
                    definitions[symbol.name].append((label, offset, symbol.size))
        obj.data.close()
    return definitions


def coverage(training_elf, universe, accepted):
    candidates = defaultdict(set)
    for s in training_elf.symbols(wanted=set(universe)):
        if s.type == 2 and s.size > 0 and 0 < s.section < len(training_elf.sections):
            address = training_elf.code_address(s)
            candidates[s.name].add((address, address + s.size))
    known = {name: next(iter(ranges)) for name, ranges in candidates.items() if len(ranges) == 1}
    a, b = interval_bytes(known.values()), interval_bytes(span for n, span in known.items() if n in accepted)
    matched = len(set(universe) & accepted)
    check(100*matched >= 90*len(universe) and 100*b >= 90*a > 0, "original 90% admission gate failed")
    return {"exact_names":matched,"observed_names":len(universe),"known_training_bytes":a,
            "mapped_training_bytes":b, "unknown_size_names":len(universe)-len(known)}


def select(work, base_elf, old_rows, inputs, *, audit_existing=False):
    policy = read(ARCHIVE/"3.2b2a/g0.json")
    profile = read(work/"profile-receipt.json")
    source = (work/"build/src").resolve()
    check(all(sha(source/name)==digest for name,digest in read(work/"g0.json")["training_input_sha256"].items()),
          "training source changed since G0")
    train = read(work/"rebuild-receipt.json")
    collected = work/"collection"
    check(profile["status"] == train["status"] == "PASS" and train["recompiled_count"] == 93 and
          train["reused_direct_objects"] == 17 and sha(collected/"canonical.profdata") == profile["indexed_profile_sha256"]
          and sha(collected/"canonical.order") == profile["orderfile_sha256"], "missing genuine new training collection")
    native = ordered_names(collected/"canonical.order")
    startup = ordered_names(collected/"startup.order")
    markers = set(policy["excluded_markers"])
    inline = set(policy["excluded_inline_only"])
    check(markers | inline <= set(native), "original PoC identity exclusions drifted")
    universe = [s for s in native if s not in markers]
    bindings = rank_evidence(inputs, base_elf, old_rows, set(universe))
    unresolved = {n for n in universe if len(bindings[n]) != 1}
    check(unresolved == inline and all(not bindings[s] for s in inline),
          "unanticipated unresolved or ambiguous symbol; no automatic rewriting")
    final = [n for n in universe if n not in unresolved]
    check(len({bindings[n][0][0] for n in final}) == len(final), "two ranks refer to the same section")
    check(set(startup) - inline == set(ordered_names(ARCHIVE/"3.2b2a/startup-symbols.txt")),
          "fixed startup function set changed")
    training = ELF(work/"build/libavcodec/libavcodec.so.62")
    check(training.build_id == profile["dso_build_id"], "fresh training DSO/trace Build ID mismatch")
    whole = coverage(training, universe, set(final))
    early = coverage(training, startup, set(final))
    # Binding exact names against the fresh training ET_REL identifies the originating TU
    # even when addr2line leads to an inlined header instead of the compilation unit.
    train_definitions = defaultdict(set)
    wanted = set(universe)
    for token in train["direct_dso_objects"]:
        path = work/"build"/token
        expected = train["candidate_object_sha256"].get(token, train["baseline_input_sha256"][token])
        check(sha(path)==expected,"fresh training object hash changed")
        obj = ELF(path)
        for sym in obj.symbols(wanted=wanted) or []:
            if sym.type==2 and sym.size>0 and 0<sym.section<len(obj.sections) and obj.sections[sym.section].flags&4:
                train_definitions[sym.name].add(token)
        obj.data.close()
    source_for = {name:source for source,name in parse_order(collected/"canonical.order")}
    exclusions = {}
    proof_path = ARCHIVE/"3.2b1r/mapping/aligned-canonical-attribution.tsv"
    with proof_path.open() as stream:
        for row in csv.DictReader(stream,delimiter="\t"):
            if row["profile_linkage_name"] in inline:
                check(row["classification"]=="RELEASE_INLINE_INSTANCE","inline exclusion proof unavailable")
                exclusions[row["profile_linkage_name"]]=row["release_object"]
    check(set(exclusions)==inline,"incomplete original inline-only evidence")
    entries=[("symbol","profile_source","training_object","release_object","disposition","evidence")]
    same = 0
    for name in native:
        declared=source_for[name]
        if name in markers:
            entries.append((name,declared or "NOT_RECORDED","NOT_APPLICABLE","NOT_APPLICABLE","EXCLUDED","DECODE_PHASE_MARKER"))
            continue
        if name in inline:
            obj=exclusions[name]
            check(Path(declared).with_suffix(".o").as_posix()==obj and obj in inputs,
                  "inline-only source no longer binds to its original Release TU")
            entries.append((name,declared,"|".join(sorted(train_definitions[name])) or "UNKNOWN",obj,
                            "EXCLUDED","RELEASE_INLINE_INSTANCE_NO_OUT_OF_LINE_SECTION"))
            continue
        target=bindings[name][0][0].rsplit(":(",1)[0]
        check(not declared or Path(declared).with_suffix(".o").as_posix()==target,"profile TU disagrees with Release ET_REL")
        observed = train_definitions[name]
        if observed == {target}:
            status = "UNIQUE_SAME_TU"
            same += 1
        else:
            check(not observed, "fresh training and Release TU definitions disagree")
            status = "EXACT_RELEASE_NAME_TRAINING_TU_UNKNOWN"
        entries.append((name,declared or "NOT_RECORDED","|".join(sorted(observed)) or "UNKNOWN",target,"INCLUDED",status))
    order = work/"ffmpeg.order"
    content="\n".join(final)+"\n"
    if audit_existing:
        check(order.read_text()==content,"retained generated order differs from fresh training selection")
    else:
        with order.open("x") as f:
            f.write(content)
    write_tsv(work/"symbol-identity.tsv",entries)
    write_json(work/"identity.json", {"status":"PASS","fresh_training_profile_sha256": profile["indexed_profile_sha256"],
              "fresh_native_order_sha256":profile["orderfile_sha256"],"ffmpeg_order_sha256":sha(order),
              "training_build_id":profile["dso_build_id"],"entire_trace":whole,"pre_first_frame":early,
              "function_rank_count":len(final),"excluded_marker_count":len(markers),
              "excluded_verified_inline_only_count":len(inline),"exact_ET_REL_ELF_Map_binding":len(final),
              "unique_same_TU":same,"included_training_TU_UNKNOWN":len(final)-same})
    return order, {n:bindings[n][0] for n in final}


def link(cfg, files, base, argv, original_slots, dest, order):
    check_inputs(files)
    check(all(not p.exists() and not p.is_symlink() for p in original_slots),"occupied original transient output slots")
    dest.mkdir()
    write_json(dest/"ld.argv.json", argv)
    lim = cfg["limits"]
    cmd = ["/usr/bin/taskset","-c",str(cfg["cpu"]),"/usr/bin/prlimit",f"--as={lim['vsize_limit_kib']*1024}",
           "/usr/bin/time","-f","%M","-o",str(dest/"rss.txt"),"/usr/bin/timeout","--kill-after=2s",
           str(lim["wall_seconds_per_link"]),*cfg["tool_wrapper"],*argv]
    write_json(dest/"command.json", {"cwd":cfg["cwd"],"argv":cmd})
    begin = time.monotonic_ns()
    with (dest/"ld.stdout.txt").open("wb") as out, (dest/"ld.stderr.txt").open("wb") as err:
        rc = subprocess.run(cmd,cwd=cfg["cwd"],stdout=out,stderr=err,
                            env={"LC_ALL":"C","PATH":"/usr/bin:/bin"})
    wall = (time.monotonic_ns()-begin)/1e6
    for p in original_slots:
        if p.is_file():
            shutil.move(p, dest/p.name)
    check(rc.returncode == 0 and not (dest/"ld.stderr.txt").stat().st_size, "link failure or warning")
    rss = int((dest/"rss.txt").read_text())
    check(rss <= lim["peak_rss_kib_per_link"],"Release link RSS over budget")
    check((dest/"ld.stdout.txt").read_bytes() == (base/"ld.stdout.txt").read_bytes(),"linker consumed different inputs")
    deps = (dest/"link.d").read_text().replace("\\\n"," ").splitlines()[0].split(":",1)[1].split()
    paths = {str((Path(cfg["cwd"])/name).resolve()) for name in deps}
    expected_paths = set(read(base/"dependency-paths.json"))
    if order is not None:
        expected_paths.add(str(order))
    check(paths == expected_paths,"non-orderfile dependency difference")
    check_inputs(files)
    hashes = {n:sha(dest/n) for n in ("result.elf","layout.map","link.d","ld.stderr.txt","ld.stdout.txt","ld.argv.json")}
    return {"wall_ms":wall,"peak_rss_kib":rss,"hashes":hashes,"returncode":rc.returncode,
            "expected_orderfile_dependency":order is not None}


def validate(art, group, dest, argv, probe, cfg, retained, isd_rows):
    rebound = argv.copy()
    rebound[argv.index("-o")+1] = str(dest/"result.elf")
    map_index = next(i for i,arg in enumerate(argv) if arg.startswith("--Map="))
    rebound[map_index] = f"--Map={dest/'layout.map'}"
    write_json(dest/"validator-argv.json", rebound)
    receipt = dest/"isd.json"
    explanation = "Phase 3.1 frozen input closure, no SECTIONS override for default .text"
    write_json(receipt, {"map_sha256":sha(dest/"layout.map"),"provenance":explanation,
                        "isds":[{"map_row":i,"isd":"default-.text","reference":explanation} for i in sorted(isd_rows)]})
    paths = {"elf":dest/"result.elf","map":dest/"layout.map","argv":dest/"validator-argv.json",
             "orderfile":probe,"link_log":dest/"ld.stderr.txt","layout_evidence":receipt,
             "linker":Path(cfg["tool_wrapper"][-1]),"linker_version":retained/"g0/lld.version.txt",
             "linker_help":retained/"g0/lld.help.txt"}
    manifest = dest/"validator-manifest.json"
    write_json(manifest, {"schema":1,"link_id":group,"target":{"machine":40,"build_id":art.build_id},
                          "argv_cwd":cfg["cwd"],"linker_profile":{"id":"ffmpeg-llvm-workflow",
                          "semantics":"tizen-llvm-22.1.8-de305f2"},
                          "inputs":{k:{"path":str(p),"sha256":sha(p)} for k,p in paths.items()}})
    subprocess.run([sys.executable,"-B",str(PHASE3.parent/"phase2/validator/validate.py"),
                    "--manifest",str(manifest),"--out",str(dest/"validator")],check=True,timeout=60)
    report = read(dest/"validator/report.json")
    cdsort = report["capability"]["features"]["cdsort"]
    return {"summary":report["summary"], "cdsort_configuration":cdsort["configuration"],
            "cdsort_support":cdsort["support"],
            "artifacts":{p.name:sha(p) for p in (dest/"validator").iterdir()}}


def audit(group, dest, retained, cfg, argv, order, bindings, reference, fixture, inputs, prior, arm):
    target, rows, text = load_layout(dest)
    ref_rows, ref_unwind, ref_abi = reference
    elf, sections, _ = target
    by_label = {r.input:r for r in rows}
    check(len(rows)==len(by_label)==4564 and {(r.input,r.size,r.alignment) for r in rows} ==
          {(r.input,r.size,r.alignment) for r in ref_rows},"Release section identity changed")
    accepted = order is not None
    if accepted:
        names = ordered_names(order)
        check([r.input for r in rows[:len(names)]] == [bindings[n][0] for n in names],
              "generated symbol order not expressed in the actual ELF input sections")
        symbols = defaultdict(list)
        for s in elf.symbols(wanted=set(names)):
            if s.type == 2 and 0 < s.section < len(elf.sections):
                symbols[s.name].append((elf.code_address(s),s.size))
        check(all(symbols[n]==[(by_label[label].address+offset,width)]
                  for n,(label,offset,width) in bindings.items()), "final symbol identity drift")
    probe = order if accepted else dest.parents[2]/"ffmpeg.order"
    validation = validate(elf,group,dest,argv,probe,cfg,retained,{by_label[v[0]].row for v in bindings.values()})
    check(validation["summary"]["M"] == len(bindings), "Validator exact match gate failed")
    prior.AUDIT = arm.AUDIT = dest
    (dest/group).mkdir()
    prior.read_run = arm.read_run = lambda _:dest
    tail = next(r for r in sections.values() if r.input=="<internal>:(.text.thunk)")
    pad = text.size - sum(r.size for r in rows) - tail.size
    check(len(elf.exec_segments)==1 and pad>=0,"unexpected executable placement")
    fixture.meta[group] = {"exec_segment":elf.exec_segments[0]}
    metrics = fixture.metrics(Placement(tuple(by_label[r.input].address for r in ref_rows),
                                        pad,tail.address,text.size),group)
    names = [(s.name,elf.code_address(s),s.size,bool(s.value&1)) for s in elf.symbols()
             if s.type==2 and tail.address<=elf.code_address(s)<tail.address+tail.size]
    check(sum(r[2] for r in names)==tail.size,"unaccounted thunk bytes")
    write_tsv(dest/group/"thunks.tsv",[("name","address","size","thumb"),*names])
    branch = arm.branch_receipts(group,target,inputs)
    table, coverage = arm.unwind_rows(target)
    check(coverage == ref_unwind and branch["known_range_only_thunks"]==0,"ARM Unwind or range thunk gate")
    check({**prior.abi(group),**abi_extra(dest/"result.elf")} == ref_abi,"Release ABI changed")
    return {"metrics":metrics,"size":summarize_size(target,text,branch,table,dest),
            "abi_equal":True,"unwind_equal_sections":len(coverage),"range_only_thunks":0,
            "interworking_sites":branch["sites"],"applied_ranks":len(bindings) if accepted else 0,
            "validator":validation}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ("retained","baseline","work","training","held-out","harness"):
        cli.add_argument("--"+k, type=Path,required=True)
    cli.add_argument("--audit-existing",action="store_true",help="verify and evaluate the already completed three links without relinking")
    args=cli.parse_args()
    retained,e1,work,training,held,harness=(p.resolve() for p in
        (args.retained,args.baseline,args.work,args.training,args.held_out,args.harness))
    sys.path.insert(0,str(retained))
    import audit_pair as prior
    import audit_arm as arm
    cfg, files, e1_argv, order_idx, _, outputs=context(retained,e1)
    g0=read(work/"g0.json")
    check(g0["status"]=="PASS" and g0["frozen_policy_sha256"]==sha(HERE/"g0.json"),"missing training G0")
    baseline=retained/"links/R-A1/r1"
    a1=read(retained/"g0/R-A1.argv.json")
    check(a1==read(baseline/"ld.argv.json"),"baseline original argv changed")
    off=e1_argv.copy()
    del off[order_idx]
    off[off.index("--call-graph-profile-sort=cdsort")]="--call-graph-profile-sort=none"
    check(off==a1,"original E1 control is incompatible")
    objects=original_objects(retained)
    a1_layout,rows,_=load_layout(baseline)
    order,bindings=select(work,a1_layout[0],rows,objects,audit_existing=args.audit_existing)
    # Phase 3.3b numeric section IDs are defined by the E1 Map's address order.
    # A1's row ordering is a different permutation, even though its section set is identical.
    _,e1_rows,_=load_layout(e1/"r1")
    comparator=work/("release-audit" if args.audit_existing else "release")
    comparator.mkdir()
    fixture=Fixture(ARCHIVE/"3.3b")
    prior.AUDIT=comparator
    (comparator/"original-A1").mkdir()
    prior.read_run=lambda _:baseline
    _,ref_unwind=arm.unwind_rows(a1_layout)
    ref_abi={**prior.abi("original-A1"),**abi_extra(baseline/"result.elf")}
    ref=(e1_rows,ref_unwind,ref_abi)
    original_bytes=read(ARCHIVE/"3.2b2b/repeatability.json")
    util=Path(cfg["cwd"])/"libavutil/libavutil.so.60"
    check(sha(util)==UTIL_SHA,"frozen libavutil mismatch")
    src={name:path for name,(path,_) in objects.items()}
    previous = read(work/"release-results.json") if args.audit_existing else None
    results={}
    arms=(("baseline",None,False,"R-A1"),("orderfile",order,False,"R-E0"),("orderfile_cdsort",order,True,"R-E1"))
    for group, selected, cdsort, ref_name in arms:
        argv=a1.copy()
        if cdsort:
            argv[argv.index("--call-graph-profile-sort=none")]="--call-graph-profile-sort=cdsort"
        if selected is not None:
            argv.append(f"--symbol-ordering-file={selected}")
        plot=comparator/group
        plot.mkdir()
        dest=plot/"r1"
        if previous:
            linked=previous[group]["link"]
            source=work/"release"/group/"r1"
            dest.mkdir()
            for name,digest in linked["hashes"].items():
                path=source/name
                check(sha(path)==digest,"retained fresh link evidence changed")
                (dest/name).symlink_to(path)
            check(read(dest/"ld.argv.json")==argv,"retained fresh link argv changed")
        else:
            linked=link(cfg,files,baseline,argv,outputs,dest,selected)
        verify_frozen_layout(ref_name, linked["hashes"], original_bytes[ref_name][0]["hashes"])
        metrics=audit(group,dest,retained,cfg,argv,selected,bindings,ref,fixture,src,prior,arm)
        loaded=codec_path(plot,group,dest/"result.elf")
        oracle(Path(cfg["sysroot"]),util,harness,training,held,loaded,plot)
        oracle_path = plot/"oracle-frames.tsv"
        oracle_path.write_text(oracle_path.read_text().replace("R-H1_sha256","actual_sha256",1))
        metrics.update({"evidence":"FRESH_LINK", "oracle":read(plot/"qemu-oracle.json"),"link":linked,"cdsort_on":cdsort,
                        "historical_elf_byte_match":True,"historical_map_byte_match":True})
        if results:
            check(metrics["metrics"]["text_bytes"]<=results["baseline"]["metrics"]["text_bytes"]
                  and all(metrics["size"][x]<=results["baseline"]["size"][x] for x in ("thunks","thunk_bytes")),
                  "Release .text or thunk gate failed")
        results[group]=metrics
        print(f"{group}: fresh link, {metrics['applied_ranks']} explicit ranks, 142/142 QEMU frames", flush=True)
    a2=retained/"links/R-A2/r1"
    a2_history=original_bytes["R-A2"]
    for index,record in enumerate(a2_history,1):
        run=a2.parent/f"r{index}"
        check(all(sha(run/n)==h for n,h in record["hashes"].items()),"R-A2 archived link bytes changed")
    control=comparator/"cdsort_control"/"r1"
    control.mkdir(parents=True)
    for name in ("result.elf","layout.map","ld.argv.json","ld.stderr.txt"):
        (control/name).symlink_to(a2/name)
    retained_control=audit("cdsort_control",control,retained,cfg,read(a2/"ld.argv.json"),None,bindings,ref,fixture,src,prior,arm)
    retained_qemu=read(ARCHIVE/"3.2b2b/oracle/oracle-results.json")
    check(retained_qemu["groups"]["R-A2"]["loaded_dso_sha256"]==sha(a2/"result.elf"),"retained A2 oracle ELF changed")
    retained_control.update({"evidence":"HASH_VERIFIED_RETAINED_CONTROL","cdsort_on":True,
                             "oracle":{"total_frames":sum(a["frames"] for a in retained_qemu["groups"]["R-A2"]["cases"].values())},
                             "historical_elf_byte_match":True,"historical_map_byte_match":True})
    results["cdsort_control"]=retained_control
    write_json(work/"release-results.json",results)

if __name__=="__main__":
    main()
