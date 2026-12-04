#!/usr/bin/env python3
"""Admit actual GBS relinks and score independent DEV phase pages."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"workflow/generic"))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from arm_gate import compare, arm_attributes, states_for_file
from core import Inputs, verify_generation
from dependencies import dependency_lock
from flow import CODEC, MARKER, FlowProfile, host_evidence, verify_native_profiles
from identity import functions, image, parse_map
from provenance import artifact, descriptor, need, read, sha, write
from replay import abi, layout, places
from temporal import traces_from_show

OLD = runpy.run_path(str(ROOT/"experiments/performance-sprint/check-layout.py"))


def footprint(elf, names):
    definitions = functions(elf,names)
    ranges = [next(iter(definitions[n])) for n in names if len(definitions[n])==1]
    return {str(v):len({i for _,at,size in ranges for i in range(at//v,(at+size-1)//v+1)}) for v in (4096,65536)}


def dev_prefix(capture, tool, elf):
    names = set()
    profile = read(capture)
    need(profile["mode"]=="n" and len(profile["records"])==2,"DEV capture lane invalid")
    for row in profile["records"]:
        need(row["scene"]=="dev-start","profile outside DEV")
        raw = artifact(capture.parent,row["timed_raw"])
        ids, traces = traces_from_show(subprocess.check_output(
            [tool,"show","--binary-ids","--temporal-profile-traces",raw],text=True))
        need(ids==[row["build_id"]] and len(traces)==1 and traces[0][1].count(MARKER)==1,"invalid DEV Temporal marker")
        sequence = traces[0][1]
        names.update(x.rsplit(";",1)[-1] for x in sequence[:sequence.index(MARKER)])
    defs=functions(elf,names)
    return {n for n in names if len(defs[n])==1},sorted(n for n in names if not defs[n]),sorted(n for n in names if len(defs[n])>1)


def sections(mapping):
    out=defaultdict(list)
    for row in parse_map(mapping.read_text()).values():
        if row.output in {".text",".init",".fini"} and row.size and not row.input.startswith("<internal>:"):
            out[row.input].append((row.output,row.address,row.size))
    return out


def qemu_oracle(sysroot, baseline, variant, clips, root):
    base = baseline/"usr/lib"
    hashes = {}
    for name,nframes,width,height in (("train-a",24,160,96),("train-b",18,160,96),("dev-start",48,320,192)):
        outputs = {}
        for role,libs in (("baseline",str(base)),("candidate",f"{variant}:{base}")):
            outfile=root/f"{name}.{role}.i420"
            cmd = ["qemu-arm-static","-cpu","cortex-a15","-L",sysroot,"-E",f"LD_LIBRARY_PATH={libs}",
                   "-E","LD_DEBUG=libs",baseline/"usr/bin/ffmpeg","-nostdin","-v","error","-threads","1",
                   "-f","h264","-i",clips/(name+".h264"),"-map","0:v:0","-pix_fmt","yuv420p","-threads","1",
                   "-c:v","rawvideo","-f","rawvideo","-y",outfile]
            run=subprocess.run(cmd,text=True,check=True,capture_output=True)
            (root/f"{name}.{role}.loader.log").write_text(run.stderr)
            matches=re.findall(r"calling init:\s+(\S+/libavcodec\.so\.62)",run.stderr)
            need(len(matches)==1 and Path(matches[0]).resolve()==((base if role=="baseline" else variant)/CODEC).resolve(),
                 "QEMU loaded the wrong codec")
            need(outfile.stat().st_size==nframes*width*height*3//2,"oracle frame count mismatch")
            outputs[role]=sha(outfile)
        need(outputs["baseline"]==outputs["candidate"],"independent QEMU pixel mismatch")
        hashes[name]={"frames":nframes,"sha256":outputs["candidate"]}
    return hashes


def main():
    p=argparse.ArgumentParser()
    for k in ("lane","orders","baseline","media","sysroot","output"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--dev",type=Path,help="Optional independently collected Temporal DEV startup trace")
    p.add_argument("--candidate",required=True)
    args=p.parse_args()
    for key,value in vars(args).items():
        if isinstance(value,Path):
            setattr(args,key,value.resolve())
    data=Inputs(args.orders/"manifest.json",FlowProfile)
    bundle=args.orders/args.candidate
    receipt,_=verify_generation(bundle,data,dependency_lock(data))
    need(receipt["candidate"]==args.candidate,"unbound publication")
    verify_native_profiles(args.orders,receipt)
    order=bundle/"generation/release.order"
    names=order.read_text().splitlines()
    rpms={key:next((args.lane/"rpms").glob(pattern)) for key,pattern in
          (("baseline","*-baseline-*.rpm"),("candidate","*-candidate-*.rpm"),("evidence","orderfile-layout-[0-9]*.rpm"))}
    extracted=args.output/"extracted"
    for role,rpm in rpms.items():
        OLD["unpack"](rpm,extracted/role)
    ev=extracted/"evidence/usr/share/orderfile-layout"
    need(sha(ev/"startup.order")==sha(order),"actual link order differs from publication")
    need(OLD["closure"](data.closure)==OLD["closure"](ev/"candidate-link.tar",sha(order)),
         "actual link closure or options differ from frozen Release")
    root=args.output/"links"
    for role, case in (("baseline","baseline"),("candidate","ordered")):
        folder=root/case
        folder.mkdir(parents=True)
        lib=extracted/role/"usr/lib"/f"orderfile-{role}"/CODEC
        (folder/CODEC).symlink_to(lib)
        (folder/"link.map").symlink_to(ev/f"{role}.map")
        need(arm_attributes(lib,"readelf")["Tag_THUMB_ISA_use"]=="Thumb-2","unexpected instruction mode")
        image(lib,3)
    before, after=root/"baseline",root/"ordered"
    need(sha(before/CODEC)==sha(data.release["elf"])==sha(args.baseline/"usr/lib"/CODEC),"Baseline replay differs")
    need(abi(before/CODEC,"readelf")==abi(after/CODEC,"readelf"),"dynamic ABI changed")
    rows=(bundle/"generation/identity.tsv").read_text().splitlines()[1:]
    names_all={v[1] for line in rows if (v:=line.split("\t"))[2] in ("INCLUDED","MATCHED_UNRANKED","TRAINING_INLINE_TO_RELEASE_OUTLINE_VERIFIED")}
    need(len(names_all)>=len(names) and set(names)<=names_all,"unverified explicit rank")
    need(states_for_file(before/CODEC,names_all)==states_for_file(after/CODEC,names_all),"Thumb identity state changed")
    placed=layout(root,CODEC,names,"readelf")
    arm=compare((before/CODEC,before/"link.map"),(after/CODEC,after/"link.map"),names,"readelf")
    dev_pages={"status":"NOT_MEASURED"}
    if args.dev is not None:
        dev,missing,ambiguous=dev_prefix(args.dev,data.profdata,before/CODEC)
        need(dev and not ambiguous,"DEV identity ambiguous")
        dev_pages={"baseline":footprint(before/CODEC,dev),"candidate":footprint(after/CODEC,dev),
                   "outline_identities":len(dev),"absent_release_outlines":missing}
    mapping_before,mapping_after=(sections(case/"link.map") for case in (before,after))
    need(set(mapping_before)==set(mapping_after),"live input section identities changed")
    need(Counter((key,area,size) for key,spans in mapping_before.items() for area,_,size in spans)==
         Counter((key,area,size) for key,spans in mapping_after.items() for area,_,size in spans),
         "live input-section size or region changed")
    places(before,CODEC,sorted(names_all))
    places(after,CODEC,sorted(names_all))
    unranked=sorted(names_all-set(names))
    matches_before=places(before,CODEC,unranked)
    matches_after=places(after,CODEC,unranked)
    sorted_map=sorted((key,section,addr,size) for key,spans in mapping_after.items() for section,addr,size in spans)
    timing = {k:int(v) for k,v in (r.split("=") for r in (ev/"link-timing.txt").read_text().splitlines())}
    oracle=qemu_oracle(args.sysroot,args.baseline,after,args.media,args.output)
    write(args.output/"ADMISSION.json",{"candidate":args.candidate,"functional":oracle,"layout":placed,"arm":arm,
        "profile_coverage":read(bundle/"generation/coverage.json"),"rpm":{k:descriptor(v)|{"bytes":v.stat().st_size} for k,v in rpms.items()},
        "build_id":image(after/CODEC,3)[0],"candidate_elf_sha256":sha(after/CODEC),"link_timing":timing,
        "complete_identity_set_pages":{"baseline":footprint(before/CODEC,names_all),"candidate":footprint(after/CODEC,names_all)},
        "dev_phase_pages":dev_pages,
        "actual_layout_sha256":sha_string(sorted_map),"matched_unranked_changed_addresses":
            sum(a!=b for a,b in zip(matches_before,matches_after,strict=True))})


def sha_string(data):
    from provenance import digest
    return digest(data)

if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Do not disable the experiment verification gates")
    main()
