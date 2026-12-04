#!/usr/bin/env python3
"""Exercise the freeze gates against retained x86_64 assets without building or recollecting."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import shutil
from types import SimpleNamespace
from unittest.mock import patch

from evidence import elf_summary, file_sha, need, page_sensitivity, ranked_ranges, write_json
from workflow import CODEC, HERE, Workflow, read


class RetainedInputs(Workflow):
    """Keep the historical FFmpeg build paths and all original inputs read-only."""
    def __init__(self, original, scratch):
        self.original = original
        super().__init__(SimpleNamespace(work_dir=scratch, strategy=None))
        self.src = original/"source/ffmpeg-8.0.1"

    def build_path(self, kind):
        return self.original/"build"/kind


def expect_block(plan, name, message, action, statuses):
    try:
        action()
    except ValueError as exc:
        need(message in str(exc), f"{name}: wrong rejection {exc}")
        need(not plan.summary.exists(), f"{name}: stale summary remained")
        statuses[name] = "PASS"
    else:
        raise ValueError(f"{name}: accepted invalid evidence")


def corrupt(path, action, *, replacement=None):
    original = path.read_bytes()
    try:
        path.write_bytes(original + b"\n" if replacement is None else replacement)
        action()
    finally:
        path.write_bytes(original)


def regression(original, output):
    reference = HERE/"evidence"
    output.mkdir()
    shutil.copyfile(original/"workspace.json", output/"workspace.json")
    for name in ("media", "profiles/merged", "results/baseline"):
        shutil.copytree(original/name, output/name, symlinks=True)
    plan = RetainedInputs(original, output)
    original_summary = read(reference/"RUN_RECEIPT.json")
    need(file_sha(plan.baseline/CODEC) == original_summary["baseline_link"]["elf_sha256"]
         and file_sha(plan.baseline/"link.map") == original_summary["baseline_link"]["map_sha256"]
         and file_sha(plan.merged/"libavcodec.profdata") == original_summary["merged"]["sha256"],
         "not the archived baseline or profile")

    statuses, pages = {}, {}
    for strategy in ("google", "llvm-bp"):
        plan.options.strategy = strategy
        plan.generate()
        if strategy == "llvm-bp":
            expect_block(plan, "switch_google_to_bp_requires_relink", "historical Generation", plan.verify, statuses)
        plan.relink()
        plan.verify()
        order = plan.order_dir/"libavcodec.order"
        candidate = plan.candidate/CODEC
        frozen = read(reference/strategy/"summary.json")["layout"]["orderfile"]["sha256"]
        need(file_sha(candidate) == frozen, f"{strategy}: relink differs from archived ELF")
        need(order.read_bytes() == (reference/strategy/"libavcodec.order").read_bytes(),
             f"{strategy}: generation differs from archived order")
        need((plan.order_dir/"libavcodec.native.order").read_bytes() ==
             (reference/strategy/"libavcodec.native.order").read_bytes(), f"{strategy}: native order changed")
        statuses[f"{strategy}_normal_relink_and_verify"] = "PASS"
        for label, folder in (("baseline", plan.baseline), (strategy, plan.candidate)):
            spans = ranked_ranges(folder, CODEC, order.read_text().splitlines())
            image = elf_summary(folder/CODEC)
            row = {"elf_sha256": image["sha256"], "map_sha256": file_sha(folder/"link.map"),
                   "text_address": image["text_address"], "ranges": spans, **page_sensitivity(spans)}
            if label not in pages:
                pages[label] = row
            else:
                need(set(map(tuple, pages[label]["ranges"])) == set(spans), "strategy changed the baseline ranked universe")

    plan.generate()
    expect_block(plan, "same_strategy_regeneration_requires_relink", "historical Generation", plan.verify, statuses)
    plan.relink()
    plan.verify()
    plan.options.strategy = "google"
    expect_block(plan, "wrong_requested_verify_strategy", "requested strategy differs", plan.verify, statuses)
    plan.options.strategy = "llvm-bp"
    plan.verify()

    cases = (
        ("changed_orderfile", plan.order_dir/"libavcodec.order", "order_sha256"),
        ("changed_native_order", plan.order_dir/"libavcodec.native.order", "native_sha256"),
        ("changed_merged_profile", plan.merged/"libavcodec.profdata", "merged profile SHA changed"),
        ("changed_merge_manifest", plan.merged/"manifest.json", "profile_manifest_sha256"),
        ("changed_generation_manifest", plan.order_dir/"manifest.json", "historical Generation"),
        ("changed_candidate_elf", plan.candidate/CODEC, "candidate ELF changed"),
        ("changed_candidate_map", plan.candidate/"link.map", "candidate Map changed"),
        ("changed_baseline_map", plan.baseline/"link.map", "baseline Map changed"),
        ("changed_layout_receipt", plan.candidate/"layout.json", "candidate layout receipt changed"),
    )
    for name, path, message in cases:
        corrupt(path, lambda: expect_block(plan, name, message, plan.verify, statuses))

    receipt_path = plan.candidate/"link.json"
    layout_path = plan.candidate/"layout.json"
    previous_receipt, previous_layout = receipt_path.read_bytes(), layout_path.read_bytes()
    try:
        edited = read(layout_path)
        edited["orderfile"]["sha256"] = "0"*64
        write_json(layout_path, edited)
        receipt = read(receipt_path)
        receipt["layout_sha256"] = file_sha(layout_path)
        write_json(receipt_path, receipt)
        expect_block(plan, "layout_hash_resealed_with_wrong_elf", "differs from", plan.verify, statuses)
    finally:
        receipt_path.write_bytes(previous_receipt)
        layout_path.write_bytes(previous_layout)

    plan.verify()
    # Inject a failure after a genuine LLD run but before any candidate publication.
    def fail_after_link(folder, elf_sha):
        need(file_sha(folder/CODEC) == elf_sha and (folder/"link.map").is_file(), "real relink output is absent")
        raise ValueError("injected post-link layout failure")

    with patch.object(plan, "check_layout", side_effect=fail_after_link):
        expect_block(plan, "relink_failure_after_lld", "injected post-link", plan.relink, statuses)
    need(receipt_path.read_bytes() == previous_receipt and layout_path.read_bytes() == previous_layout
         and read(plan.link_attempt)["status"] == "FAILED", "failed link changed the published candidate")
    expect_block(plan, "same_generation_failed_attempt_cannot_verify_old_candidate", "historical Generation",
                 plan.verify, statuses)
    plan.relink()
    plan.verify()
    statuses["relink_recovers_after_failure"] = "PASS"
    summary = read(plan.summary)
    need(summary["strategy"] == "llvm-bp" and summary["status"] == "PASS", "missing final BP evidence")
    return statuses, pages, summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--original-work", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    with redirect_stdout(StringIO()):
        tests, pages, summary = regression(args.original_work.resolve(), args.out.resolve())
    for row in pages.values():
        row["pages"] = {page: {**data, "shift_distribution": {
            str(k): v for k, v in data["shift_distribution"].items()}} for page, data in row["pages"].items()}
    write_json(args.out/"regression.json", {"checks": tests, "final_summary": summary,
                                           "source": "READ_ONLY_FROZEN_PROFILE_AND_RELEASE_REPLAY"})
    write_json(args.out/"page-sensitivity.json", pages)
    print(f"PASS: {len(tests)} real retained-asset freeze checks; receipts in {args.out.resolve()}")


if __name__ == "__main__":
    main()
