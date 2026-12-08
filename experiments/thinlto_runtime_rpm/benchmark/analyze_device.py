#!/usr/bin/env python3
"""Summarize raw real-device pilot records; never infer results from QEMU files."""
import argparse
import csv
import json
from pathlib import Path
import re
import statistics

LIBS={"libpng":"libpng16.so","json-c":"libjson-c.so","libwebp":"libwebp.so"}
FIELDS=("Rss","Pss","Private_Dirty","Shared_Clean","SwapPss")
HEADER=re.compile(r"^[0-9a-f]+-[0-9a-f]+\s+([r-][w-][x-][ps])\s+\S+\s+\S+\s+\S+\s*(.*)$")


def mappings(path,needle):
    total={key:0 for key in FIELDS}
    code={"Rss":0,"Pss":0}
    selected=False; executable=False; matched=0
    for line in path.read_text(errors="replace").splitlines():
        header=HEADER.match(line)
        if header:
            selected=needle in header.group(2) and "/libs/" in header.group(2)
            executable="x" in header.group(1)
            matched+=int(selected)
            continue
        if not selected: continue
        key,sep,value=line.partition(":")
        if sep and key in total:
            n=int(value.strip().split()[0]); total[key]+=n
            if executable and key in code: code[key]+=n
    return {**{f"lib_{k}_kib":v for k,v in total.items()},
            "lib_code_rss_kib":code["Rss"],"lib_code_pss_kib":code["Pss"],
            "lib_vma_count":matched}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("package",choices=tuple(LIBS))
    ap.add_argument("timing_dir",type=Path)
    ap.add_argument("memory_dir",type=Path)
    ap.add_argument("output_dir",type=Path)
    args=ap.parse_args(); args.output_dir.mkdir(parents=True,exist_ok=True)
    raw=[json.loads(x) for x in (args.timing_dir/"timing.jsonl").read_text().splitlines() if x]
    assert all(x["package"]==args.package and x["variant"] in ("baseline","thinlto") for x in raw)
    counts={v:sum(x["variant"]==v for x in raw) for v in ("baseline","thinlto")}
    if counts!={"baseline":20,"thinlto":20}: raise ValueError(f"incomplete timing blocks: {counts}")
    checksums={x["result"]["checksum"] for x in raw}
    if len(checksums)!=1: raise ValueError("workload output mismatch")
    with (args.output_dir/"timing.csv").open("w",newline="") as f:
        rows=[{"package":x["package"],"block":x["block"],"slot":x["slot"],
               "variant":x["variant"],**x["result"]} for x in raw]
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    memory=[]
    for sample in sorted(args.memory_dir.glob("memory-*-*")):
        if not sample.is_dir():continue
        _,round_s,variant=sample.name.split("-",2)
        smaps=sample/"smaps.txt"; rollup=sample/"smaps_rollup.txt"
        if not smaps.is_file() or not rollup.is_file(): raise ValueError(f"incomplete memory sample {sample}")
        stat_a=(sample/"stat-before.txt").read_text().rsplit(")",1)[1].split()
        stat_b=(sample/"stat-after.txt").read_text().rsplit(")",1)[1].split()
        if stat_a[19]!=stat_b[19]: raise ValueError(f"PID reused during sample: {sample}")
        rec={"round":int(round_s),"variant":variant,**mappings(smaps,LIBS[args.package])}
        for line in rollup.read_text().splitlines():
            key,sep,value=line.partition(":")
            if sep and key in FIELDS: rec[f"process_{key}_kib"]=int(value.strip().split()[0])
        if rec["lib_vma_count"]==0: raise ValueError(f"target library not mapped: {sample}")
        memory.append(rec)
    if {v:sum(x["variant"]==v for x in memory) for v in ("baseline","thinlto")} != {"baseline":3,"thinlto":3}:
        raise ValueError("incomplete memory rounds")
    with (args.output_dir/"memory.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=memory[0].keys());w.writeheader();w.writerows(memory)
    descriptive={}
    for field in ("wall_ns","user_us","sys_us","minor_faults","major_faults"):
        descriptive[field]={}
        for variant in ("baseline","thinlto"):
            vals=[x["result"][field] for x in raw if x["variant"]==variant]
            ordered=sorted(vals)
            descriptive[field][variant]={"n":len(vals),"mean":statistics.mean(vals),
                                         "median":statistics.median(vals),"min":min(vals),
                                         "max":max(vals),"observed_p95":ordered[18]}
        a=descriptive[field]["baseline"]["median"]
        b=descriptive[field]["thinlto"]["median"]
        descriptive[field]["median_delta"]=b-a
        descriptive[field]["median_change_percent"]=100*(b-a)/a if a else None
    (args.output_dir/"descriptive.json").write_text(json.dumps({"package":args.package,
      "scope":"exploratory real-device pilot only; no product non-regression claim",
      "timing":descriptive,"memory_samples":len(memory)},indent=2)+"\n")


if __name__=="__main__":main()
