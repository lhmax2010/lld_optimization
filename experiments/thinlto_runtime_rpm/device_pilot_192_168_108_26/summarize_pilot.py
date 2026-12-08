#!/usr/bin/env python3
"""Summarize bounded real ARM pilot; no device access or inference from QEMU."""
import csv
import json
from pathlib import Path
import statistics
import importlib.util

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent
spec=importlib.util.spec_from_file_location("prior_device_analyzer",PARENT/"benchmark/analyze_device.py")
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
PACKAGES=("libwebp","libpng","json-c")
METRICS=("wall_ns","user_us","sys_us","cpu_total_us","minor_faults","major_faults","throughput_iterations_per_second")
MEMORY=("lib_Rss_kib","lib_Pss_kib","lib_Private_Dirty_kib","lib_Shared_Clean_kib",
        "lib_SwapPss_kib","lib_code_rss_kib","lib_code_pss_kib",
        "process_Rss_kib","process_Pss_kib","process_Private_Dirty_kib","process_SwapPss_kib")
rows=[]; blocks=[]; details={}

def add_metric(package,scope,metric,baseline,candidate):
    a=statistics.median(baseline);b=statistics.median(candidate)
    rows.append({"package":package,"scope":scope,"metric":metric,"baseline_median":a,"candidate_median":b,
                 "delta":b-a,"change_percent":100*(b-a)/a if a else None,
                 "baseline_min":min(baseline),"baseline_max":max(baseline),
                 "candidate_min":min(candidate),"candidate_max":max(candidate),
                 "n_per_variant":len(baseline)})

for package in PACKAGES:
    timing_dir=HERE/"raw/device-results"/(package+"-timing")
    memory_dir=HERE/"raw/device-results"/(package+"-memory")
    timing=[json.loads(x) for x in (timing_dir/"timing.jsonl").read_text().splitlines()]
    if len(timing)!=40 or {v:sum(x["variant"]==v for x in timing) for v in ("baseline","thinlto")}!={"baseline":20,"thinlto":20}:
        raise ValueError(f"incomplete timing: {package}")
    if len({x["result"]["checksum"] for x in timing})!=1:raise ValueError(f"output mismatch: {package}")
    per_variant={v:[x for x in timing if x["variant"]==v] for v in ("baseline","thinlto")}
    for block in range(1,11):
        b=[x for x in timing if x["block"]==block]
        expected=("baseline","thinlto","thinlto","baseline") if block%2 else ("thinlto","baseline","baseline","thinlto")
        if tuple(x["variant"] for x in sorted(b,key=lambda x:x["slot"]))!=expected:
            raise ValueError(f"bad order: {package} block {block}")
        a=statistics.mean(x["result"]["wall_ns"] for x in b if x["variant"]=="baseline")
        c=statistics.mean(x["result"]["wall_ns"] for x in b if x["variant"]=="thinlto")
        blocks.append({"package":package,"block":block,"baseline_mean_wall_ns":a,"candidate_mean_wall_ns":c,
                       "delta_percent":100*(c-a)/a})
    for metric in METRICS:
        def values(variant):
            result=[]
            for x in per_variant[variant]:
                y=x["result"]
                if metric=="cpu_total_us":value=y["user_us"]+y["sys_us"]
                elif metric=="throughput_iterations_per_second":value=y["iterations"]*1e9/y["wall_ns"]
                else:value=y[metric]
                result.append(value)
            return result
        add_metric(package,"timing",metric,values("baseline"),values("thinlto"))
    memory=list(csv.DictReader((HERE/"analysis"/package/"memory.csv").open()))
    if len(memory)!=6:raise ValueError(f"incomplete memory: {package}")
    for metric in MEMORY:
        def values(variant):
            return [int(x[metric]) for x in memory if x["variant"]==variant]
        add_metric(package,"main_library_mapping" if metric.startswith("lib_") else "whole_process",
                   metric,values("baseline"),values("thinlto"))
    if package=="libwebp":
        for variant in ("baseline","thinlto"):
            for round_no in range(1,4):
                sample=memory_dir/f"memory-{round_no}-{variant}/smaps.txt"
                extra=prior.mappings(sample,"libsharpyuv.so")
                row=next(x for x in memory if x["variant"]==variant and int(x["round"])==round_no)
                for field in ("lib_Rss_kib","lib_Pss_kib","lib_Private_Dirty_kib","lib_Shared_Clean_kib",
                              "lib_SwapPss_kib","lib_code_rss_kib","lib_code_pss_kib"):
                    row["package_"+field]=int(row[field])+extra[field]
        for field in ("lib_Rss_kib","lib_Pss_kib","lib_Private_Dirty_kib","lib_Shared_Clean_kib",
                      "lib_SwapPss_kib","lib_code_rss_kib","lib_code_pss_kib"):
            add_metric(package,"libwebp_plus_sharpyuv",field,
                [x["package_"+field] for x in memory if x["variant"]=="baseline"],
                [x["package_"+field] for x in memory if x["variant"]=="thinlto"])
    frequency={};temperature={}
    for variant,data in per_variant.items():
        frequency[variant]=[int((timing_dir/f"freq-{x['block']}-{x['slot']}.txt").read_text()) for x in data]
        temperature[variant]=[int((timing_dir/f"temp-{x['block']}-{x['slot']}.txt").read_text()) for x in data]
    details[package]={"timing_sample_count":{v:len(x) for v,x in per_variant.items()},
                      "memory_sample_count":{v:sum(x["variant"]==v for x in memory) for v in per_variant},
                      "checksum":timing[0]["result"]["checksum"],
                      "candidate_faster_blocks":sum(x["delta_percent"]<0 for x in blocks if x["package"]==package),
                      "frequency_khz":{v:{str(f):fs.count(f) for f in sorted(set(fs))} for v,fs in frequency.items()},
                      "temperature_mC":{v:{"min":min(ts),"median":statistics.median(ts),"max":max(ts)} for v,ts in temperature.items()}}

out=HERE/"analysis"
for name,data in (("metric-comparison.csv",rows),("paired-blocks.csv",blocks)):
    with (out/name).open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=data[0].keys());writer.writeheader();writer.writerows(data)
(out/"pilot-summary.json").write_text(json.dumps(details,indent=2)+"\n")
for package in PACKAGES:
    wall=next(x for x in rows if x["package"]==package and x["metric"]=="wall_ns")
    pss=next(x for x in rows if x["package"]==package and x["metric"]=="lib_Pss_kib" and x["scope"]=="main_library_mapping")
    print(package,"wall_pct",round(wall["change_percent"],3),"main_lib_pss_delta_kib",pss["delta"])
