#!/usr/bin/env python3
"""Collect actual profiles and separately validate each isolated decode."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import time

G = Path(__file__).resolve().parents[2] / "workflow/generic"
sys.path.insert(0, str(G))
from capture import observe_profile, process_start
from identity import image
from provenance import descriptor, sha, write


def main():
    ap = argparse.ArgumentParser()
    for name in ("root", "sysroot", "media", "output", "tool"):
        ap.add_argument(name, type=Path)
    ap.add_argument("--mode", choices=("g","n","baseline"), required=True)
    ap.add_argument("--dev", action="store_true")
    a = ap.parse_args()
    assert not a.dev or a.mode == "n"
    for label in ("root","media","sysroot","output","tool"):
        setattr(a,label,getattr(a,label).resolve())
    a.output.mkdir()
    target = a.root/"usr/lib/libavcodec.so.62"
    build_id, _ = image(target,3)
    fixtures = [("train-a",24),("train-b",18)] if not a.dev else [("dev-start",48)]
    records = []
    for scene, count in fixtures:
        for rep in (1,2):
            d = a.output/f"{scene}-{rep}"
            d.mkdir()
            raw = d/"entry.txt"
            raw_args = []
            if a.mode == "g":
                raw_args += ["-E",f"ORDERFILE_ENTRY_PATH={raw}"]
            elif a.mode == "n":
                raw_args += ["-E",f"LLVM_PROFILE_FILE={d}/%b-%p.profraw"]
            env = {k:v for k,v in os.environ.items() if k not in ("LD_PRELOAD","LD_LIBRARY_PATH","LD_AUDIT","LD_DEBUG","LLVM_PROFILE_FILE","ORDERFILE_ENTRY_PATH")}
            media = a.media/f"{scene}.h264"
            qemu = ["qemu-arm-static","-cpu","cortex-a15","-L",a.sysroot,"-E",f"LD_LIBRARY_PATH={target.parent}"]
            ffmpeg = [a.root/"usr/bin/ffmpeg","-nostdin","-v","error","-threads","1","-f","h264","-i",
                      media,"-map","0:v:0","-frames:v",str(count),"-pix_fmt","yuv420p","-threads","1",
                      "-c:v","rawvideo","-f","rawvideo","-y"]
            with (d/"resource.txt").open("w") as usage:
                # Run under GNU time to collect resource usage of this individual QEMU process.
                timing = subprocess.run(["/usr/bin/time","-o",d/"resource.txt","-f","%e %U %S %M",
                    *qemu,*raw_args,*ffmpeg,"/dev/null"],env=env,check=True,capture_output=True)
            if a.mode == "n":
                raw, = d.glob("*.profraw")
            elapsed, user, system, peak = map(float,(d/"resource.txt").read_text().split())
            if a.mode == "g":
                hdr = raw.read_text().splitlines()[0].split()
                assert hdr[0] == "ENTRYv1" and hdr[6] == build_id
                pid = int(hdr[1])
                number = int(hdr[3])
            elif a.mode == "n":
                pid = int(raw.stem.rsplit("-",1)[-1])
                _, sequence = observe_profile(a.tool,raw,build_id)
                number = len(sequence)
            else:
                pid = number = None
            # Validate the same capture mode in a separate process so loader tracing never contaminates time.
            oracle_args = raw_args
            if a.mode == "g":
                oracle_args = ["-E",f"ORDERFILE_ENTRY_PATH={d}/oracle.entry"]
            elif a.mode == "n":
                oracle_args = ["-E",f"LLVM_PROFILE_FILE={d}/oracle-%b-%p.profraw"]
            oracle = subprocess.run([*qemu,*oracle_args,"-E","LD_DEBUG=libs",*ffmpeg,d/"oracle.i420"],
                                    env=env,text=True,check=True,capture_output=True)
            (d/"loader.log").write_text(oracle.stderr)
            matches = re.findall(r"calling init:\s+(\S+/libavcodec\.so\.62)",oracle.stderr)
            assert len(matches)==1 and Path(matches[0]).resolve()==target.resolve()
            width,height = (320,192) if a.dev else (160,96)
            assert (d/"oracle.i420").stat().st_size==count*width*height*3//2
            records.append({"scene":scene,"repeat":rep,"pid":pid,"build_id":build_id,"elf_sha256":sha(target),
                            "timed_raw":descriptor(raw) if a.mode!="baseline" else None,
                            "i420_sha256":sha(d/"oracle.i420"),"media_sha256":sha(media),
                            "qemu_wall_seconds":elapsed,"qemu_user_seconds":user,"qemu_system_seconds":system,
                            "qemu_peak_rss_kib":int(peak),"trace_events":number})
    write(a.output/"CAPTURE.json",{"mode":a.mode,"scope":"QEMU host process accounting; timed capture excludes separate loader and I420 oracle","records":records})

if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not disable the experiment verification gates")
    main()
