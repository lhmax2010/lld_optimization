"""Independent CLI repeats for retained real acquisitions and cluster-tie fixtures."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from capture import COLLECTION, EXTERNAL, index_map, record
from core import Inputs, SCHEMA
from provenance import artifact, command, descriptor, digest, need, read, sha, write

HERE = Path(__file__).resolve().parent
RUNS = 24


def label_path(value):
    label, sep, path = value.partition("=")
    need(sep and label and label.replace("-", "").isalnum(), "use label=/absolute/path")
    return label, Path(path).resolve()


def upgrade_legacy_fixture(work, out):
    """Reconstruct only the source facts actually retained in the Phase 1 fixture."""
    out.mkdir()
    input_bp = work/"llvm-bp.json"
    old = read(input_bp)
    raw = old["profile"]["inputs"]
    token = "retained-demo-"+sha(input_bp)
    tool = artifact(work, old["tools"]["llvm_profdata"])
    bid = old["training"]["build_id"]
    captures = []
    for item in raw:
        origin, = item["traces"]
        path = artifact(work, item["artifact"])
        row = record(tool, path, bid, token, origin["run"], origin["process"], origin["scenario"])
        captures.append({**row, "origin_evidence": [descriptor(input_bp), descriptor(work/"receipt.json")]})
    collection = out/"collection.json"
    write(collection, {"schema": COLLECTION, "source": EXTERNAL, "collection_id": token,
                       "build_id": bid, "records": captures})
    indexed, index = work/"native.profdata", out/"indexed.json"
    write(index, index_map(collection, indexed, captures))
    for strategy in ("llvm-bp", "google"):
        inputs = {**read(work/f"{strategy}.json"), "schema": SCHEMA}
        profile = {"format": "profraw", "collection": descriptor(collection)}
        if strategy == "google":
            profile.update(format="profdata", indexed=descriptor(indexed), index=descriptor(index))
        inputs["profile"] = profile
        write(out/f"{strategy}.json", inputs)
    return out


def cases_job(assets, folder, workers):
    folder.mkdir()

    def one(item):
        label, manifest, seed = item
        out = folder/label/f"seed-{seed:02}"
        command([sys.executable, "-B", HERE/"core.py", "generate", "--manifest", manifest, "--out", out], seed=seed)
        receipt = read(out/"generation/generation.json")
        return label, tuple(receipt["outputs"][key] for key in ("native.order", "release.order")), receipt["profile"]

    records = {}
    tasks = [(label, manifest, seed) for label, manifest in assets.items() for seed in range(RUNS)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for label, pair, profile in pool.map(one, tasks):
            row = records.setdefault(label, {"native_release_hash_counts": Counter(), "trace_sha256": set()})
            row["native_release_hash_counts"][pair] += 1
            row["trace_sha256"].add(profile["trace_sequence_sha256"])
    for label, item in records.items():
        counts, traces = item["native_release_hash_counts"], item["trace_sha256"]
        need(len(counts) == len(traces) == 1, f"fixed input differs across processes: {label}")
        pair, = counts
        records[label] = {"native_sha256": pair[0], "release_sha256": pair[1], "count": counts[pair],
                          "trace_sha256": next(iter(traces)), "outer_seeds": list(range(RUNS))}
    return records


def equal_clusters():
    lists = [["z", "za"], ["a", "ab"], ["g", "ga"], ["d", "da"]]
    output = Counter(command([sys.executable, "-B", HERE/"google_adapter.py"],
                        input_text=json.dumps(lists), seed=seed).stdout for seed in range(RUNS))
    need(len(output) == 1, "equal-size disconnected clusters are unstable")
    native = json.loads(next(iter(output)))
    need(native == [*lists[1], *lists[3], *lists[2], *lists[0]], "equal-cluster tie-break is not lexical")
    return {"label": "SYNTHETIC_TEST_FIXTURE", "count": RUNS, "trace_sha256": digest(lists),
            "native_sha256": sha256(("\n".join(native)+"\n").encode()).hexdigest(),
            "release_sha256": None, "ordered": native}


def varied_google_seeds(assets, expected=None):
    records = {}
    for label, manifest in assets.items():
        inputs = Inputs(manifest)
        if inputs.strategy != "google":
            continue
        with TemporaryDirectory(prefix="generic-google-seeds-") as scratch:
            _, traces, profile = inputs.profile.native(inputs.profdata, Path(scratch))
        need(all(weight == 1 for weight, _ in traces), "Google requires unit-weight traces")
        payload = json.dumps([trace for _, trace in traces])
        outputs = Counter()
        for seed in range(RUNS):
            ranked = json.loads(command([sys.executable, "-B", HERE/"google_adapter.py"],
                                        input_text=payload, seed=seed).stdout)
            outputs[sha256(("\n".join(ranked)+"\n").encode()).hexdigest()] += 1
        need(len(outputs) == 1, f"Google adapter differs across interpreter hash seeds: {label}")
        native, = outputs
        if expected is not None:
            need(native == expected[label]["native_sha256"], f"Google adapter and Generation disagree: {label}")
        records[label] = {"native_sha256": native, "count": outputs[native], "adapter_seeds": list(range(RUNS)),
                          "trace_sha256": profile["trace_sequence_sha256"]}
    need(records, "at least one Google manifest is required")
    return records


def validate_retained_fixture(root, assets, legacy, results):
    for label, original in legacy.items():
        for strategy in ("llvm-bp", "google"):
            case = f"{label}-{strategy}"
            manifest = assets[case]
            work = root/case/"seed-00"
            for phase in ("replay", "verify"):
                command([sys.executable, "-B", HERE/"core.py", phase, "--manifest", manifest, "--out", work])
            name = read(manifest)["dso_name"]
            for variant in ("baseline", "ordered"):
                dso = work/"replay"/variant/name
                for route, value, expected in (("east", 4, "19"), ("west", 7, "36"), ("held-out", 9, "46 34")):
                    need(command([original/"oracle", dso, route, value]).stdout.strip() == expected,
                         "retained fixture oracle mismatch")
            old = original/strategy/"generation"
            updated = work/"generation"
            previous = (old/"release.order").read_text().splitlines()
            current = (updated/"release.order").read_text().splitlines()
            need(set(previous) == set(current), "determinism remediation changed fixture membership")
            results[case].update({"legacy_native_sha256": sha(old/"native.order"),
                                  "legacy_release_sha256": sha(old/"release.order"),
                                  "changed_release_positions": sum(a != b for a,b in zip(previous,current,strict=True)),
                                  "placed_ranks": read(work/"replay/layout.json")["placed_ranks"],
                                  "held_out_result": "46 34"})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=label_path, action="append", default=[])
    p.add_argument("--legacy-demo", type=label_path, action="append", default=[])
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--google-seed-check-only", action="store_true", help="exercise the real adapter with seeds 0–23")
    args = p.parse_args()
    need(1 <= args.workers <= 4, "bounded shared-host workers must be 1–4")
    out = args.out.resolve()
    out.mkdir()
    assets = dict(args.manifest)
    legacy = dict(args.legacy_demo)
    for label, source in legacy.items():
        converted = upgrade_legacy_fixture(source, out/(label+"-manifest"))
        for strategy in ("llvm-bp", "google"):
            assets[f"{label}-{strategy}"] = converted/f"{strategy}.json"
    if args.google_seed_check_only:
        write(out/"google-adapter-seeds.json", {"status": "PASS", "real_fixed_profiles": varied_google_seeds(assets)})
        return
    records = cases_job(assets, out/"runs", args.workers)
    validate_retained_fixture(out/"runs", assets, legacy, records)
    write(out/"determinism.json", {"status": "PASS", "real_fixed_profiles": records,
                                  "adapter_seed_checks": varied_google_seeds(assets, records),
                                  "equal_clusters": equal_clusters()})
    print(f"PASS: {len(records)*RUNS} independent real-profile Generations and {RUNS} cluster-tie trials")


if __name__ == "__main__":
    main()
