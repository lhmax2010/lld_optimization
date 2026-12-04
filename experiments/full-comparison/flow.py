#!/usr/bin/env python3
"""Two collectors, native generators and common fail-closed publication."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import statistics
import shutil
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"workflow/generic"))
from capture import observe_profile
from core import Inputs, ORDER_FILES, SCHEMA, verify_generation
from dependencies import dependency_lock
from identity import ELF, functions, owned_functions, owned_rows, project
from inline_proofs import EXCLUDED, PROMOTED, prove
from provenance import artifact, command, descriptor, digest, need, publish, sha, write
from temporal import generate, traces_from_show
from arm_gate import states_for_file

CODEC = "libavcodec.so.62"
MARKER = "av_orderfile_first_frame_marker"
OPTIONS = {"n0": 0, "n1": None, "n2-16": 16384, "n2-32": 32768, "n3-32": 32768}


def host_evidence(root):
    return root/"usr/share/ffmpeg-evidence"


def side(root):
    support = runpy.run_path(str(ROOT/"workflow/arm-workflow.py"))
    return support["Workflow"].side(SimpleNamespace(evidence=lambda mode:host_evidence(root), library=CODEC),"codec")


def input_manifest(args):
    training, release = (side(x) for x in (args.training,args.release))
    release["closure"] = descriptor(host_evidence(args.release)/"link-inputs.tar")
    objects = {role:str(host_evidence(root)) for role,root in (("training",args.training),("release",args.release))}
    tools = json.loads(args.tool_config.read_text())["tools"]
    return {"schema":SCHEMA,"dso_name":CODEC,"strategy":"google" if args.collector=="g" else "llvm-bp",
            "training":training,"release":release,"profile":{"collector":args.collector,
            "capture":descriptor(args.capture),"objdump":descriptor(Path(tools["ld.lld"]["path"]).with_name("llvm-objdump"))},
            "tools":{"llvm_profdata":tools["llvm-profdata"],"lld":tools["ld.lld"]},
            "identity_proofs":{f"{role}_{key}":value for role,folder in objects.items()
                               for key,value in (("root",folder),("dwarf_root",(Path(folder)/"build-cwd.txt").read_text().strip()))}}


def instrument_sites(tool, path):
    # The normalized ARM32 LR at entry must equal the address following a real BL/BLX
    # instruction to the verified instrumentation hook. Elf symbol fallback is disallowed.
    text = command([tool,"-d","--no-show-raw-insn",path]).stdout
    hook = re.compile(r"^\s*([0-9a-f]+):\s+blx?\s+[^\n]*<__cyg_profile_func_enter_bare(?:@plt)?>", re.M)
    sites = {int(v,16):int(v,16)+4 for v in hook.findall(text)}
    need(sites,"no disassembled ARM entry hook sites")
    return sites


def entry_sequences(tool, build, paths):
    started = time.monotonic()
    elf = ELF(build["elf"])
    sites = instrument_sites(tool,build["elf"])
    elf_functions = [sym for sym in elf.symbols() if sym.type==2 and sym.size and 0<sym.section<len(elf.sections)
                     and elf.sections[sym.section].flags&4]
    ranges = [(elf.code_address(s),elf.code_address(s)+s.size,s.name,s.value&1) for s in elf_functions]
    owned = owned_functions(build,{s.name for s in elf_functions})[1]
    elapsed_symbols = time.monotonic()-started
    traces, info = [], []
    for path, record in paths:
        parse_start = time.monotonic()
        lines = path.read_text().splitlines()
        tag,pid,bias_raw,count,dropped,phase,bid = lines[0].split()
        bias = int(bias_raw,16)
        need(tag=="ENTRYv1" and int(pid)==record["pid"] and bid==elf.build_id and bias>0 and bias%4096==0
             and int(count)==len(lines)-2 and int(count)>0 and dropped=="0" and phase=="1" and lines[-1]=="END 0",
             "Entry raw header, build id, completeness or phase differs")
        parsed = [line.split() for line in lines[1:-1]]
        parse_time = time.monotonic()-parse_start
        symbolize_start = time.monotonic()
        symbols, phases, offsets = [], [], set()
        for j, (ordinal,p,pc_hex,off_hex) in enumerate(parsed):
            pc,offset = int(pc_hex,16),int(off_hex,16)
            call = offset - 4
            need(int(ordinal)==j and p in ("0","1") and (pc&~1)-bias==offset and offset not in offsets
                 and sites.get(call)==offset and any(start<=call<offset<=start+size for start,_,size in elf.exec_segments),
                 f"invalid/repeated verified entry call site on ordinal {j}")
            offsets.add(offset)
            names = {(lo,hi,name,s) for lo,hi,name,s in ranges if lo<=call<offset<=hi and s==(pc&1)}
            need(len(names)==1,f"entry instruction has ambiguous function ownership on ordinal {j}")
            _,_,name,_=next(iter(names))
            definitions = owned[name]
            need(len(definitions)==1,f"entry name {name} lacks exact ET_REL and Map ownership")
            symbol = next(iter(definitions))[2][0]+";"+name
            if symbol not in symbols:
                symbols.append(symbol)
                phases.append(int(p))
        traces.append((1,symbols))
        info.append({"scene":record["scene"],"repeat":record["repeat"],"raw_sha256":sha(path),
                 "entry_offsets":len(offsets),"unique_identities":len(symbols),"before_first_frame":phases.count(0),
                 "build_id":bid,"offset_origin":"normalized Thumb LR minus verified ELF load bias",
                 "dropped":0,"parse_seconds":parse_time,"symbolize_seconds":time.monotonic()-symbolize_start,
                 "byte_size":path.stat().st_size,
                 "load_bias":hex(bias),"process_pid":int(pid),"phase_counts":[phases.count(i) for i in (0,1)]})
    elf.data.close()
    return traces, {"collection":info, "disassembly_and_map_seconds":elapsed_symbols}


class FlowProfile:
    def __init__(self, root, data, training):
        self.collector = data["collector"]
        self.capture = artifact(root,data["capture"])
        self.objdump = artifact(root,data["objdump"])
        self.training = training
        receipt = json.loads(self.capture.read_text())
        self.records = receipt["records"]
        need(receipt["mode"]==self.collector and len(self.records)==4,"unadmitted TRAIN receipt")
        need({(r["scene"],r["repeat"]) for r in self.records}=={(s,i) for s in ("train-a","train-b") for i in (1,2)}
             and len({r["pid"] for r in self.records})==4,"duplicate identity or process in TRAIN")
        self.files = {"capture":self.capture,"objdump":self.objdump,"adapter_source":Path(__file__).resolve()}
        if "strategy_adapter" in data:
            self.files["strategy_adapter"] = artifact(root,data["strategy_adapter"])
        self.paths = []
        for i,row in enumerate(self.records):
            raw = artifact(self.capture.parent,row["timed_raw"])
            need(row["elf_sha256"]==sha(training["elf"]) and row["build_id"]==training["build_id"],
                 "capture ELF identity mismatch")
            self.paths.append((raw,row))
            self.files[f"raw:{i}"]=raw
        need(len({p for p,_ in self.paths})==4,"raw capture reused")


def acquire(data, directory):
    pr = data.profile
    start = time.monotonic()
    if pr.collector=="g":
        traces, report = entry_sequences(pr.objdump,pr.training,pr.paths)
        return None,traces,None,None,{**report,"processing_seconds":time.monotonic()-start}
    raw = [observe_profile(data.profdata,p,pr.training["build_id"]) for p,_ in pr.paths]
    need(all(weight==1 and row.count(MARKER)==1 and row.index(MARKER)>0 for weight,row in raw),
         "missing or ambiguous actual first-frame phase marker")
    prefixes = [(w,row[:row.index(MARKER)]) for w,row in raw]
    shortened = []
    for i,((p,_), (_,names)) in enumerate(zip(pr.paths,prefixes,strict=True)):
        sliced = directory/f"short-{i}.profdata"
        merge(data.profdata,sliced,len(names),[(1,names)],[p],pr.training["build_id"])
        shortened.append(sliced)
    full = directory/"full.profdata"
    phase = directory/"phase.profdata"
    merge(data.profdata,full,max(len(seq) for _,seq in raw),raw,[p for p,_ in pr.paths],pr.training["build_id"])
    merge(data.profdata,phase,max(len(seq) for _,seq in prefixes),prefixes,shortened,pr.training["build_id"])
    metrics={"full_profile_sha256":sha(full),"phase_profile_sha256":sha(phase),
        "processing_seconds":time.monotonic()-start,
        "collection":[{"scene":r["scene"],"repeat":r["repeat"],"raw_sha256":sha(p),
                       "unique_identities":len(raw[i][1]),"before_first_frame":len(prefixes[i][1]),
                       "first_frame_marker_position":len(prefixes[i][1])+1,"entry_offsets":None,
                       "dropped":"NOT_EXPOSED_BY_TEMPORAL","byte_size":p.stat().st_size}
                      for i,(p,r) in enumerate(pr.paths)]}
    return full,raw,phase,prefixes,metrics


def merge(tool,out,limit,expected,inputs,bid):
    command([tool,"merge","--num-threads=1",f"--temporal-profile-trace-reservoir-size={len(expected)}",
             f"--temporal-profile-max-trace-length={limit}","-o",out,*inputs])
    need(traces_from_show(command([tool,"show","--binary-ids","--temporal-profile-traces",out]).stdout)
         == ([bid],expected),"native merge failed to preserve proven trace boundaries")


def stable(data,profile,traces,strategy,folder,tag):
    path = folder/f"{tag}.native.order"
    result, receipt = generate(data.profdata,profile,traces,strategy,path,seed=193)
    again, checked = generate(data.profdata,profile,traces,strategy,folder/f"{tag}.repeat.order",seed=557)
    need(result==again and receipt==checked,"generator repeatability gate")
    return path,result,receipt


def align(n,a):
    need(a and a&(a-1)==0,"LLD input alignment is not a power of two")
    return (n+a-1)&-a


def budgets(data, release_names, phase_order, prefixes, limit):
    own = owned_functions(data.release,set(release_names))[1]
    map_rows = {row.input:row for rows in owned_rows(data.release).values() for _,row in rows}
    sections = {name:map_rows[next(iter(own[name]))[7]] for name in release_names}
    text = data.release["sections"][".text"][0]
    def details(name):
        r = sections[name]
        return {"input_section":r.input,"size":r.size,"alignment":r.alignment}
    def footprint(seq):
        seen = set()
        at = text
        for n in seq:
            r = sections[n]
            if r.input not in seen:
                at = align(at,r.alignment)+r.size
                seen.add(r.input)
        return at-text
    ranks = defaultdict(list)
    for _,sequence in prefixes:
        for index,identity in enumerate(sequence):
            rank = index/max(len(sequence)-1,1)
            ranks[identity.rsplit(";",1)[-1]].append(rank)
    basis = {}
    for pos,name in enumerate(phase_order):
        need(name in ranks,"phase member not found in verified prefix")
        found = ranks[name]
        basis[name] = {"occurrence_fraction":len(found)/len(prefixes),
                       "median_normalized_first_rank":statistics.median(found),
                       "rank_spread":max(found)-min(found), "bp_rank":pos+1, **details(name)}
    priority = sorted(phase_order,key=lambda n:(-basis[n]["occurrence_fraction"],
            basis[n]["median_normalized_first_rank"],basis[n]["rank_spread"],basis[n]["bp_rank"],n))
    chosen = set()
    for candidate in priority:
        test = chosen|{candidate}
        if footprint([n for n in phase_order if n in test])<=limit:
            chosen = test
    ordered = [n for n in phase_order if n in chosen]
    need(ordered,"budget cannot hold any proven section")
    return ordered,{"budget_bytes":limit,"modeled_bytes":footprint(ordered),"phase_candidates":basis,"selected":ordered}


def generate_flow(args):
    root = args.output
    root.mkdir()
    manifest = root/"manifest.json"
    write(manifest,input_manifest(args))
    request = Inputs(manifest,FlowProfile)
    lock = dependency_lock(request)
    result = root/"generation"
    with TemporaryDirectory(dir=root,prefix=".generation-") as tmp:
        scratch=Path(tmp)
        full,traces,phase,prefixes,capture=acquire(request,scratch)
        generator_start=time.monotonic()
        original,order,method=stable(request,full,traces,request.strategy,scratch,"full")
        excluded_markers=order.count(MARKER)
        need(excluded_markers==(args.collector=="n"),"explicit Training-only phase marker exclusion differs")
        filtered=[n for n in order if n!=MARKER]
        _, first,_=project(filtered,request.training,request.release)
        proofs=prove(request,first)
        names,rows,coverage=project(filtered,request.training,request.release,proofs)
        rejected=set(coverage["categories"])-{"INCLUDED",EXCLUDED,PROMOTED}
        need(names and not rejected,f"unresolved full identity projection {rejected}: {[r for r in rows if r[2] in rejected]}")
        original_states=states_for_file(request.training["elf"],set(names))
        final_states=states_for_file(request.release["elf"],set(names))
        need(original_states==final_states and set(final_states)==set(names),"ARM/Thumb identity state mismatch")
        publication={}
        variants={"g" if args.collector=="g" else "n0":(names,None)}
        if args.collector=="n":
            phase_native,phase_ranks,phase_generator=stable(request,phase,prefixes,"llvm-bp",scratch,"phase")
            phase_names,phase_rows,phase_coverage=project(phase_ranks,request.training,request.release,proofs)
            need(set(phase_names)<=set(names) and set(phase_coverage["categories"])<={"INCLUDED",EXCLUDED,PROMOTED},
                 "prefixes introduced unproven identities")
            for label,limit in OPTIONS.items():
                if label=="n0":
                    continue
                chosen,budget=(phase_names,{"full_phase":True,"selected":phase_names}) if limit is None else budgets(
                    request,names,phase_names,prefixes,limit)
                chosen_set=set(chosen)
                placement=chosen if label=="n3-32" else chosen+[n for n in names if n not in chosen_set]
                variants[label]=(placement,budget)
            capture["full_trace_phase_rank_identity_count"]=len(phase_ranks)
            capture["phase_native_order_sha256"]=sha(phase_native)
            capture["phase_generator"]=phase_generator
        need(dependency_lock(Inputs(manifest,FlowProfile))==lock,"generation lock changed")
        if args.collector=="n":
            profiles=scratch/"published-profiles"
            profiles.mkdir()
            for source,name,field in ((full,"temporal.profdata","full_profile_sha256"),
                                      (phase,"startup.profdata","phase_profile_sha256")):
                shutil.copyfile(source,profiles/name)
                need(sha(profiles/name)==capture[field],"verified native profile copy differs")
            capture["published_native_profiles"]={"temporal.profdata":capture["full_profile_sha256"],
                                                  "startup.profdata":capture["phase_profile_sha256"]}
            profiles.rename(root/"profiles")
        for name,(ordered,budget) in variants.items():
            variant_out=root/name
            variant_out.mkdir()
            staged=scratch/name
            staged.mkdir()
            token=uuid4().hex
            write(variant_out/"active.json",{"state":"BUILDING","generation_id":token})
            (staged/"native.order").write_bytes(original.read_bytes())
            (staged/"release.order").write_text("\n".join(ordered)+"\n")
            with (staged/"identity.tsv").open("w") as fd:
                columns=("identity","symbol","result","logical_tu")
                writer=csv.writer(fd,delimiter="\t",lineterminator="\n")
                writer.writerow(columns)
                placed=set(ordered)
                for full_name,sym,state,tu in rows:
                    if sym not in placed and state in ("INCLUDED",PROMOTED):
                        state="MATCHED_UNRANKED"
                    writer.writerow((full_name,sym,state,tu))
            write(staged/"coverage.json",{**coverage,"actual_explicitly_ordered":len(ordered),
                "matched_unranked":len(names)-len(ordered),"excluded_training_only_marker":excluded_markers})
            write(staged/"identity-proofs.json",proofs)
            write(staged/"dependency-lock.json",lock)
            write(staged/"generation.json",{"status":"PASS","generation_id":token,
                "inputs":request.evidence(),"candidate":name,"generator":method,
                "outputs":{key:sha(staged/key) for key in ORDER_FILES},
                "dependency_lock_sha256":sha(staged/"dependency-lock.json"),"budget_audit":budget,
                "profile":capture,"phases":{"processing_seconds":capture["processing_seconds"],
                                             "generation_projection_seconds":time.monotonic()-generator_start}})
            pubsha=sha(staged/"generation.json")
            publish(staged,variant_out/"generation","generation.json")
            write(variant_out/"active.json",{"state":"PUBLISHED","generation_id":token,"generation_sha256":pubsha,
                "dependency_lock_sha256":sha(variant_out/"generation/dependency-lock.json")})
            verify_generation(variant_out,request,lock)
            publication[name]={"release_order_sha256":sha(variant_out/"generation/release.order"),
                               "ranks":len(ordered),"generation_sha256":pubsha}
        write(root/"RESULT.json",{"coverage":coverage,"candidates":publication,"profile":capture})


def verify_native_profiles(root, receipt):
    for name,digest_value in receipt["profile"].get("published_native_profiles",{}).items():
        need(name in {"temporal.profdata","startup.profdata"} and sha(root/"profiles"/name)==digest_value,
             "retained native Profile differs from the generation receipt")


def verify(args):
    data=Inputs(args.root/"manifest.json",FlowProfile)
    receipt,_=verify_generation(args.root/args.candidate,data,dependency_lock(data))
    need(receipt["candidate"]==args.candidate,"candidate publication identity mismatch")
    verify_native_profiles(args.root,receipt)
    print(args.root/args.candidate/"generation/release.order")


def main():
    p=argparse.ArgumentParser()
    s=p.add_subparsers(dest="command",required=True)
    build=s.add_parser("generate")
    build.add_argument("--collector",choices=("n","g"),required=True)
    for name in ("training","release","capture","tool-config","output"):
        build.add_argument("--"+name,type=Path,required=True)
    check=s.add_parser("verify")
    check.add_argument("--root",type=Path,required=True)
    check.add_argument("--candidate",required=True)
    args=p.parse_args()
    for key,value in vars(args).items():
        if isinstance(value,Path):
            setattr(args,key,value.resolve())
    {"generate":generate_flow,"verify":verify}[args.command](args)

if __name__=="__main__":
    main()
