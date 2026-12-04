#!/usr/bin/env python3
"""Run ARM32 DEV selection and a separate locked Final experiment."""
import argparse
from collections import Counter, defaultdict
import csv
import itertools
import json
import math
from pathlib import Path
import random
import re
import runpy
import shlex
import shutil
import statistics

ROOT=Path(__file__).resolve().parents[2]
COMMON=runpy.run_path(str(ROOT/"benchmark/physical-device.py"))
STATS=runpy.run_path(str(ROOT/"experiments/performance-sprint/direct.py"))
LAYOUT=runpy.run_path(str(ROOT/"experiments/performance-sprint/check-layout.py"))
CODEC="libavcodec.so.62"
FIELDS=(*COMMON["FIELDS"],"post_first_frame_ms")
METRICS=(*STATS["METRICS"],"first_frame_ms","post_first_frame_ms")


def read(path):
    return json.loads(path.read_text())


def stage(args):
    stage=args.output/"private/stage"; stage.mkdir(parents=True)
    layouts=read(args.layouts)
    roles=dict(x.split("=",1) for x in args.variant)
    assert set(roles)<=set("ABCDGON") and roles["A"]=="a" and len(roles)>=2
    v={}
    for key,label in roles.items():
        folder=stage/"ffmpeg"/key
        folder.mkdir(parents=True)
        if label=="a":
            lib=args.baseline/"usr/lib"
            source=lib/CODEC
            for p in sorted(lib.glob("*.so.*")):
                shutil.copy2(p,folder/p.name)
            shutil.copy2(args.baseline/"usr/bin/ffmpeg",folder/"ffmpeg")
        else:
            source=Path(layouts[label]["elf"])
            source_rpm=Path(layouts[label]["rpm"])
            assert COMMON["sha"](source_rpm)==layouts[label]["rpm_sha256"]
            assert COMMON["sha"](source)==layouts[label]["elf_sha256"]
            shutil.copy2(source,folder/CODEC)
        v[key]={"ffmpeg":{"dso":COMMON["image"](source)},"label":label,
                "rpm_sha256":layouts[label]["rpm_sha256"]}
        assert COMMON["sha"](source)==layouts[label]["elf_sha256"]
    harness=args.output/"private/harness"
    LAYOUT["unpack"](args.harness,harness)
    shutil.copy2(harness/"usr/bin/orderfile-bench",stage/"orderfile-bench")
    shim=harness/"usr/lib/orderfile-tools/frame-clock.so"
    if shim.is_file():
        shutil.copy2(shim,stage/"frame-clock.so")
    (stage/"media").mkdir()
    hashes={}
    sizes={}
    for key in ("start","long"):
        source=args.media/f"{args.kind}-{key}.h264"
        name=key+".m2v"
        shutil.copy2(source,stage/"media"/name)
        hashes[name]={"sha256":COMMON["sha"](source),"bytes":source.stat().st_size}
        sizes[key]=(60,320,192) if args.kind=="final" and key=="start" else (
            (192,1280,720) if args.kind=="final" else ((48,320,192) if key=="start" else (192,640,384)))
    manifest={"variants":v,"media":hashes,"geometry":sizes,"stage_sha256":{
        str(path.relative_to(stage)):COMMON["sha"](path) for path in sorted(stage.rglob("*")) if path.is_file()},
        "kind":args.kind,"harness":{"rpm_sha256":COMMON["sha"](args.harness),"shim":shim.is_file()}}
    COMMON["dump"](args.output/"ARTIFACT_MANIFEST.json",manifest)


