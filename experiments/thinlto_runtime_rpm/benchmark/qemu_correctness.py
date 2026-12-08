#!/usr/bin/env python3
"""One-iteration correctness only. QEMU times must never be used for performance."""
import json
import os
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=Path(os.environ.get("THINLTO_GBS_ROOT",str(HERE.parents[2]/"experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0")))
results=[]
for package, bench in (("libpng","png"),("json-c","json"),("libwebp","webp")):
    for variant in ("baseline","thinlto"):
        libs=HERE.parent/"runs"/package/variant/"smoke/libs"
        command=["/usr/bin/bwrap","--die-with-parent","--unshare-user","--uid","0","--gid","0",
                 "--unshare-net","--unshare-pid","--ro-bind",str(ROOT),"/","--proc","/proc",
                 "--dev","/dev","--tmpfs","/tmp","--ro-bind",str(HERE/"bin"),"/tmp/bin",
                 "--ro-bind",str(libs),"/tmp/libs","/usr/bin/qemu-arm","-L","/",
                 "/lib/ld-linux.so.3","--library-path","/tmp/libs:/usr/lib:/lib",
                 "/tmp/bin/bench_"+bench,"1"]
        proc=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45)
        record={"package":package,"variant":variant,"exit_code":proc.returncode,
                "output":proc.stdout.decode(errors="replace"),"argv":command,
                "timing_status":"INVALID_FOR_REAL_DEVICE_PERFORMANCE"}
        results.append(record)
        print(package,variant,proc.returncode,record["output"][:160])
(HERE/"qemu-correctness.json").write_text(json.dumps(results,indent=2)+"\n")
