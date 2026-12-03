#!/usr/bin/env python3
"""Validate frozen H1 inputs and link one R-H1 repetition with a single argv change."""

import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time

PHASE3 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PHASE3 / "startup_layout"))
from audit_rank_names import analyze, desired_entries
from freeze_inputs import hash_file, load_retained, require
from simulate import Fixture, digest, read_json, read_tsv, required_front_rank

PRODUCTS = ("result.elf", "layout.map", "link.d")
FILES = (*PRODUCTS, "ld.stdout.txt", "ld.stderr.txt", "dependency-paths.json")


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def check_inputs(files):
    for entry in files:
        path = Path(entry["path"])
        require(str(path.resolve()) == entry["resolved"] and hash_file(path) == entry["sha256"],
                f"Frozen input changed: {path.name}")


def context(retained, baseline):
    g0 = retained / "g0"
    for line in (g0 / "freeze.sha256").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        require(hash_file(g0 / name) == expected, f"original G0 manifest changed: {name}")
    lock = read_json(g0 / "link-input-lock.json")
    prior = read_json(PHASE3 / "evidence/3.2b2b/g0.json")
    require(hash_file(g0 / "link-input-lock.json") == prior["release_input_lock_sha256"], "Release lock mismatch")
    files = [o for role in ("objects", "library_and_script_member_hashes", "metadata", "tools") for o in lock[role]]
    check_inputs(files)
    config = read_json(g0 / "experiment.json")
    cwd, wrapper, cpu = Path(config["cwd"]), config["tool_wrapper"], config["cpu"]
    require(cpu in os.sched_getaffinity(0) and cwd.is_dir(), "original CPU or build directory unavailable")
    require(hash_file(Path(wrapper[-1])) == prior["linker_sha256"], "LLD hash changed")
    require(subprocess.check_output([*wrapper, "--version"], text=True) == (g0 / "lld.version.txt").read_text(),
            "LLD version mismatch")

    before = read_json(baseline / "r1/ld.argv.json")
    expected = read_json(PHASE3 / "evidence/3.2b2b/repeatability.json")["R-E1"]
    for i, archived in enumerate(expected, 1):
        directory = baseline / f"r{i}"
        require(read_json(directory / "ld.argv.json") == before
                and hash_file(directory / "ld.argv.json") == archived["raw_argv_sha256"],
                f"R-E1 r{i}: argv mismatch")
        record = read_json(directory / "command.json")
        require(record["argv"][-len(wrapper)-len(before):] == wrapper + before
                and record["cwd"] == str(cwd) and record["cpu"] == cpu, f"R-E1 r{i}: command mismatch")
        require(read_json(directory / "resources.json")["returncode"] == 0
                and all(hash_file(directory / f) == h for f, h in archived["hashes"].items()),
                f"R-E1 r{i}: retained outputs mismatch")
    flags = ("--call-graph-profile-sort=cdsort", "--bp-startup-sort=none", "--bp-compression-sort=none",
             "--icf=none", "--no-gc-sections", "--pack-dyn-relocs=none", "--threads=1")
    require(all(before.count(opt) == 1 for opt in flags), "unexpected E1 layout options")
    require(not any(a.startswith(("--no-warn-symbol-ordering", "--irpgo-profile")) for a in before),
            "unexpected diagnostic or BP/profile argument")
    positions = [i for i, arg in enumerate(before) if arg.startswith("--symbol-ordering-file=")]
    require(len(positions) == 1, "expected one E1 ordering file argument")
    pos = positions[0]
    original_order = Path(before[pos].split("=", 1)[1])
    require(hash_file(original_order) == prior["e0_order_sha256"], "retained original Orderfile changed")
    require(before == read_json(g0 / "R-A2.argv.json") + [before[pos]], "E1/R-A2 controls differ")
    outputs = (
        Path(before[before.index("-o") + 1]),
        Path(next(a for a in before if a.startswith("--Map=")).split("=", 1)[1]),
        Path(next(a for a in before if a.startswith("--dependency-file=")).split("=", 1)[1]),
    )
    require(tuple(item.name for item in outputs) == PRODUCTS and len({p.parent for p in outputs}) == 1,
            "unexpected preexisting E1 staging outputs")
    require(all(p.is_absolute() and p.parent.is_dir() and not p.exists() and not p.is_symlink() for p in outputs),
            "original transient output slots are unavailable")
    return config, files, before, pos, original_order, outputs