class Native(COMMON["Device"]):
    marker=False

    def ffmpeg(self,variant,media,frames,output,progress=None):
        lib=f"{self.root}/stage/ffmpeg"
        cmd=[COMMON["LOADER"],"--library-path",f"{lib}/{variant}:{lib}/A"]
        if self.marker:
            cmd+=["--preload",f"{self.root}/stage/frame-clock.so"]
        cmd += [f"{lib}/A/ffmpeg","-nostdin","-v","error","-threads","1","-f","h264","-i",
                f"{self.root}/stage/media/{media}","-map","0:v:0"]
        if frames:
            cmd+=["-frames:v",str(frames)]
        if progress:
            cmd+=["-progress",progress]
        cmd+=["-pix_fmt","yuv420p","-threads","1","-c:v","rawvideo","-f","rawvideo","-y",output]
        return shlex.join(cmd)

    def run_one(self,phase,key,block,order,position,variant,manifest):
        row=super().run_one(phase,key,block,order,position,variant,manifest)
        row["post_first_frame_ms"]="NOT_MEASURED"
        if self.marker and row["valid"]:
            raw=(self.raw/f"{phase}-{key}-{block}-{position}-{variant}.log").read_text()
            begin=re.findall(r"^bench_start_ns (\d+)$",raw,re.M)
            first=re.findall(r"^first-frame-clock (\d+)$",raw,re.M)
            measure=re.findall(r"^metrics (\d+) ",raw,re.M)
            if len(begin)==len(first)==len(measure)==1 and 0<int(first[0])-int(begin[0])<int(measure[0]):
                row["first_frame_ms"]=(int(first[0])-int(begin[0]))/1e6
                row["post_first_frame_ms"]=int(measure[0])/1e6-row["first_frame_ms"]
            else:
                row["valid"]=0
                row["reason"]="INVALID_FIRST_FRAME_MARKER"
        return row


def oracle(dev, manifest):
    evidence={}
    initial_marker=dev.marker
    for test in ("start","long"):
        frames,width,height=manifest["geometry"][test]
        rows={}
        for role,identity in manifest["variants"].items():
            dest=dev.root+"/oracle.i420"
            data,rc=dev.shell("LD_DEBUG=libs "+dev.ffmpeg(role,test+".m2v",None,dest)+" 2>&1",timeout=160)
            (dev.raw/f"oracle-{test}-{role}.log").write_text(data)
            assert rc==0 and (not initial_marker or len(re.findall(r"^first-frame-clock \d+$",data,re.M))==1)
            loaded=re.findall(r"calling init:\s+(\S+)",data)
            assert [p for p in loaded if p.endswith("/"+CODEC)]==[f"{dev.root}/stage/ffmpeg/{role}/{CODEC}"]
            number,check=dev.ok(f"stat -c %s {dest} && sha256sum {dest} && rm -- {dest}").splitlines()
            assert int(number)==frames*width*height*3//2
            rows[role]={"frames":frames,"sha256":check.split()[0],"loaded_elf_sha256":identity["ffmpeg"]["dso"]["sha256"],
                        "dependency_paths":[p.replace(dev.root,"$ISOLATED") for p in loaded if not p.endswith("/"+CODEC)]}
        assert len({row["sha256"] for row in rows.values()})==1
        assert all(set(row["dependency_paths"])==set(rows["A"]["dependency_paths"]) for row in rows.values())
        evidence[test]=rows
    return {"checks":evidence,"frame_clock_active":dev.marker,"status":"PASS"}


def perm_cycle(labels):
    if len(labels)<=3:
        return ["".join(v) for v in itertools.permutations(labels)]
    if len(labels)==4:
        return ["".join(labels[(i+j)%4] for j in (0,1,3,2)) for i in range(4)]
    assert len(labels)==5
    forward=["".join(labels[(i+j)%5] for j in (0,1,4,2,3)) for i in range(5)]
    return forward+[value[::-1] for value in forward]


