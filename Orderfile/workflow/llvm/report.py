#!/usr/bin/env python3
"""Publish the short LLVM-only report from the actual run and verify the existing E0/E1 regression."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[2]
OUTCOME = (("A1","baseline"),("A2","cdsort_control"),("E0","orderfile"),("E1","orderfile_cdsort"))


def read(path):
    return json.loads(path.read_text())


def put(path, value):
    path.write_text(json.dumps(value,indent=2)+"\n")


def table(work, output):
    result=read(work/"release-results.json")
    for label, role in OUTCOME:
        record = result[role]
        if any(record.get(field) is not True for field in
               ("historical_elf_byte_match", "historical_map_byte_match")):
            raise ValueError(f"R-{label}: missing or failed fixed-input ELF/Map byte regression")
    identity=read(work/"identity.json")
    captured=read(work/"profile-receipt.json")
    with (ROOT/"research/phase3/E1_LAYOUT_COMPARISON.tsv").open() as f:
        historical={r["metric"]:r for r in csv.DictReader(f,delimiter="\t")}
    title=("case","evidence","cdsort","explicit_ranks","startup_4K_va","startup_4K_file","startup_64K_va",
           "startup_64K_file","weighted_start_B","weighted_midpoint_B","weighted_both_centers_B","text_B","padding_B",
           "thunks","thunk_B","elf_B","arm_exidx_B","ABI","unwind_equivalent_sections","QEMU_I420_frames",
           "historical_ELF_identical","historical_Map_identical","link_ms","peak_RSS_KiB")
    rows=[title]
    for label,role in OUTCOME:
        r=result[role]
        m,s=r["metrics"],r["size"]
        distances=m["classes"]["all"]["means_bytes"]
        pages=m["pages"]["startup"]
        expected="R-"+label
        for dim in ("4096","65536"):
            for coordinate in ("va","file"):
                assert pages[f"{dim}_{coordinate}"]==int(historical[f"startup_functions_{dim}_{coordinate}_pages"][expected])
        for value,metric in zip(distances,("start","midpoint","both_centers")):
            assert math.isclose(value,float(historical[f"weighted_{metric}_distance_mean"][expected]),
                                abs_tol=1e-6,rel_tol=0)
        rows.append((label,r["evidence"],"on" if r["cdsort_on"] else "off",r["applied_ranks"],
                    pages["4096_va"],pages["4096_file"],pages["65536_va"],pages["65536_file"],
                    *(f"{val:.6f}" for val in distances),m["text_bytes"],m["padding_bytes"],s["thunks"],s["thunk_bytes"],s["elf_bytes"],
                    s["arm_exidx_bytes"],"PASS" if r["abi_equal"] else "FAIL",r["unwind_equal_sections"],r["oracle"]["total_frames"],
                    r["historical_elf_byte_match"],r["historical_map_byte_match"],r.get("link",{}).get("wall_ms","NA"),
                    r.get("link",{}).get("peak_rss_kib","NA")))
    with (output/"LLVM_ORDERFILE_COMPARISON.tsv").open("w",newline="") as f:
        csv.writer(f,delimiter="\t",lineterminator="\n").writerows(rows)
    cases=work/"evidence"
    cases.mkdir(exist_ok=True)
    for file in ("g0.json","identity.json","symbol-identity.tsv","profile-receipt.json","release-results.json"):
        shutil.copyfile(work/file,cases/file)
    raw=(work/"training.resources").read_text()
    put(cases/"training-resources.json",{"build_wall_legacy_time":re.search(r"\): ([\d:.]+)",next(
        line for line in raw.splitlines() if "Elapsed (wall clock)" in line))[1],
        "max_child_rss_kib":int(next(line for line in raw.splitlines() if "Maximum resident set size" in line).rsplit(":",1)[1])})
    for scenario, key in (("AUD_MW_E.264","AUD"),("SVA_BA1_B.264","SVA")):
        source={"sample":scenario,"build_id":captured["dso_build_id"],"capture_mode":"single-thread LLVM Temporal",
                "profiles":[{"raw_profile":f"{key}{i}.profraw",**captured["cases"][f"{key}{i}"]} for i in (1,2)]}
        put(cases/f"{key}-scenario.json",source)
    assert identity["function_rank_count"]==199 and captured["status"]=="PASS"
    assert all(r["oracle"]["total_frames"]==142 and r["abi_equal"] and r["unwind_equal_sections"]==4564 for r in result.values())
    # Byte-identical historical layouts must reproduce historical metrics. This protects the
    # fixed section-ID mapping from silent regressions in future report changes.
    put(cases/"verification.json",{"status":"PASS","fresh_raw_profiles":4,"fresh_release_links":3,
        "fresh_I420_frames":426,"retained_A2_I420_frames":142,"same_scope_map_and_elf":True,
        "historical_metric_replay_where_ELF_and_Map_match":"PASS","runtime_performance":"UNKNOWN"})
    lines=["# LLVM Orderfile workflow run","",
           f'Fresh profile produced {identity["function_rank_count"]} explicit ranks. '
           f'{identity["unique_same_TU"]} have a unique matching training and Release TU.',"",
           "| Layout | startup VA 4/64 KiB | weighted midpoint distance (B) | .text (B) | QEMU frames |",
           "|---|---:|---:|---:|---:|"]
    for row in rows[1:]:
        lines.append(f"| {row[0]} | {row[4]}/{row[6]} | {float(row[9]):,.2f} | {row[11]:,} | {row[19]} |")
    lines.extend(["", "The table measures static layout. Runtime performance is UNKNOWN.", ""])
    (output/"MEASURED.md").write_text("\n".join(lines))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    table(a.work,a.out)