def names_for_h1(retained, original_order):
    study = PHASE3 / "evidence/3.3b"
    fixture = Fixture(study)
    result = read_json(study / "simulation.json")
    test_receipts = read_json(study / "test-results.json")
    for name in ("simulation.json", "modeled-orders.tsv", "model-validation.json"):
        require(hash_file(study / name) == test_receipts["public_model_files_byte_identical"][name], f"{name} changed")
    require(result["h1_passed_model_gates"], "frozen H1 model was not admitted")
    frozen = read_json(study / "rank-identity-audit.json")
    require(hash_file(study / "rank-identity-audit.json") == test_receipts["rank_audit_sha256"]
            and frozen == analyze(retained, study / "modeled-orders.tsv"), "H1 symbol receipts did not replay")
    proof = read_json(PHASE3 / "evidence/3.2b2b/repeatability.json")["R-E1"][0]["hashes"]
    reference = read_json(PHASE3 / "evidence/3.2b2b/size-unwind.json")["sizes"]["R-E1"]
    rows, _, elf = load_retained(retained, "R-E1", fixture.freeze, proof, reference)
    ordered = sorted(rows.values(), key=lambda row: row.address)
    target = tuple(int(row["H1_BOUNDARY"]) for row in read_tsv(study / "modeled-orders.tsv"))
    need = required_front_rank(target[len(fixture.prefix):])
    require(len(need) == 32 and need == tuple(row["section_id"] for row in frozen["rank_receipts"]),
            "frozen H1 tail changed")
    named = desired_entries(elf, {i: ordered[i] for i in need})
    names = []
    for row in frozen["rank_receipts"]:
        match = [name for name in named[row["section_id"]] if digest(name.encode()) == row["symbol_sha256"]]
        require(len(match) == 1, "missing or non-unique frozen H1 symbol identity")
        names.append(match[0])
    elf.data.close()
    original = original_order.read_bytes()
    require(original.endswith(b"\n") and len(original.splitlines()) == 199
            and len(set(original.splitlines()) | {n.encode() for n in names}) == 231, "duplicate original/H1 names")
    return original + ("\n".join(names) + "\n").encode(), fixture


