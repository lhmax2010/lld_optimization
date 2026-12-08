#!/usr/bin/env python3
"""Cross-compile common native benchmark drivers with the frozen Tizen root."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=Path(os.environ.get("THINLTO_GBS_ROOT",str(HERE.parents[2]/"experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0")))
OUT=HERE/"bin"
OUT.mkdir(exist_ok=True)
SYSROOT=HERE/"sysroot"
if not (SYSROOT/"usr/include/json-c/json.h").is_file():
    SYSROOT.mkdir(exist_ok=True)
    rpms=HERE.parent/"runs/json-c/baseline/rpmbuild/RPMS/armv7l"
    for rpm in (rpms/"libjson-0.18-0.armv7l.rpm",rpms/"libjson-devel-0.18-0.armv7l.rpm"):
        extractor=subprocess.Popen(["rpm2cpio",str(rpm)],stdout=subprocess.PIPE)
        unpack=subprocess.run(["cpio","-idu","--quiet","--no-absolute-filenames"],cwd=SYSROOT,
                              stdin=extractor.stdout,capture_output=True)
        extractor.stdout.close()
        if extractor.wait() or unpack.returncode:
            raise RuntimeError(f"cannot extract {rpm}: {unpack.stderr.decode(errors='replace')}")

records=[]
for name, define, libraries in (("png","BENCH_PNG",["-lpng16","-lz"]),
                                ("json","BENCH_JSON",["-ljson-c"]),
                                ("webp","BENCH_WEBP",["-lwebp"])):
    out="/tmp/out/bench_"+name
    command=["/usr/bin/bwrap","--die-with-parent","--unshare-user","--uid","0","--gid","0",
             "--unshare-net","--ro-bind",str(ROOT),"/",
             "--ro-bind",str(ROOT/"emul/usr/bin/ld.lld"),"/usr/bin/ld.lld",
             "--tmpfs","/tmp","--bind",str(HERE),"/tmp/out",
             "/emul/usr/bin/armv7l-tizen-linux-gnueabi-clang","-Os","-march=armv7-a",
             "-mthumb","-mfpu=neon","-mfloat-abi=softfp","-Wl,-z,relro,-z,now",
             "-D"+define,"-I/tmp/out/sysroot/usr/include","/tmp/out/bench_codec.c","-o",out,
             "-L/tmp/out/sysroot/usr/lib",*libraries]
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
    (HERE/("build-"+name+".log")).write_bytes(result.stdout)
    built=HERE/("bench_"+name)
    if result.returncode==0:
        built.rename(OUT/built.name)
    record={"benchmark":name,"argv":command,"exit_code":result.returncode,
            "binary_sha256":hashlib.sha256((OUT/built.name).read_bytes()).hexdigest() if result.returncode==0 else None}
    records.append(record)
    print(name,result.returncode,result.stdout.decode(errors="replace")[:250])
(HERE/"build-results.json").write_text(json.dumps(records,indent=2)+"\n")
