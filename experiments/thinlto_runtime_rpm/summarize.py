#!/usr/bin/env python3
"""Compute audited package and ELF comparisons without performance extrapolation."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
MAIN={"libpng":"libpng-1.6.44-0.armv7l.rpm",
      "json-c":"libjson-0.18-0.armv7l.rpm",
      "libwebp":"libwebp-1.4.0-1.1.armv7l.rpm"}
rows=list(csv.DictReader((HERE/"analysis/elf-comparison.csv").open()))
summary={}
for package,rpm in MAIN.items():
    a=json.loads((HERE/"runs"/package/"baseline/result.json").read_text())
    b=json.loads((HERE/"runs"/package/"thinlto/result.json").read_text())
    ra=next(x for x in a["rpms"] if x["path"].endswith("/"+rpm))
    rb=next(x for x in b["rpms"] if x["path"].endswith("/"+rpm))
    elf=[x for x in rows if x["package"]==package and x["status"]=="PAIRED"]
    mainlib=max((x for x in elf if x["elf"].startswith("usr/lib/")),key=lambda x:int(x["text_a"]))
    abi_keys=("soname_equal","needed_equal","exports_equal","relro_equal",
              "execstack_equal","wx_equal","textrel_equal","machine_equal")
    ehabi=[]
    for row in elf:
        if not row["elf"].startswith("usr/lib/"): continue
        for variant in ("baseline","thinlto"):
            path=HERE/"runs"/package/variant/"extracted"/row["rpm"].removesuffix(".rpm")/row["elf"]
            proc=subprocess.run(["readelf","-u",str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            ehabi.append({"elf":row["elf"],"variant":variant,"exit_code":proc.returncode,
                          "cantunwind_count":proc.stdout.count(b"cantunwind"),
                          "unwind_entry_lines":proc.stdout.count(b"<")})
    summary[package]={"main_rpm":{"baseline_bytes":ra["bytes"],"thinlto_bytes":rb["bytes"],
                                    "delta_bytes":rb["bytes"]-ra["bytes"],
                                    "delta_percent":round(100*(rb["bytes"]-ra["bytes"])/ra["bytes"],2)},
                      "main_elf":mainlib,
                      "all_elf_abi_security_equal":all(all(row[k]=="True" for k in abi_keys) for row in elf),
                      "all_elf_count":len(elf),
                      "ehabi_readelf":ehabi,
                      "build":{"baseline":a,"thinlto":b},
                      "backend":json.loads((HERE/"runs"/package/"thinlto/backend-summary.json").read_text())}
(HERE/"analysis/summary.json").write_text(json.dumps(summary,indent=2)+"\n")
for name,data in summary.items():
    m=data["main_elf"]
    print(name,data["main_rpm"],"main-elf",m["bytes_a"],m["bytes_b"],
          "text",m["text_a"],m["text_b"],"load",m["load_a"],m["load_b"],
          "abi-security",data["all_elf_abi_security_equal"])
