#!/usr/bin/env python3
"""Freeze E0 input, revalidate the three archived baseline links, then link E0 only."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("evidence", "output"):
        cli.add_argument("--" + key, type=Path, required=True)
    args = cli.parse_args()
    evidence, work = args.evidence.resolve(), args.output.resolve()
    original = evidence / "g0"
    aligned = evidence / "3.2b1r"
    sys.path.insert(0, str(evidence.parent.parent / "phase2/validator"))
    from elf import ELF

    for line in (original / "freeze.sha256").read_text().splitlines():
        digest, file = line.split()
        require(sha(original / file) == digest, f"Original G0 input changed: {file}")

    config = read(original / "experiment.json")
    lock = read(original / "link-input-lock.json")
    inputs = [item for key in ("objects", "library_and_script_member_hashes", "metadata", "tools")
              for item in lock[key]]

    def verify_inputs():
        for item in inputs:
            path = Path(item["path"])
            require(path.resolve() == Path(item["resolved"]) and sha(path) == item["sha256"],
                    f"Locked input changed: {path}")

    verify_inputs()
    cwd = Path(config["cwd"])
    wrap = config["tool_wrapper"]
    require(subprocess.check_output([*wrap, "--version"], text=True)
            == (original / "lld.version.txt").read_text(), "LLD version changed")
    off = read(original / "R-A1.argv.json")
    require(all(off.count(option) == 1 for option in (
        "--call-graph-profile-sort=none", "--bp-startup-sort=none", "--bp-compression-sort=none",
        "--icf=none", "--no-gc-sections", "--pack-dyn-relocs=none", "--threads=1",
    )), "Historical R-A1 switching parameters changed")
    require(not any(s.startswith(("--symbol-ordering-file", "--irpgo-profile", "--no-warn-symbol-ordering"))
                    for s in off), "Unexpected ordering, BP profile or warning suppression in R-A1")
    require(config["cpu"] in os.sched_getaffinity(0), "Historical CPU affinity unavailable")
    staging = Path(off[off.index("-o") + 1]).parent
    products = ("result.elf", "layout.map", "link.d")
    require(all(not (staging / file).exists() for file in products), "Occupied staging path")
    limits = config["limits"]
    require(shutil.disk_usage(work).free >= limits["minimum_scratch_available_gib"] * 2**30,
            "Not enough scratch space")

    reference = evidence / "links/R-A1"
    baseline_hashes = read(reference / "r1/hashes.json")
    baseline_deps = set(read(reference / "r1/dependency-paths.json"))
    for i in range(1, 4):
        run = reference / f"r{i}"
        command, resources = read(run / "command.json"), read(run / "resources.json")
        require(command["cwd"] == str(cwd) and command["cpu"] == config["cpu"]
                and command["argv"][-len(off)-len(wrap):] == wrap + off
                and read(run / "ld.argv.json") == off, "Baseline invocation differs")
        require(read(run / "hashes.json") == baseline_hashes
                and all(sha(run / file) == digest for file, digest in baseline_hashes.items())
                and resources["returncode"] == 0
                and not (run / "ld.stderr.txt").read_bytes(), "Archived baseline not reproducible")
    require({Path(item["resolved"]) for item in lock["objects"]} <= set(map(Path, baseline_deps)),
            "Baseline dependency receipt omits direct objects")

    history = read(aligned / "profile-receipt.json")
    profile = aligned / "profiles/canonical.profdata"
    raw_order = aligned / "profiles/canonical.order"
    require(sha(profile) == history["indexed_profile_sha256"] and sha(raw_order) == history["orderfile_sha256"],
            "Temporal profile or source order changed")
    native = Path(os.environ["TEMPORAL_SDK"]) / "sysroot"
    profdata = ["/usr/bin/qemu-arm-static", "-cpu", "cortex-a15", "-L", str(native),
                str(native / "usr/bin/llvm-profdata")]
    require("22.1.8" in subprocess.check_output([*profdata, "--version"], text=True),
            "llvm-profdata 22.1.8 required")
    require(subprocess.check_output([*profdata, "order", profile]) == raw_order.read_bytes(),
            "Canonical order does not replay byte-for-byte")

    markers = {"av_poc_phase_open", "av_poc_phase_first_frame", "av_poc_phase_flush", "av_poc_phase_end"}
    known_inline = {"codec_parameters_reset", "codec_parameters_copy_side_data",
                    "init_dequant_tables", "vlc_common_init"}

    def attribution(scope):
        return {r["profile_linkage_name"]: r for r in csv.DictReader(
            (aligned / f"mapping/aligned-{scope}-attribution.tsv").open(), delimiter="\t")}

    reference_rows = attribution("canonical")
    inline = {n for n, row in reference_rows.items() if row["classification"] == "RELEASE_INLINE_INSTANCE"}
    require(len(inline) == 4 and all(any(f"{len(source)}{source}" in n for n in inline)
                                    for source in known_inline), "Unexpected inline-only exclusions")
    source_names = [x for x in raw_order.read_text().splitlines() if x and not x.startswith("#")]
    require(len(source_names) == len(set(source_names)) == 207
            and set(source_names) == reference_rows.keys() | markers,
            "Invalid canonical names, duplicate names, or unexpected exclusions")
    names = [name for name in source_names if name not in inline | markers]

    baseline = ELF(reference / "r1/result.elf")
    final_names = {}
    for symbol in baseline.symbols(wanted=set(names)):
        if (symbol.type == 2 and 0 < symbol.section < len(baseline.sections)
                and baseline.sections[symbol.section].name == ".text" and symbol.size):
            final_names.setdefault(symbol.name, []).append((symbol.value, symbol.size))
    require(len(names) == 199 and all(len(final_names.get(n, [])) == 1 for n in names),
            "A kept order entry lacks one exact, nonzero final function. No fallback applies.")

    matched_rows = {}
    for scope in ("canonical", "startup"):
        receipt = read(aligned / f"mapping/aligned-{scope}-name-summary.json")
        span = read(aligned / f"mapping/aligned-{scope}-attribution.json")
        sha_source = aligned / f"profiles/{scope}.order"
        refs = attribution(scope)
        require(len(refs) == receipt["non_marker_identities"], "Phase scope changed")
        for n in refs:
            if n not in inline:
                require(refs[n]["exact_root_state"] == "EXACT_UNIQUE" and n in final_names,
                        f"{scope} has unexpected ambiguity: {n}")
        matched = len(set(names) & refs.keys())
        known = span["known_training_bytes_union"]
        mapped = span["unique_source_training_bytes_union"]
        require(100 * matched >= 90 * len(refs) and known > 0 and 100 * mapped >= 90 * known,
                f"Original 90% gates not met: {scope}")
        matched_rows[scope] = {"denominator": len(refs), "exact": matched,
                               "known_training_bytes": known, "mapped_training_bytes": mapped,
                               "profile_order_sha256": sha(sha_source)}

    startup = attribution("startup")
    startup_candidates = [name for name in startup if name in final_names]
    require(len(startup_candidates) == 158, "Frozen startup population changed")
    candidate_order = work / "E0.order"
    candidate_order.write_text("".join(name + "\n" for name in names))
    (work / "startup-symbols.txt").write_text("".join(name + "\n" for name in startup_candidates))
    e0 = off + [f"--symbol-ordering-file={candidate_order}"]
    write(work / "R-E0.argv.json", e0)
    gate = {"status": "PASS", "selector": "keep canonical llvm-profdata order, omit source comments, "
            "remove only four named PoC markers and four inline-only names, preserve all remaining ranks",
            "excluded_markers": sorted(markers), "excluded_inline_only": sorted(inline),
            "rank_count": len(names), "original_90_percent_gates": matched_rows,
            "fixed_startup_symbols": len(startup_candidates), "archived_A1_repetitions_verified": 3,
            "locked_direct_object_count": len(lock["objects"]), "input_file_lock_sha256": sha(original / "link-input-lock.json"),
            "profile_sha256": sha(profile), "original_order_sha256": sha(raw_order), "order_sha256": sha(candidate_order),
            "startup_set_sha256": sha(work / "startup-symbols.txt"),
            "A1_elf_sha256": baseline_hashes["result.elf"], "A1_map_sha256": baseline_hashes["layout.map"],
            "A1_build_id": baseline.build_id, "A1_argv_sha256": sha(original / "R-A1.argv.json"),
            "limits": limits, "acceptance": {"no_text_growth": True, "no_thunk_count_or_byte_growth": True,
                                            "new_unexplained_thunk_kind": "HOLD", "required_repeated_links": 3,
                                            "unexpected_link_warning": "HOLD"},
            "args_delta": ["--symbol-ordering-file=@RUN@/E0.order"],
            "f0_conflict_sha256": sha(aligned / "root-collision.tsv")}
    write(work / "g0.json", gate)
    print("G0 PASS", matched_rows, flush=True)

    os.sched_setaffinity(0, {config["cpu"]})
    stored = None
    for i in range(1, 4):
        verify_inputs()
        require(sha(candidate_order) == gate["order_sha256"], "Ordering file changed after G0")
        require(all(not (staging / name).exists() for name in products), "Staging path occupied")
        dest = work / f"r{i}"
        dest.mkdir()
        record = ["/usr/bin/time", "-f", "%M", "-o", str(dest / "peak-rss.txt"),
                  "/usr/bin/timeout", "--kill-after=2s", str(limits["wall_seconds_per_link"]), *wrap, *e0]
        write(dest / "ld.argv.json", e0)
        write(dest / "command.json", {"cwd": str(cwd), "argv": record, "cpu": config["cpu"]})

        def address_limit():
            cap = limits["vsize_limit_kib"] * 1024
            resource.setrlimit(resource.RLIMIT_AS, (cap, cap))

        start = time.monotonic_ns()
        with (dest / "ld.stdout.txt").open("wb") as stdout, (dest / "ld.stderr.txt").open("wb") as stderr:
            process = subprocess.run(record, cwd=cwd, stdout=stdout, stderr=stderr,
                                     env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, preexec_fn=address_limit)
        peak = int((dest / "peak-rss.txt").read_text().splitlines()[-1])
        write(dest / "resources.json", {"wall_ms": (time.monotonic_ns() - start) / 1e6,
                                       "peak_rss_kib": peak, "returncode": process.returncode})
        for name in products:
            if (staging / name).is_file():
                shutil.move(staging / name, dest / name)
        require(process.returncode == 0 and peak <= limits["peak_rss_kib_per_link"],
                f"E0 link or resource gate failed at r{i}")
        require(not (dest / "ld.stderr.txt").read_bytes(), f"E0 link diagnostic at r{i}")
        deps = (dest / "link.d").read_text().replace("\\\n", " ").splitlines()[0].split(":", 1)[1].split()
        observed = {str((cwd / path).resolve()) for path in deps}
        require(observed - {str(candidate_order)} == baseline_deps, "Link dependencies differ")
        require((dest / "ld.stdout.txt").read_bytes() == (reference / "r1/ld.stdout.txt").read_bytes(),
                "Selected input/archive trace differs")
        write(dest / "dependency-paths.json", sorted(observed))
        hashes = {name: sha(dest / name) for name in
                  (*products, "ld.stdout.txt", "ld.stderr.txt", "dependency-paths.json")}
        write(dest / "hashes.json", hashes)
        require(stored is None or hashes == stored, "E0 repeated outputs differ")
        stored = hashes
        print(f"R-E0 r{i} {peak} KiB", flush=True)
    verify_inputs()
    write(work / "completion.json", {"status": "PASS", "A1": 3, "E0": 3, "E0_hashes": stored})


if __name__ == "__main__":
    main()
