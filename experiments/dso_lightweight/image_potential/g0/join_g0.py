#!/usr/bin/env python3
"""Join historical DSO removal contexts to immutable G0 mapping observations."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import statistics

IMAGES = ("baseline", "icf", "relr")
INVENTORIES = {
    "baseline": "experiments/quickbuild_image_validation/p0/baseline-elf-details.json.gz",
    "icf": "experiments/quickbuild_image_validation/p0/icf-elf-details.json.gz",
    "relr": "experiments/guarded_relr_image_validation/1245047/candidate-elf-details.json.gz",
}
FOCUS = {
    "/usr/lib/libstdc++.so.6.0.33": "libstdc++.so.6",
    "/usr/lib/libcrypto.so.3": "libcrypto.so.3",
    "/usr/lib/libgio-2.0.so.0.8000.5": "libgio-2.0.so.0",
    "/usr/lib/libattr.so.1.1.2501": "libattr.so.1",
    "/usr/lib/libpsl.so.5.3.2": "libpsl.so.5",
}
METRICS = ("pss_kib", "private_dirty_kib")
G0_COMMIT = "51b09bc6463bca0de6afbf22cb947329c2f6a1eb"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified(path, digest):
    if sha256(path) != digest:
        raise ValueError(f"source digest mismatch: {path}")


def read_csv(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="") as stream:
        yield from csv.DictReader(stream)


def write_table(path, fields, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def model_rows(static):
    paths = ("edges.csv.gz", "contexts.csv.gz")
    hashes = {name: value for value, name in map(str.split, (static / "RESULTS.sha256").read_text().splitlines())}
    for file in paths:
        verified(static / file, hashes[file])
    edges = {(r["image"], r["owner"], r["edge_index"]): r for r in read_csv(static / paths[0])
             if r["namespace"] == "runtime" and r["effect"] == "exec-closure-drop"}
    contexts = {}
    for row in read_csv(static / paths[1]):
        if row["namespace"] != "runtime" or row["root_has_interp"] != "1" or row["lost"] == "[]":
            continue
        key = (row["owner"], row["edge_index"], row["needed"], row["root"], tuple(sorted(json.loads(row["lost"]))))
        edge = edges[(row["image"], row["owner"], row["edge_index"])]
        assert edge["needed"] == row["needed"]
        contexts.setdefault(key, {})[row["image"]] = edge
    return contexts


def read_inventory(workspace):
    return {label: {r["path"]: r for r in json.load(gzip.open(workspace / name, "rt"))}
            for label, name in INVENTORIES.items()}


def g0_mappings(g0, manifest):
    data = json.loads(manifest.read_text())
    hashes = {item["name"]: item["sha256"] for item in data["files"]}
    files = ["analyze.py", "device-hashes.local.txt", "capture-manifest.json", "aggregate.json"]
    for name in files:
        verified(g0 / name, hashes[name])
    capture = json.loads((g0 / "capture-manifest.json").read_text())
    spec = importlib.util.spec_from_file_location("saved_g0_analyze", g0 / "analyze.py")
    analyze = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(analyze)
    process, maps = {}, defaultdict(lambda: defaultdict(list))
    aggregate = {x["snapshot"]: x for x in json.loads((g0 / "aggregate.json").read_text())["snapshots"]}
    for item in capture:
        snapshot = item["index"]
        file = item["file"]
        assert item["sha256"] == hashes[file]
        files.append(file)
        verified(g0 / file, hashes[file])
        _, blocks = analyze.read_blocks(g0 / file)
        _, procs, vmas, exclusions = analyze.process_snapshot(blocks, snapshot)
        assert len(procs) == aggregate[snapshot]["valid_userspace_processes"]
        assert len(vmas) == aggregate[snapshot]["file_mappings"]
        assert dict(exclusions) == aggregate[snapshot]["exclusions"]
        assert all(sum(p[m] for p in procs) == aggregate[snapshot]["process_aggregate"][m] for m in METRICS)
        for row in procs:
            process[(snapshot, row["pid"], row["starttime"])] = row
        for row in vmas:
            maps[(snapshot, row["pid"], row["starttime"])][row["path"]].append(row)
    device = {}
    for line in (g0 / "device-hashes.local.txt").read_text().splitlines():
        if match := re.fullmatch(r"([0-9a-f]{64})\s+(/\S+)", line.strip()):
            device[match[2]] = match[1]
    return process, maps, device, sorted(aggregate), {name: hashes[name] for name in files}


def identity(path, device, inventory):
    if path not in device:
        return "hash-unknown", []
    prior = [label for label, records in inventory.items() if path in records]
    same = [label for label in prior if inventory[label][path]["sha256"] == device[path]]
    return ("hash-match" if same else "hash-mismatch" if prior else "no-inventory-path"), same


def exposures(members, maps, rounds):
    process_counts, pss, dirty = [], [], []
    for snapshot in rounds:
        enabled = {(key, path) for key, path in members if key[0] == snapshot}
        vmas = [v for key, path in enabled for v in maps[key][path]]
        process_counts.append(len({key for key, _ in enabled}))
        pss.append(sum(row["pss_kib"] for row in vmas))
        dirty.append(sum(row["private_dirty_kib"] for row in vmas))
    return dict(mapped_processes_by_round=process_counts, pss_kib_by_round=pss,
                private_dirty_kib_by_round=dirty, pss_kib_median=statistics.median(pss),
                private_dirty_kib_median=statistics.median(dirty))


def alternative_requests(resident, keys, maps, soname, exact, exclude):
    return sorted({p for k in keys for p in maps[k] if p not in exclude
                   and p in exact and soname in exact[p]["needed"] and resident in maps[k]})


def correlate(contexts, process, maps, device, inventory, rounds):
    exact = {}
    for path in device:
        _, matched = identity(path, device, inventory)
        if matched:
            exact[path] = inventory[matched[0]][path]
            assert all(inventory[label][path]["needed"] == exact[path]["needed"] for label in matched)
    roots = defaultdict(set)
    mapping_by_path = defaultdict(set)
    for key, row in process.items():
        roots[row["exe"]].add(key)
        for path in maps[key]:
            mapping_by_path[path].add(key)
    results, scored = [], []
    by_edge = defaultdict(set)
    edge_roots = defaultdict(set)
    edge_labels = {}
    coverage = Counter()
    for (owner, index, needed, root, lost), variants in sorted(contexts.items()):
        coverage["model_contexts"] += 1
        edges = list(variants.values())
        assert len({(e["target"], e["kind"]) for e in edges}) == 1
        target, kind = edges[0]["target"], edges[0]["kind"]
        by_exe = roots[root]
        owner_observed = by_exe & mapping_by_path[owner]
        # Only count a path-level candidate observation when all three historical
        # endpoints are in the same process. /proc/exe supplies the root identity.
        observed = owner_observed & mapping_by_path[target]
        coverage["exe_observed_contexts"] += bool(by_exe)
        coverage["owner_observed_contexts"] += bool(owner_observed)
        coverage["endpoints_comapped_contexts"] += bool(observed)
        coverage["loss_member_comapped_contexts"] += any(observed & mapping_by_path[path] for path in lost)
        coverage["all_loss_members_comapped_contexts"] += bool(observed.intersection(*(mapping_by_path[p] for p in lost)))
        paths = {root, owner, target, *lost}
        hashes = {path: identity(path, device, inventory) for path in sorted(paths)}
        declared = [label for label in variants if all(label in match for _, match in hashes.values())]
        coverage["hash_matched_endpoint_and_lost_contexts"] += bool(
            declared and observed.intersection(*(mapping_by_path[p] for p in lost))
        )
        results.append(dict(historical_root=root, historical_owner=owner, historical_needed=needed,
                            historical_target=target, edge_index=index, kind=kind, images=sorted(variants),
                            historical_lost_paths=lost, g0_exe_rounds=sorted({k[0] for k in by_exe}),
                            g0_owner_rounds=sorted({k[0] for k in owner_observed}),
                            g0_endpoint_rounds=sorted({k[0] for k in observed}), path_identities=hashes))
        for path in lost:
            keys = observed & mapping_by_path[path]
            if not keys:
                continue
            # This name comes from the historical graph. A positive result
            # confirms a request in a byte-matched co-mapped consumer only.
            old_sonames = {inventory[label][path]["soname"] or Path(path).name for label in variants}
            requesters = sorted({p for name in old_sonames
                                 for p in alternative_requests(path, keys, maps, name, exact, {owner, *lost})})
            edge_key = (owner, index)
            pairs = {(key, path) for key in keys}
            by_edge[edge_key].update(pairs)
            edge_roots[edge_key].add(root)
            edge_labels[edge_key] = needed, kind
            measurement = exposures(pairs, maps, rounds)
            scored.append(dict(
                historical_root=root, historical_owner=owner, historical_needed=needed, historical_target=target,
                edge_index=index, kind=kind, historical_lost_path=path,
                root_identity=hashes[root][0], owner_identity=hashes[owner][0],
                target_identity=hashes[target][0], lost_path_identity=hashes[path][0],
                exact_co_mapped_other_needed_requesters=requesters, **measurement,
            ))
    scored.sort(key=lambda r: (-r["pss_kib_median"], r["historical_root"], r["historical_owner"],
                               r["historical_needed"], r["historical_lost_path"]))
    coverage["positive_context_loss_path_rows"] = len(scored)
    coverage["observed_consumer_exe_paths"] = len({r["historical_root"] for r in scored})
    coverage["observed_historic_edge_keys"] = len({(r["historical_owner"], r["edge_index"]) for r in scored})
    coverage["observed_distinct_loss_paths"] = len({r["historical_lost_path"] for r in scored})
    coverage["observed_ordinary_contexts"] = sum(
        e["kind"] == "ordinary" and bool(e["g0_endpoint_rounds"]) for e in results
    )
    exposure = []
    for (owner, index), pairs in sorted(by_edge.items()):
        needed, kind = edge_labels[owner, index]
        exposure.append(dict(
            historical_owner=owner, edge_index=index, historical_needed=needed, kind=kind,
            observed_old_root_count=len(edge_roots[owner, index]), **exposures(pairs, maps, rounds),
        ))
    exposure.sort(key=lambda r: (-r["pss_kib_median"], r["historical_owner"], r["historical_needed"]))
    return coverage, results, scored, exposure, exact, mapping_by_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--g0", type=Path, required=True)
    parser.add_argument("--g0-manifest", type=Path, required=True, help="extract from pinned publish commit 51b09bc")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    contexts = model_rows(args.static)
    inventory = read_inventory(args.workspace)
    process, maps, device, rounds, hashes = g0_mappings(args.g0, args.g0_manifest)
    counts, results, scored, exposure, exact, mapping_by_path = correlate(contexts, process, maps, device, inventory, rounds)
    gems, groups = [], []
    for path, soname in FOCUS.items():
        keys = mapping_by_path[path]
        match, images = identity(path, device, inventory)
        historical_losses = sum(path in key[-1] for key in contexts)
        historical_owner_contexts = sum(path == key[0] for key in contexts)
        historical_positive = [r for r in scored if r["historical_lost_path"] == path]
        gem = dict(path=path, observed_device_sha256=device.get(path, "UNKNOWN"), device_path_inventory_status=match,
                   exact_inventory_images=images, historical_lost_contexts=historical_losses,
                   historical_owner_contexts=historical_owner_contexts,
                   current_comapped_historical_lost_contexts=len(historical_positive),
                   exact_co_mapped_needed_requesters=alternative_requests(path, keys, maps, soname, exact, {path}),
                   **exposures({(k, path) for k in keys}, maps, rounds))
        gems.append(gem)
        observed = defaultdict(set)
        for key in keys:
            observed[process[key]["exe"], process[key]["name"]].add(key)
        for (exe, name), group in sorted(observed.items()):
            groups.append(dict(path=path, exe=exe, process_name=name,
                               **exposures({(k, path) for k in group}, maps, rounds)))
    args.out.mkdir(parents=True, exist_ok=True)
    for filename, rows in (("idle-observed.tsv", scored), ("edge-exposure.tsv", exposure),
                           ("focus-consumers.tsv", groups), ("focus-hotspots.tsv", gems)):
        if rows:
            data = [{k: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v for k, v in r.items()} for r in rows]
            write_table(args.out / filename, list(data[0]), data)
    (args.out / "all-contexts.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    summary = dict(source_commit=G0_COMMIT, static_image_labels=IMAGES, g0_input_sha256=hashes,
                   static_input_sha256={file: sha256(args.static / file)
                                        for file in ("edges.csv.gz", "contexts.csv.gz")},
                   inventory_sha256={label: sha256(args.workspace / path)
                                     for label, path in INVENTORIES.items()},
                   g0_manifest_sha256=sha256(args.g0_manifest), valid_processes_by_round=[
                       sum(key[0] == i for key in process) for i in rounds
                   ], sampled_device_path_hashes=len(device), exact_matched_device_paths=len(exact),
                   counts=dict(counts), focus=gems)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(dict(counts=counts, focus=gems, first_rows=scored[:4]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