def balanced(labels,blocks,seed):
    cycle=perm_cycle(labels)
    assert blocks%len(cycle)==0
    ranks=cycle*(blocks//len(cycle))
    rng=random.Random(seed)
    rng.shuffle(ranks)
    return ranks


def collect_memory(dev,manifest):
    samples={}
    frames,*_=manifest["geometry"]["long"]
    for role in manifest["variants"]:
        rows=[]
        for rep in range(1,4):
            cmd=dev.ffmpeg(role,"long.m2v",frames,"/dev/null")
            readout,rc=dev.shell(f'{cmd} >/dev/null 2>&1 & pid=$!; sleep 0.25; cat /proc/$pid/smaps 2>&1; wait "$pid"',
                                 timeout=160)
            (dev.raw/f"memory-{role}-{rep}.log").write_text(readout)
            path=f"{dev.root}/stage/ffmpeg/{role}/{CODEC}"
            active=False
            values=defaultdict(list)
            for line in readout.splitlines():
                if re.match(r"^[0-9a-f]+-[0-9a-f]+ ",line):
                    cols=line.split(); active=cols[1]=="r-xp" and cols[-1]==path
                elif active and (item:=re.match(r"(Rss|Pss):\s+(\d+) kB",line)):
                    values[item[1]].append(int(item[2]))
            rows.append({"status":"PASS","rss_kib":sum(values["Rss"]),"pss_kib":sum(values["Pss"])}
                        if not rc and values["Rss"] and values["Pss"] else {"status":"UNAVAILABLE"})
        samples[role]=rows
    return {"scope":"untimed executable mappings, snapshot after 250 ms","samples":samples}


def pilot_count(rows,labels,condition):
    grouped=defaultdict(dict)
    for r in rows:
        if r["scenario"]==condition and r["valid"]:
            grouped[r["block"]][r["variant"]]=r["wall_ms"]
    valid=[v for v in grouped.values() if len(v)==len(labels)]
    assert len(valid)>=2,f"insufficient pilot coverage for {condition}"
    test="N" if "N" in labels else "O"
    percs=[100*(r[test]-r["G"])/r["G"] for r in valid]
    sd=statistics.stdev(percs)
    unit=len(perm_cycle(labels))
    floor=6 if condition=="steady" else 12
    ceiling=12 if condition=="steady" else 24
    blocks=min(ceiling,max(floor,math.ceil((1.96*sd/3)**2)))
    return math.ceil(blocks/unit)*unit,sd,len(valid)


def run(args):
    manifest=read(args.output/"ARTIFACT_MANIFEST.json")
    lock=read(args.lock)
    assert lock["stage_manifest_sha256"]==COMMON["sha"](args.output/"ARTIFACT_MANIFEST.json")
    assert lock["case"]==manifest["kind"]
    assert not (args.output/"RAW.csv").exists() and re.fullmatch(r"/[A-Za-z0-9_/-]+",args.storage) and ".." not in args.storage
    if manifest["kind"]=="final":
        check=read(args.review)
        assert check["status"]=="CLEARED" and check["lock_sha256"]==COMMON["sha"](args.lock)
        assert check["board_source_sha256"]==COMMON["sha"](Path(__file__))
    labels=sorted(manifest["variants"])
    frame_count=manifest["geometry"]["long"][0]
    scenarios={"cold":(0,"cold","start",1),"warm":(0,"warm","start",1),"steady":(0,"warm","long",frame_count)}
    COMMON["Device"].run_one.__globals__["SCENARIOS"]=scenarios
    target=Native(args.serial,args.output,args.storage.rstrip("/"))
    target.marker = manifest["harness"]["shim"]
    try:
        target.preflight()
        target.deploy(manifest)
        if target.marker:
            try:
                initial=oracle(target,manifest)
            except (AssertionError,RuntimeError) as exc:
                # Both marker and fallback admission happen before any timed work.
                COMMON["dump"](args.output/"FRAME_CLOCK_PREFLIGHT.json",{"status":"NOT_MEASURED","failure":type(exc).__name__})
                target.ok(f"rm -f -- {target.root}/oracle.i420")
                target.marker=False
                initial=oracle(target,manifest)
        else:
            initial=oracle(target,manifest)
        COMMON["dump"](args.output/"FUNCTIONAL.json",initial)
        with (args.output/"RAW.csv").open("w",newline="") as fd:
            writer=csv.DictWriter(fd,FIELDS,lineterminator="\n")
            writer.writeheader()
            pilots=[]
            if "fixed_blocks" in lock:
                specified=lock["fixed_blocks"]
                assert manifest["kind"]=="final" and set(specified)==set(scenarios)
                assert all(type(n) is int and n>0 and n%len(perm_cycle(labels))==0 for n in specified.values())
                decisions={key:(n,None,0) for key,n in specified.items()}
            elif manifest["kind"]=="final":
                for key in scenarios:
                    for i,perm in enumerate(perm_cycle(labels)[:3],1):
                        for pos,role in enumerate(perm,1):
                            row=target.run_one("pilot",key,i,perm,pos,role,manifest)
                            writer.writerow(row); fd.flush(); pilots.append(row)
                decisions={key:pilot_count(pilots,labels,key) for key in scenarios}
            else:
                n=8 if len(labels)==4 else 6
                decisions={key:(n,None,0) for key in scenarios}
            plan={key:{"blocks":n,"pilot_paired_sd_pct":sd,"pilot_complete_blocks":count,
                        "schedule":balanced(labels,n,lock["seed"]+i)}
                  for i,(key,(n,sd,count)) in enumerate(decisions.items())}
            COMMON["dump"](args.output/"MEASUREMENT_LOCK.json",plan)
            for key,value in plan.items():
                for i,perm in enumerate(value["schedule"],1):
                    for pos,role in enumerate(perm,1):
                        writer.writerow(target.run_one("formal",key,i,perm,pos,role,manifest)); fd.flush()
        COMMON["dump"](args.output/"MEMORY.json",collect_memory(target,manifest))
    finally:
        target.cleanup()


def analyze(args):
    manifest=read(args.output/"ARTIFACT_MANIFEST.json")
    plan=read(args.output/"MEASUREMENT_LOCK.json")
    labels=set(manifest["variants"])
    seen=defaultdict(list)
    trials=defaultdict(Counter)
    with (args.output/"RAW.csv").open() as f:
        for row in csv.DictReader(f):
            trials[(row["phase"],row["scenario"])][row["valid"]]+=1
            if row["phase"]=="formal":
                seen[row["scenario"],row["block"]].append(row)
    table={}
    comparisons=([("O","A"),("G","A"),("O","G")] if "N" not in labels else
                 [("G","A"),("O","A"),("N","A"),("N","G"),("N","O")]) if "G" in labels else [
                    (key,"B") for key in sorted(labels-{"A","B"})]+[("B","A")]
    if {"A","B","G","N","O"}<=labels:
        comparisons += [("B","A"),("B","G"),("O","B"),("N","B")]
    for scene,setting in plan.items():
        complete=[]
        for j,order in enumerate(setting["schedule"],1):
            group=seen[(scene,str(j))]
            assert [(r["variant"],r["permutation"],int(r["position"])) for r in group]==[
                    (v,order,i) for i,v in enumerate(order,1)]
            if len(group)==len(labels) and all(r["valid"]=="1" for r in group):
                complete.append({row["variant"]:row for row in group})
        summary={}
        for test,ref in comparisons:
            result={}
            for metric in METRICS:
                pairs=[(block[test],block[ref]) for block in complete
                       if all(block[v][metric] not in ("","NOT_MEASURED","UNKNOWN") for v in (test,ref))]
                item=STATS["direct"](pairs,metric)
                if item:
                    item["test_median"]=item.pop("bp")
                    item["reference_median"]=item.pop("google")
                    item["test_wins"]=item.pop("bp_wins")
                    item["test_losses"]=item.pop("bp_losses")
                    if len(pairs)!=setting["blocks"] and metric=="wall_ms":
                        item["wall_noninferiority"]="INCONCLUSIVE_INCOMPLETE_SCHEDULE"
                result[metric]=item
            summary[f"{test}_vs_{ref}"]=result
        table[scene]={"complete_blocks":len(complete),"planned_blocks":setting["blocks"],"comparisons":summary}
    COMMON["dump"](args.output/"ANALYSIS.json",{"statistics":table,"counts":{
        f"{phase}-{scene}":dict(values) for (phase,scene),values in trials.items()},
        "roles":{k:v["label"] for k,v in manifest["variants"].items()}})


def main():
    p=argparse.ArgumentParser()
    subs=p.add_subparsers(dest="command",required=True)
    build,invoke,results=[subs.add_parser(v) for v in ("stage","run","analyze")]
    for sub in (build,invoke,results):
        sub.add_argument("--output",type=Path,required=True)
    for name in ("layouts","baseline","media","harness"):
        build.add_argument("--"+name,type=Path,required=True)
    build.add_argument("--variant",action="append",required=True)
    build.add_argument("--kind",choices=("dev","final"),required=True)
    invoke.add_argument("--lock",type=Path,required=True); invoke.add_argument("--review",type=Path)
    invoke.add_argument("--serial",required=True); invoke.add_argument("--storage",required=True)
    args=p.parse_args()
    for key,value in vars(args).items():
        if isinstance(value,Path):
            setattr(args,key,value.resolve())
    {"stage":stage,"run":run,"analyze":analyze}[args.command](args)

if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Do not disable the experiment verification gates")
    main()
