#!/usr/bin/env python3
"""Verify both builds, stage a matched native comparison, or replay an archived analysis."""
import argparse
import csv
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments/full-comparison"))
import board
from flow import CODEC, FlowProfile, Inputs, dependency_lock, need, sha, verify_generation, verify_native_profiles, write
from provenance import artifact, read


def layouts(work):
    baseline=work/"a/extracted"
    frozen=read(work/"base/gbs/ffmpeg-baseline/artifacts.json")
    baseline_elf=baseline/"usr/lib"/CODEC
    source_rpm=artifact(work,frozen["rpm"]["ffmpeg"])
    need(sha(baseline_elf)==frozen["dso"]["sha256"],"stale baseline ELF")
    values={"a":{"elf":str(baseline_elf),"elf_sha256":sha(baseline_elf),
                 "rpm":str(source_rpm),"rpm_sha256":sha(source_rpm)}}
    evidence={}
    for lane,role in (("g","g"),("n","n0")):
        directory=work/f"orders-{lane}"
        release=Inputs(directory/"manifest.json",FlowProfile)
        receipt,_=verify_generation(directory/role,release,dependency_lock(release))
        verify_native_profiles(directory,receipt)
        upstream=work/"verified"/role
        admitted=read(upstream/"ADMISSION.json")
        order=directory/role/"generation/release.order"
        linked=upstream/"links/ordered"/CODEC
        map_path=upstream/"links/ordered/link.map"
        receipt_order=upstream/"extracted/evidence/usr/share/orderfile-layout/startup.order"
        rpm=artifact(work,admitted["rpm"]["candidate"])
        need(receipt["candidate"]==admitted["candidate"]==role
             and sha(receipt_order)==sha(order)
             and sha(linked)==admitted["candidate_elf_sha256"]
             and sha(map_path)==admitted["layout"]["map_sha256"]["ordered"]
             and sha(upstream/"links/baseline"/CODEC)==sha(baseline_elf)
             and sum(x["frames"] for x in admitted["functional"].values())==90,
             f"stale or incomplete {role} verification receipt")
        values[role]={"elf":str(linked),"elf_sha256":sha(linked),"rpm":str(rpm),"rpm_sha256":sha(rpm)}
        evidence[role]=admitted
    return baseline,values,evidence


def static(args):
    _,values,evidence=layouts(args.work)
    destination=args.output
    destination.mkdir()
    with (destination/"DUAL_STATIC_COMPARISON.tsv").open("w",newline="") as out:
        writer=csv.writer(out,delimiter="\t",lineterminator="\n")
        writer.writerow(("arm","Build_ID","ranks","train_ids","known_training_bytes_pct",
                         "baseline_pages_4k","candidate_pages_4k","baseline_windows_64k","candidate_windows_64k",
                         "text_bytes","elf_bytes","thunks","thunk_bytes","codec_only_replay_rpm_bytes","oracle_frames","release_elf_sha256"))
        arm=evidence["g"]["arm"]["baseline"]
        baseline_overlay=artifact(args.work,evidence["g"]["rpm"]["baseline"])
        writer.writerow(("A",read(args.work/"base/gbs/ffmpeg-baseline/artifacts.json")["build_id"],0,"N/A","N/A",
                         "see candidate rows","N/A","see candidate rows","N/A",
                         arm["text_bytes"],arm["elf_bytes"],arm["thunks"]["count"],arm["thunks"]["bytes"],
                         baseline_overlay.stat().st_size,90,values["a"]["elf_sha256"]))
        for role,label in (("g","G-G"),("n0","T-BP")):
            row=evidence[role]
            coverage=row["profile_coverage"]
            footprint=row["complete_identity_set_pages"]
            arm=row["arm"]["candidate"]
            writer.writerow((label,row["build_id"],row["layout"]["placed_ranks"],coverage["observed_identities"],
                 coverage["known_training_byte_coverage_pct"],footprint["baseline"]["4096"],footprint["candidate"]["4096"],
                 footprint["baseline"]["65536"],footprint["candidate"]["65536"],arm["text_bytes"],arm["elf_bytes"],
                 arm["thunks"]["count"],arm["thunks"]["bytes"],row["rpm"]["candidate"]["bytes"],
                 sum(r["frames"] for r in row["functional"].values()),values[role]["elf_sha256"]))
    print(destination/"DUAL_STATIC_COMPARISON.tsv")


def prepare(args):
    baseline,values,_=layouts(args.work)
    need(not args.output.exists(),"device output directory must be new")
    map_path=args.output.parent/(args.output.name+"-artifacts.local.json")
    need(not map_path.exists(),"device artifact mapping already exists")
    write(map_path,values)
    board.stage(SimpleNamespace(output=args.output,layouts=map_path,baseline=baseline,
                               media=args.work/"media",harness=args.harness,kind="final",
                               variant=["A=a","G=g","O=n0"]))
    lock={"case":"final","seed":args.seed,
          "stage_manifest_sha256":sha(args.output/"ARTIFACT_MANIFEST.json"),
          "analysis":"Paired complete blocks, 20,000 percentile resamples, pilot excluded when present",
          "primary":"Cold process-to-exit, T-BP versus G-G",
          "margin_pct":3}
    if args.blocks is not None:
        need(args.blocks>0 and args.blocks%6==0,"fixed blocks must be a positive multiple of six")
        lock["fixed_blocks"]={key:args.blocks for key in ("cold","warm","steady")}
    write(args.output/"PLAN_LOCK.json",lock)
    print(args.output/"PLAN_LOCK.json")


def device_run(args):
    authority=args.output/"OPERATOR_AUTHORIZATION.json"
    need(not authority.exists() and not (args.output/"RAW.csv").exists(),"device run was previously initiated")
    lock=args.output/"PLAN_LOCK.json"
    write(authority,{"status":"CLEARED","lock_sha256":sha(lock),
                     "board_source_sha256":sha(Path(board.__file__)),
                     "scope":"Operator authorized isolated deployment, timing and cleanup"})
    board.run(SimpleNamespace(output=args.output,lock=lock,review=authority,serial=args.serial,storage=args.storage))
    board.analyze(SimpleNamespace(output=args.output))
    print(args.output/"ANALYSIS.json")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest="action",required=True)
    for n in ("static","prepare","run","analyze"):
        item=subs.add_parser(n)
        item.add_argument("--output",type=Path,required=True)
        if n in ("static","prepare"):
            item.add_argument("--work",type=Path,required=True)
        if n=="prepare":
            item.add_argument("--harness",type=Path,required=True)
            item.add_argument("--seed",type=int,default=48017)
            item.add_argument("--blocks",type=int)
        if n=="run":
            item.add_argument("--serial",required=True)
            item.add_argument("--storage",required=True)
            item.add_argument("--authorize-isolated-run",action="store_true",required=True)
    args=p.parse_args()
    for key,value in vars(args).items():
        if isinstance(value,Path):
            setattr(args,key,value.resolve())
    {"static":static,"prepare":prepare,"run":device_run,"analyze":board.analyze}[args.action](args)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Do not disable device and artifact checks")
    main()
