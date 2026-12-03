#!/usr/bin/env python3
"""Verify the public LLVM PoC evidence does not need the controlled ELF/Profile inputs."""
import csv
import hashlib
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import report
from release import verify_frozen_layout

WORKFLOW = Path(__file__).resolve().parents[1]
EVIDENCE = WORKFLOW / "llvm/evidence"


def read(path):
    return json.loads(path.read_text())


def check_byte_gates():
    """Check the frozen receipts and reject missing or mismatched layout evidence."""
    results = read(EVIDENCE/"release-results.json")
    frozen = read(report.ROOT/"research/phase3/evidence/3.2b2b/repeatability.json")
    expect = TestCase()
    for label, role in report.OUTCOME:
        if role == "cdsort_control":
            continue
        group = f"R-{label}"
        actual = results[role]["link"]["hashes"]
        reference = frozen[group][0]["hashes"]
        verify_frozen_layout(group, actual, reference)
        for artifact in ("result.elf", "layout.map"):
            invalid = actual.copy()
            del invalid[artifact]
            with expect.assertRaisesRegex(ValueError, f"{group}:.*{artifact}"):
                verify_frozen_layout(group, invalid, reference)
            invalid[artifact] = "0" * 64
            with expect.assertRaisesRegex(ValueError, f"{group}:.*{artifact}"):
                verify_frozen_layout(group, invalid, reference)

    for label, role in report.OUTCOME:
        for field in ("historical_elf_byte_match", "historical_map_byte_match"):
            invalid_record = results[role].copy()
            for value in (False, None):
                if value is False:
                    invalid_record[field] = value
                else:
                    del invalid_record[field]
                with patch.object(report, "read", side_effect=[{**results, role: invalid_record}]) as receipt:
                    with expect.assertRaisesRegex(ValueError, f"R-{label}:.*fixed-input"):
                        report.table(Path("."), Path("."))
                    receipt.assert_called_once_with(Path("release-results.json"))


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
    check_byte_gates()
    print("PASS: archived receipts for four profiles, 199 ranks, 39/4 pages, and 426 QEMU oracle frames")
    print("PASS: frozen ELF/Map receipt matches; missing or mismatched evidence fails closed")


if __name__=="__main__":
    main()
