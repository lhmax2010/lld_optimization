#!/usr/bin/env python3
"""Guarded SDB wrapper for bounded ThinLTO pilot on the single authorized .26."""
import argparse
import json
from pathlib import Path
import subprocess
import time

SERIAL="192.168.108.26:26101"
PRIVATE="/opt/usr/home/owner/media/thinlto-rpm-pilot-a8d3ec5-20261208"
HERE=Path(__file__).resolve().parent

def call(name,cmd,timeout):
    start=time.monotonic()
    proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
    (HERE/"raw"/(name+".txt")).write_bytes(proc.stdout)
    (HERE/"raw"/(name+"-command.json")).write_text(json.dumps({"argv":cmd,"sdb_exit_code":proc.returncode,
        "host_elapsed_seconds":time.monotonic()-start},indent=2)+"\n")
    if proc.returncode:
        raise RuntimeError(f"{name}: SDB exit {proc.returncode}: {proc.stdout[-500:]!r}")

def pull(package,mode):
    dest=HERE/"raw/device-results"/(package+"-"+mode)
    if dest.exists() and any(dest.iterdir()):raise RuntimeError(f"refusing to overwrite {dest}")
    dest.mkdir(parents=True,exist_ok=True)
    call("pull-"+package+"-"+mode,["sdb","-s",SERIAL,"pull",f"{PRIVATE}/results/{package}-{mode}",str(dest)],90)

def main(package):
    for mode,seconds in (("timing",600),("memory",180)):
        remote=(f"cd {PRIVATE} && timeout -k 2 {seconds} /bin/bash run_device.sh {package} "
                f"{PRIVATE}/bundles {PRIVATE}/results/{package}-{mode} {mode}")
        call("run-"+package+"-"+mode,["sdb","-s",SERIAL,"shell",remote],seconds+30)
        pull(package,mode)
        if mode=="timing":
            path=HERE/"raw/device-results"/(package+"-timing")/"timing.jsonl"
            rows=[json.loads(x) for x in path.read_text().splitlines()]
            if len(rows)!=40:raise RuntimeError(f"{package}: {len(rows)} timing rows, expected 40")
            if {v:sum(x["variant"]==v for x in rows) for v in ("baseline","thinlto")}!={"baseline":20,"thinlto":20}:
                raise RuntimeError("unbalanced A/B")
            if len({x["result"]["checksum"] for x in rows})!=1:raise RuntimeError("workload output mismatch")
    analysis=HERE/"analysis"/package
    cmd=["python3",str(HERE.parent/"benchmark/analyze_device.py"),package,
         str(HERE/"raw/device-results"/(package+"-timing")),
         str(HERE/"raw/device-results"/(package+"-memory")),str(analysis)]
    call("analyze-"+package,cmd,30)
    print(package,"COMPLETE",analysis)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("package",choices=("libwebp","libpng","json-c"))
    main(p.parse_args().package)