def prepare(retained, baseline, work):
    config, files, before, pos, original_order, _ = context(retained, baseline)
    require(shutil.disk_usage(work).free >= config["limits"]["minimum_scratch_available_gib"] * 2**30,
            "insufficient run space")
    order, fixture = names_for_h1(retained, original_order)
    target = work / "H1.order"
    with target.open("xb") as dest:
        dest.write(order)
    after = before.copy()
    after[pos] = f"--symbol-ordering-file={target}"
    require([i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [pos],
            "unexpected linker argv changes")
    write_json(work / "prepared-argv.json", after)
    write_json(work / "g0.json", {
        "status": "PASS", "new_links_budget": 3, "ffmpeg_rebuilds": 0,
        "baseline_runs_verified": 3, "changed_argv_index_zero_based": pos,
        "only_changed_option": "--symbol-ordering-file", "argv_argument_count": len(after),
        "original_order_sha256": hash_file(original_order), "h1_order_sha256": hash_file(target),
        "original_names": 199, "appended_names": 32, "total_names": 231,
        "frozen_gates_sha256": fixture.hashes["freeze.json"],
        "frozen_model_sha256": hash_file(PHASE3 / "evidence/3.3b/simulation.json"),
        "frozen_order_projection_sha256": hash_file(PHASE3 / "evidence/3.3b/modeled-orders.tsv"),
        "checked_lock_files": len(files),
        "release_input_lock_sha256": hash_file(retained / "g0/link-input-lock.json"),
        "linker_sha256": hash_file(Path(config["tool_wrapper"][-1])),
        "cpu": config["cpu"], "limits": config["limits"],
    })
    print("G0 PASS: E1 inputs and three receipts, frozen H1 model, and 231 exact names", flush=True)


def link(retained, baseline, work, index):
    config, files, original, pos, original_order, outputs = context(retained, baseline)
    g0 = read_json(work / "g0.json")
    after = read_json(work / "prepared-argv.json")
    target = work / "H1.order"
    require(g0["status"] == "PASS" and hash_file(target) == g0["h1_order_sha256"],
            "G0 or prepared H1 order invalid")
    require(after[:pos] == original[:pos] and after[pos+1:] == original[pos+1:]
            and after[pos] == f"--symbol-ordering-file={target}", "non-Orderfile argv changed")
    if index > 1:
        static = read_json(work / "static.json")
        require(static["status"] == "PASS" and (work / f"r{index - 1}" / "hashes.json").is_file(),
                "first-link gate or prior repeat is incomplete")
    dest = work / f"r{index}"
    dest.mkdir()
    budget = config["limits"]
    command = ["/usr/bin/time", "-f", "%M", "-o", str(dest / "peak-rss.txt"),
               "/usr/bin/timeout", "--kill-after=2s", str(budget["wall_seconds_per_link"]),
               *config["tool_wrapper"], *after]
    write_json(dest / "ld.argv.json", after)
    write_json(dest / "command.json", {"cwd": config["cwd"], "cpu": config["cpu"], "argv": command})
    os.sched_setaffinity(0, {config["cpu"]})

    def limit():
        cap = budget["vsize_limit_kib"] * 1024
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))

    at = time.monotonic_ns()
    with (dest / "ld.stdout.txt").open("wb") as stdout, (dest / "ld.stderr.txt").open("wb") as stderr:
        run = subprocess.run(command, cwd=config["cwd"], env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
                             stdout=stdout, stderr=stderr, preexec_fn=limit)
    wall_ms = (time.monotonic_ns() - at) / 1e6
    for path in outputs:
        if path.is_file():
            shutil.move(path, dest / path.name)
    peak = int((dest / "peak-rss.txt").read_text().splitlines()[-1])
    write_json(dest / "resources.json", {"wall_ms": wall_ms, "peak_rss_kib": peak, "returncode": run.returncode})
    require(run.returncode == 0 and peak <= budget["peak_rss_kib_per_link"], "link or budget failure")
    require(not (dest / "ld.stderr.txt").read_bytes(), "linker diagnostic present; see retained stderr")
    require((dest / "ld.stdout.txt").read_bytes() == (baseline / "r1/ld.stdout.txt").read_bytes(), "link trace changed")
    line = (dest / "link.d").read_text().replace("\\\n", " ").splitlines()[0]
    deps = {str((Path(config["cwd"]) / token).resolve()) for token in line.split(":", 1)[1].split()}
    old_deps = set(read_json(baseline / "r1/dependency-paths.json"))
    require(deps - old_deps == {str(target)} and old_deps - deps == {str(original_order)},
            "dependency delta is not just the ordering file")
    write_json(dest / "dependency-paths.json", sorted(deps))
    hashes = {f: hash_file(dest / f) for f in FILES}
    if index > 1:
        require(hashes == read_json(work / "r1/hashes.json"), "non-reproducible H1 result")
    write_json(dest / "hashes.json", hashes)
    check_inputs(files)
    print(f"R-H1 r{index}: {wall_ms:.2f} ms, {peak} KiB, zero linker warnings", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("retained", "baseline", "work"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--link", type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    retained, baseline, work = (p.resolve() for p in (args.retained, args.baseline, args.work))
    if args.link is None:
        prepare(retained, baseline, work)
    else:
        link(retained, baseline, work, args.link)


if __name__ == "__main__":
    main()
