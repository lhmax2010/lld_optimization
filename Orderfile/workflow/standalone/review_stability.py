#!/usr/bin/env python3
"""Recompute the independent review's collection variants from its 12 retained profiles."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from evidence import file_sha, native_traces, need, order_names, write_json
from workflow import HERE, hash_json, read


def recompute(raw_root, profdata, work):
    sys.path.insert(0, str(HERE.parent/"vendor/chromium"))
    from cluster import Clustering

    def llvm(*args):
        return subprocess.check_output([profdata, *map(str, args)], text=True)

    published = read(HERE/"evidence/RUN_RECEIPT.json")
    need(file_sha(profdata) == published["source_and_tools"]["llvm_tool_sha256"]["llvm-profdata"],
         "profdata differs from the frozen reference")
    corpus, raw = {}, {}
    for scenario in ("training-a", "training-b"):
        for count in range(1, 7):
            run = f"{scenario}-{count}"
            paths = list((raw_root/run).glob("*.profraw"))
            need(len(paths) == 1, f"wrong raw file count for {run}")
            path, = paths
            ids, traces = native_traces(llvm("show", "--binary-ids", "--temporal-profile-traces", path))
            need(len(ids) == len(traces) == 1 and traces[0][0] == 1, f"unexpected collector shape for {run}")
            raw[run] = path
            corpus[run] = traces[0][1]
    variants = {}
    for scenario in ("training-a", "training-b"):
        groups = {}
        for run, sequence in corpus.items():
            if run.startswith(scenario):
                groups.setdefault(tuple(sequence), []).append(run)
        variants[scenario] = list(groups.values())
    rows = []
    b = "training-b-1"
    for group in variants["training-a"]:
        a = group[0]
        index, order = work/"merged.profdata", work/"bp.order"
        llvm("merge", "--num-threads=1", "--temporal-profile-trace-reservoir-size=2",
             f"--temporal-profile-max-trace-length={max(len(corpus[a]), len(corpus[b]))}",
             raw[a], raw[b], "-o", index)
        proof_ids, traces = native_traces(llvm("show", "--binary-ids", "--temporal-profile-traces", index))
        need(len(proof_ids) == 1 and traces == [(1, corpus[a]), (1, corpus[b])], "merge changed review traces")
        llvm("order", index, "-o", order)
        google = Clustering.ClusteredSymbolLists([corpus[a], corpus[b]], None)
        names = set(corpus[a]) | set(corpus[b])
        need(set(google) == set(order_names(order.read_text())) == names, "algorithm dropped review identities")
        g = work/"google.order"
        g.write_text("\n".join(google)+"\n")
        rows.append({"training_a": a, "training_b": b, "merge_sha256": file_sha(index),
                     "bp_native_sha256": file_sha(order), "google_native_sha256": file_sha(g)})
    runs = {name: {"raw_sha256": file_sha(path), "trace_sha256": hash_json(corpus[name]),
                   "unique_functions": len(set(corpus[name]))} for name, path in raw.items()}
    return {"source": "CLAUDE_CODE_RETAINED_RAW_PROFILES_OFFLINE_RECOMPUTE",
            "profdata_sha256": file_sha(profdata), "runs": runs, "identical_trace_groups": variants,
            "first_training_a_divergence_1_based": next(
                (i for i, row in enumerate(zip(*(corpus[r[0]] for r in variants["training-a"])), 1)
                 if len(set(row)) > 1), None),
            "variant_generation": rows,
            "representative_traces": {group[0]: corpus[group[0]]
                                      for groups in variants.values() for group in groups},
            "distinct_generator_outputs": {kind: len(Counter(row[kind+"_native_sha256"] for row in rows))
                                           for kind in ("bp", "google")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-raw-root", type=Path, required=True)
    parser.add_argument("--profdata", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.out.parent) as work:
        result = recompute(args.review_raw_root, args.profdata, Path(work))
    write_json(args.out, result)


if __name__ == "__main__":
    main()
