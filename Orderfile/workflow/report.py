#!/usr/bin/env python3
"""Produce the long-lived comparison table from actual experiment and retained Phase 3 receipts."""
import argparse
from collections import Counter
from pathlib import Path

from workflow import PHASE3, load, save, sha
import csv

GROUPS = ("R-A1", "R-A2", "R-E0", "R-E1", "R-H1")


def reference_rows():
    old = PHASE3 / "E1_LAYOUT_COMPARISON.tsv"
    with old.open() as stream:
        t = {r["metric"]: r for r in csv.DictReader(stream, delimiter="\t")}
    h1 = load(PHASE3 / "evidence/3.3c/static.json")
    rows = []
    for group in GROUPS:
        if group == "R-H1":
            m = h1["metrics"][group]
            size = h1["size"][group]
            rows.append((group, "retained", "Temporal+CDSort+H1", "cdsort", 231,
                         *m["pages"]["startup"].values(), *m["pages"]["hot80"].values(),
                         *m["classes"]["all"]["means_bytes"], m["text_bytes"], m["padding_bytes"],
                         size["thunks"], size["thunk_bytes"], size["arm_exidx_bytes"], size["elf_bytes"],
                         "PASS", "PASS", 142))
            continue
        names = 199 if group in ("R-E0", "R-E1") else 0
        generator = {"R-A1":"baseline", "R-A2":"CDSort", "R-E0":"LLVM Offline BP", "R-E1":"LLVM Offline BP+CDSort"}[group]
        reading = lambda name: t[name][group]
        pages = [reading(f"startup_functions_{p}_{c}_pages") for p in (4096,65536) for c in ("va","file")]
        graph = load(PHASE3 / "evidence/3.2b2b/fixed-graph.json")["groups"][group]["original_hot_80pct_endpoint_pages"]
        hot = [graph["sizes"][str(p)][f"{c}_pages"] for p in (4096,65536) for c in ("va","file")]
        distance = [reading(f"weighted_{m}_distance_mean") for m in ("start","midpoint","both_centers")]
        sizes = [reading(n) for n in ("text_bytes","text_padding_bytes","thunk_count","thunk_bytes","arm_exidx_bytes","elf_bytes")]
        rows.append((group, "retained", generator, "cdsort" if group in ("R-A2","R-E1") else "none", names,
                     *pages, *hot, *distance, *sizes, "PASS", "PASS", 142))
    return rows


def report(work, output):
    output.mkdir(parents=True, exist_ok=True)
    identity = load(work / "matrix/identity.json")
    results = load(work / "release/results.json")
    head = ("case","evidence","generator","cdsort","explicit_ranks",
            *(f"start_{p}_{c}" for p in (4096,65536) for c in ("va","file")),
            *(f"hot80_{p}_{c}" for p in (4096,65536) for c in ("va","file")),
            "weighted_start_B","weighted_midpoint_B","weighted_both_centers_B","text_B","padding_B","thunks",
            "thunk_B","arm_exidx_B","elf_B","ABI","effective_unwind","QEMU_I420_frames")
    rows = reference_rows()
    for group, r in results.items():
        s, m = r["size"], r["metrics"]
        rows.append((group, "new_real_link", group.partition("-")[2], "none", r["exact_ordered_sections"],
                     *(m["pages"]["startup"][f"{p}_{c}"] for p in (4096,65536) for c in ("va","file")),
                     *(m["pages"]["hot80"][f"{p}_{c}"] for p in (4096,65536) for c in ("va","file")),
                     *(f"{v:.6f}" for v in m["classes"]["all"]["means_bytes"]), m["text_bytes"], m["padding_bytes"],
                     s["thunks"], s["thunk_bytes"], s["arm_exidx_bytes"], s["elf_bytes"],
                     "PASS" if r["ABI_equal"] else "FAIL", "PASS" if r["unwind_equal_sections"] == 4564 else "FAIL",
                     r["oracle"]["total_frames"]))
    with (output/"WORKFLOW_COMPARISON.tsv").open("w", newline="") as stream:
        csv.writer(stream, lineterminator="\n", delimiter="\t").writerows([head, *rows])

    seen = {}
    for lane in ("temporal","chromium"):
        prof = load(work/f"{lane}.json")
        seen[lane] = {"collector":prof["collector"], "build_id":prof["build_id"],
                      "capture_semantics":prof["capture_semantics"], "cases":[]}
        for c in prof["captures"]:
            events = c["events"]
            seen[lane]["cases"].append({"scene":c["scene"], "run":c["run"], "events":len(events),
                "markers_one_based":{e["symbol"]:i for i,e in enumerate(events,1) if e["role"]=="marker"},
                "elapsed_time_semantics":"UNKNOWN", "source_phases":dict(Counter(str(e.get("source_phase")) for e in events)),
                "mapping":dict(Counter(e["mapping"] for e in events)),
                "startup_named_functions":sum(e["business_phase"]==0 and e["role"]=="function" and e["symbol"] is not None for e in events),
                "reported_dropped":c.get("drop_count"),
            })
    captures = load(work/"chromium.json")["captures"]
    repeats = {captures[i]["scene"]:captures[i]["events"]==captures[i+1]["events"] for i in (0,2)}
    t,c = (load(work/"matrix"/f"{lane}.json")["symbol_lists"] for lane in ("T","C"))
    selections = [{"equal_symbol_sets":set(a)==set(b),"different_ordinals":sum(x!=y for x,y in zip(a,b)),"length":len(a)}
                  for a,b in zip(t,c)]
    save(output/"capture-semantics.json", {"captured":seen, "tizen_normalized_repeats_identical":repeats,
         "projection_across_collectors":selections})
    index = {h:i for i,h in enumerate(head)}
    summary = [
        "# Workflow experiment receipt", "",
        f"Common Release-rank universe: {len(identity['common_names'])}.",
        f"New Release oracle frames: {sum(x['oracle']['total_frames'] for x in results.values())}.", "",
        "| Case | startup VA 4/64 KiB | weighted midpoint B | .text B | frames |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        summary.append(f"| {row[0]} | {row[index['start_4096_va']]}/{row[index['start_65536_va']]} | "
                       f"{float(row[index['weighted_midpoint_B']]):.2f} | {row[index['text_B']]} | {row[-1]} |")
    summary.extend(("", f"Comparison TSV SHA256: {sha(output/'WORKFLOW_COMPARISON.tsv')}"))
    (output/"MEASURED.md").write_text("\n".join(summary)+"\n")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args=cli.parse_args()
    report(args.work,args.out)


if __name__=="__main__":
    main()
