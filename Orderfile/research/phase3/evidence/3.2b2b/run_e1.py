#!/usr/bin/env python3
"""Check the retained baseline locks and perform the three E1 links."""
import argparse
import csv
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("evidence", "e0", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    evidence, e0, work = args.evidence.resolve(), args.e0.resolve(), args.output.resolve()
    sys.path.insert(0, str(evidence))
    from run_pair import read_json, sha256, verify_paths, write_json

    g0 = evidence / "g0"
    for line in (g0 / "freeze.sha256").read_text().splitlines():
        digest, filename = line.split()
        assert sha256(g0 / filename) == digest, filename
    config = read_json(g0 / "experiment.json")
    lock = read_json(g0 / "link-input-lock.json")
    files = [item for kind in ("objects", "library_and_script_member_hashes", "metadata", "tools")
             for item in lock[kind]]
    verify_paths(files)
    cwd, wrap, cpu = Path(config["cwd"]), config["tool_wrapper"], config["cpu"]
    assert cpu in os.sched_getaffinity(0)
    assert subprocess.check_output([*wrap, "--version"], text=True) == (g0 / "lld.version.txt").read_text()
    e0_lock = read_json(e0 / "g0.json")
    before = read_json(e0 / "r1/ld.argv.json")
    opt = "--call-graph-profile-sort=none"
    assert before.count(opt) == 1
    for flag in ("--bp-startup-sort=none", "--bp-compression-sort=none", "--icf=none",
                 "--no-gc-sections", "--pack-dyn-relocs=none", "--threads=1"):
        assert before.count(flag) == 1
    assert not any(v.startswith(("--irpgo-profile", "--no-warn-symbol-ordering")) for v in before)
    order_arg = [v for v in before if v.startswith("--symbol-ordering-file=")]
    assert len(order_arg) == 1
    order = Path(order_arg[0].split("=", 1)[1])
    assert sha256(order) == sha256(e0 / "E0.order") == e0_lock["order_sha256"]
    startup = e0 / "startup-symbols.txt"
    assert sha256(startup) == e0_lock["startup_set_sha256"]
    names = order.read_text().splitlines()
    startup_names = startup.read_text().splitlines()
    assert len(names) == len(set(names)) == 199
    assert len(startup_names) == len(set(startup_names)) == 158 and set(startup_names) <= set(names)
    assert sha256(evidence / "3.2b1r/profiles/canonical.profdata") == e0_lock["profile_sha256"]
    for scope in e0_lock["original_90_percent_gates"].values():
        assert 100*scope["exact"] >= 90*scope["denominator"]
        assert 100*scope["mapped_training_bytes"] >= 90*scope["known_training_bytes"] > 0
    assert before == read_json(g0 / "R-A1.argv.json") + order_arg
    current = before.copy()
    current[before.index(opt)] = "--call-graph-profile-sort=cdsort"
    assert [c for a, c in zip(before, current) if a != c] == ["--call-graph-profile-sort=cdsort"]

    groups = {"R-A1": evidence / "links/R-A1", "R-A2": evidence / "links/R-A2", "R-E0": e0}
    comparison = {}
    for group, directory in groups.items():
        first = read_json(directory / "r1/hashes.json")
        argv = before if group == "R-E0" else read_json(g0 / f"{group}.argv.json")
        for i in range(1, 4):
            run = directory / f"r{i}"
            record = read_json(run / "command.json")
            assert record["cwd"] == str(cwd) and record["cpu"] == cpu
            assert record["argv"][-len(wrap)-len(argv):] == wrap + argv
            assert read_json(run / "ld.argv.json") == argv
            assert read_json(run / "resources.json")["returncode"] == 0
            assert read_json(run / "hashes.json") == first
            assert all(sha256(run / name) == digest for name, digest in first.items())
            assert (run / "ld.stderr.txt").stat().st_size == 0
        comparison[group] = first
    staging = Path(before[before.index("-o") + 1]).parent
    products = ("result.elf", "layout.map", "link.d")
    assert all(not (staging / filename).exists() for filename in products)
    budget = config["limits"]
    assert shutil.disk_usage(work).free >= budget["minimum_scratch_available_gib"] * 2**30
    edge_tsv = evidence / "audit/weighted-edges.tsv"
    graph = list(csv.DictReader(edge_tsv.open(), delimiter="\t"))
    assert len(graph) == 87 and sum(int(edge["weight"]) for edge in graph) == 1306
    dependencies = set(read_json(e0 / "r1/dependency-paths.json"))
    assert dependencies - {str(order)} == set(read_json(groups["R-A1"] / "r1/dependency-paths.json"))
    write_json(work / "g0.json", {
        "status": "PASS", "only_change": {"E0": opt, "E1": current[before.index(opt)]},
        "comparison_hashes": comparison, "e0_order_sha256": sha256(order),
        "fixed_startup_sha256": sha256(startup), "fixed_edges_sha256": sha256(edge_tsv),
        "original_90_percent_gates": e0_lock["original_90_percent_gates"],
        "release_input_lock_sha256": sha256(g0 / "link-input-lock.json"),
        "linker_sha256": sha256(Path(wrap[-1])), "profile_sha256": e0_lock["profile_sha256"], "cpu": cpu,
        "link_budget": budget, "requested_e1_links": 3, "verified_historical_links_per_group": 3,
        "acceptance": {
            "explicit_same_ISD_order": "no inversions, same 199-section prefix",
            "startup_file_and_va_pages": "must not increase vs E0 on either 4 KiB or 64 KiB",
            "text_thunks": "no growth versus E0",
            "abi_and_unwind": "keep ABI and effective unwind coverage",
            "call_distance": "measure E1-E0 separately from E1-A1 and E1-A2",
        },
    })
    print("G0 PASS: 9 archived links, 199 full-name entries, 158 fixed startup functions", flush=True)
    os.sched_setaffinity(0, {cpu})
    first_e1 = None
    for i in range(1, 4):
        verify_paths(files)
        assert sha256(order) == e0_lock["order_sha256"]
        assert all(not (staging / filename).exists() for filename in products)
        dest = work / f"r{i}"
        dest.mkdir()
        command = ["/usr/bin/time", "-f", "%M", "-o", str(dest / "peak-rss.txt"),
                   "/usr/bin/timeout", "--kill-after=2s", str(budget["wall_seconds_per_link"]), *wrap, *current]
        write_json(dest / "command.json", {"cwd": str(cwd), "argv": command, "cpu": cpu})
        write_json(dest / "ld.argv.json", current)

        def limit_address():
            size = budget["vsize_limit_kib"] * 1024
            resource.setrlimit(resource.RLIMIT_AS, (size, size))

        start = time.monotonic_ns()
        with (dest / "ld.stdout.txt").open("wb") as out, (dest / "ld.stderr.txt").open("wb") as err:
            process = subprocess.run(command, cwd=cwd, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
                                     stdout=out, stderr=err, preexec_fn=limit_address)
        wall = (time.monotonic_ns() - start) / 1e6
        peak = int((dest / "peak-rss.txt").read_text().splitlines()[-1])
        write_json(dest / "resources.json", {"wall_ms": wall, "peak_rss_kib": peak,
                                            "returncode": process.returncode})
        for filename in products:
            if (staging / filename).is_file():
                shutil.move(staging / filename, dest / filename)
        assert process.returncode == 0 and peak <= budget["peak_rss_kib_per_link"]
        assert not (dest / "ld.stderr.txt").read_bytes(), "Read diagnostics; never suppress warnings"
        assert (dest / "ld.stdout.txt").read_bytes() == (e0 / "r1/ld.stdout.txt").read_bytes()
        deps = (dest / "link.d").read_text().replace("\\\n", " ").splitlines()[0].split(":", 1)[1].split()
        observed = {str((cwd / path).resolve()) for path in deps}
        assert observed == dependencies, "Changed linker dependencies"
        write_json(dest / "dependency-paths.json", sorted(observed))
        hashes = {filename: sha256(dest / filename) for filename in
                  (*products, "ld.stdout.txt", "ld.stderr.txt", "dependency-paths.json")}
        write_json(dest / "hashes.json", hashes)
        assert first_e1 is None or hashes == first_e1, "Nonreproducible E1 ELF, Map or diagnostics"
        first_e1 = hashes
        print(f"R-E1 r{i}: {wall:.3f} ms, {peak} KiB", flush=True)
    verify_paths(files)
    write_json(work / "completion.json", {"status": "PASS", "repetitions": 3, "e1_hashes": first_e1})


if __name__ == "__main__":
    main()
