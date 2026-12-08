#!/usr/bin/env python3
"""Run two bounded private-library loader/function smokes only on .26."""
import argparse
import json
from pathlib import Path
import subprocess

SERIAL="192.168.108.26:26101"
PRIVATE="/opt/usr/home/owner/media/thinlto-rpm-pilot-a8d3ec5-20261208"
HERE=Path(__file__).resolve().parent

def main(package):
    out=HERE/"raw/smoke";out.mkdir(parents=True,exist_ok=True)
    results=[]
    for variant in ("baseline","thinlto"):
        bundle=f"{PRIVATE}/bundles/{package}/{variant}"
        remote=(f"set -eu; grep -q 'BUILD_ID=tizen-unified-toolchain_20261203.094314_tizen-headed-armv7l' /etc/os-release; "
                f"cd {PRIVATE}; mkdir -p results/smoke; "
                f"LD_LIBRARY_PATH={bundle}/libs taskset -c 0 {bundle}/bench 1 3 "
                f">results/smoke/{package}-{variant}.json 2>results/smoke/{package}-{variant}.err & pid=$!; "
                f"n=0; while test ! -s results/smoke/{package}-{variant}.json && test \"$n\" -lt 100; do sleep 0.05; n=$((n+1)); done; "
                f"test -s results/smoke/{package}-{variant}.json; echo PID=$pid; "
                f"cat results/smoke/{package}-{variant}.json; "
                f"cat /proc/$pid/maps | grep -E '({bundle}/libs|/lib/ld-linux.so.3|/lib/libc.so.6)'; "
                f"cat /proc/$pid/smaps_rollup | grep -E '^(Rss|Pss|Private_Dirty|SwapPss):'; "
                f"wait $pid; echo EXIT=$?")
        cmd=["sdb","-s",SERIAL,"shell",remote]
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
        (out/f"{package}-{variant}.txt").write_bytes(proc.stdout)
        (out/f"{package}-{variant}-command.json").write_text(json.dumps({"argv":cmd,"sdb_exit_code":proc.returncode},indent=2)+"\n")
        lines=proc.stdout.decode(errors="replace").replace("\r","").splitlines()
        record=next((json.loads(x) for x in lines if x.startswith('{"iterations"')),None)
        ok=(proc.returncode==0 and "EXIT=0" in lines and record is not None
            and any(bundle+"/libs/" in x for x in lines)
            and any("/lib/ld-linux.so.3" in x for x in lines))
        results.append({"variant":variant,"ok":ok,"result":record})
        print(package,variant,"PASS" if ok else "FAIL",record)
        if not ok: break
    (out/f"{package}-summary.json").write_text(json.dumps(results,indent=2)+"\n")
    if len(results)!=2 or not all(x["ok"] for x in results):return 1
    if results[0]["result"]["checksum"]!=results[1]["result"]["checksum"]:return 1
    return 0

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("package",choices=("libwebp","libpng","json-c"))
    raise SystemExit(main(parser.parse_args().package))
