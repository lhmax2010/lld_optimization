#!/usr/bin/env python3
"""Verify the public LLVM PoC evidence does not need the controlled ELF/Profile inputs."""
import csv
import hashlib
import json
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1]
EVIDENCE = WORKFLOW / "llvm/evidence"


def read(path):
    return json.loads(path.read_text())


def main():
    identity=read(EVIDENCE/"identity.json")
    order=(WORKFLOW/"ffmpeg.order").read_bytes()
    names=order.decode().splitlines()
    assert len(names)==len(set(names))==identity["function_rank_count"]==199
    assert hashlib.sha256(order).hexdigest()==identity["ffmpeg_order_sha256"]
    assert identity["unique_same_TU"]==197 and identity["included_training_TU_UNKNOWN"]==2
    with (EVIDENCE/"symbol-identity.tsv").open() as f:
        per_symbol=list(csv.DictReader(f,delimiter="\t"))
    assert [r["symbol"] for r in per_symbol if r["disposition"]=="INCLUDED"]==names
    assert sum(r["evidence"]=="DECODE_PHASE_MARKER" for r in per_symbol)==4
    assert sum(r["evidence"]=="RELEASE_INLINE_INSTANCE_NO_OUT_OF_LINE_SECTION" for r in per_symbol)==4
    new=read(EVIDENCE/"profile-receipt.json")
    assert len(new["cases"])==4 and new["indexed_profile_sha256"]==identity["fresh_training_profile_sha256"]
    assert new["status"]=="PASS"
    assert new["cases"]["AUD1"]==new["cases"]["AUD2"] and new["cases"]["SVA1"]==new["cases"]["SVA2"]
    for scene in ("AUD","SVA"):
        meta=read(EVIDENCE/f"{scene}-scenario.json")
        assert [r["raw_sha256"] for r in meta["profiles"]]==[new["cases"][f"{scene}{i}"]["raw_sha256"] for i in (1,2)]
    with (WORKFLOW/"LLVM_ORDERFILE_COMPARISON.tsv").open() as f:
        rows={r["case"]:r for r in csv.DictReader(f,delimiter="\t")}
    assert set(rows)=={"A1","A2","E0","E1"}
    assert all(row["historical_ELF_identical"]==row["historical_Map_identical"]=="True" for row in rows.values())
    for key in ("E0","E1"):
        row=rows[key]
        assert [row[f"startup_{size}_{coord}"] for size in ("4K","64K") for coord in ("va","file")]==["39","39","4","4"]
        assert row["explicit_ranks"]=="199"
    assert float(rows["E1"]["weighted_midpoint_B"])<float(rows["A1"]["weighted_midpoint_B"])
    assert int(rows["E1"]["text_B"])<int(rows["A1"]["text_B"])
    assert all(r["ABI"]=="PASS" and r["unwind_equivalent_sections"]=="4564" for r in rows.values())
    with (EVIDENCE/"oracle-frames.tsv").open() as f:
        frames=list(csv.DictReader(f,delimiter="\t"))
    assert len(frames)==426 and all(r["expected_sha256"]==r["actual_sha256"] for r in frames)
    print("PASS: fresh profiles, 199 ranks, byte-regression layouts, 39/4 pages, and 426 fresh QEMU oracle frames")


if __name__=="__main__":
    main()
