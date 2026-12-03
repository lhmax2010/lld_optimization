"""Generate Google Clustering and LLVM BP orders from the same real training traces."""
import argparse
import csv
import hashlib
from pathlib import Path
import subprocess
import sys

WORKFLOW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKFLOW / "llvm"))
from release import ARCHIVE, check, ordered_names, parse_order, read, sha, write_json
sys.path.insert(0, str(ARCHIVE / "3.2b1"))
from map_identity import source_key
from profile_metrics import MARKERS, parse_trace

MERGE = ("merge", "--num-threads=1", "--temporal-profile-trace-reservoir-size=8",
         "--temporal-profile-max-trace-length=4096")


def profdata(sdk, *args, stdout=None):
    sysroot = sdk / "sysroot"
    subprocess.run(["qemu-arm-static", "-cpu", "cortex-a15", "-L", sysroot,
                    sysroot / "usr/bin/llvm-profdata", *args], stdout=stdout, check=True, timeout=45)


def show(sdk, profile, output):
    with output.open("xb") as stdout:
        profdata(sdk, "show", "--temporal-profile-traces", "--binary-ids", profile, stdout=stdout)


def name_of(identity):
    return identity.rsplit(";", 1)[-1]


def first_frame(trace):
    markers = [trace.index(m) for m in MARKERS]
    check(markers == sorted(markers), "invalid program phase marker order")
    return trace[:markers[1]]


def edit_trace_prefix(source, original, prefixes):
    """Change only the trace name lists in LLVM's export, retaining its real counters."""
    header, payload = source.split(":temporal_prof_traces\n", 1)
    trace_data, records = payload.split("\n\n", 1)
    lines = trace_data.splitlines()
    indexes = (1, 3, 5, 8)
    check(len(lines) == 10 and [int(lines[i]) for i in indexes] == [2, 2, 1, 1],
          "unexpected LLVM Temporal trace stream, reservoir or weights")
    for index, full, early in zip((6, 9), original, prefixes, strict=True):
        check(lines[index].split(",") == [*full, ""] and early == first_frame(full),
              "text export trace does not match the observed profile")
        lines[index] = ",".join([*early, ""])
    projected = header + ":temporal_prof_traces\n" + "\n".join(lines) + "\n\n" + records
    return projected, records


def generate(sdk, v01, policy, work):
    vendor = WORKFLOW / "vendor/chromium"
    check(all(sha(vendor/file) == policy["chromium"][key] for file, key in
              (("cluster.py", "source_sha256"), ("LICENSE", "license_sha256"))),
          "Chromium vendor source or license changed")
    sys.path.insert(0, str(vendor))
    from cluster import Clustering

    old = WORKFLOW/"llvm/evidence"
    check(sha(sdk/"sysroot/usr/bin/llvm-profdata") == read(old/"g0.json")["tool_hashes"]["llvm-profdata"],
          "llvm-profdata input changed")
    proof = read(old/"profile-receipt.json")
    expected = ordered_names(WORKFLOW/"ffmpeg.order")
    check(sha(WORKFLOW/"ffmpeg.order") == read(old/"identity.json")["ffmpeg_order_sha256"],
          "original rank file changed")
    with (old/"symbol-identity.tsv").open() as f:
        identities = {r["symbol"]: r for r in csv.DictReader(f, delimiter="\t")}
    check(set(expected) == {n for n, r in identities.items() if r["disposition"] == "INCLUDED"},
          "archived rank attribution changed")

    inputs = [v01/"collection"/f"{case}.profraw" for case in ("AUD1", "SVA1")]
    traces = []
    source_hashes = {}
    for raw in inputs:
        case = raw.stem
        check(sha(raw) == proof["cases"][case]["raw_sha256"], "training raw profile changed")
        report = work/f"{case}.trace"
        show(sdk, raw, report)
        seqs, seen = parse_trace(report)
        check(len(seqs) == seen == 1 and proof["dso_build_id"] in report.read_text(),
              "missing independent trace or training Build ID")
        traces.append(seqs[0])
        source_hashes[case] = {"profraw_sha256": sha(raw), "trace_sha256": sha(report),
                               "full_events": len(seqs[0]), "first_frame_prefix_events": len(first_frame(seqs[0]))}
    native = work/"full.profdata"
    profdata(sdk, *MERGE, *inputs, "-o", native)
    check(sha(native) == proof["indexed_profile_sha256"], "real raw merge differs from v0.1")
    by_name = {}
    for identity in dict.fromkeys(item for trace in traces for item in trace):
        name = name_of(identity)
        check(name in identities and name not in by_name, "unregistered or ambiguous training identity")
        source, sep, _ = identity.partition(";")
        recorded = identities[name]["profile_source"]
        check(source_key(source) == recorded if sep else recorded == "NOT_RECORDED",
              "trace TU differs from v0.1 evidence")
        by_name[name] = identity
    check(set(by_name) == set(identities), "frozen training identity universe changed")
    google_native = Clustering.ClusteredSymbolLists(traces, None)
    check(len(google_native) == len(by_name) and set(google_native) == set(by_name.values()),
          "Chromium algorithm failed to produce a permutation of the original trace identities")
    expected_names = set(expected)
    google_names = [name_of(n) for n in google_native if name_of(n) in expected_names]

    early = [first_frame(trace) for trace in traces]
    full_text = work/"full.proftext"
    profdata(sdk, *MERGE, "--text", native, "-o", full_text)
    projected, counters = edit_trace_prefix(full_text.read_text(), traces, early)
    prefix_text, prefix_profile = work/"startup.proftext", work/"startup.profdata"
    prefix_text.write_text(projected)
    profdata(sdk, *MERGE, prefix_text, "-o", prefix_profile)
    report = work/"startup.trace"
    show(sdk, prefix_profile, report)
    startup, seen = parse_trace(report)
    check(startup == early and seen == len(traces), "startup-only trace prefix verification failed")
    roundtrip = work/"startup-roundtrip.proftext"
    profdata(sdk, *MERGE, "--text", prefix_profile, "-o", roundtrip)
    check(roundtrip.read_bytes() == prefix_text.read_bytes(), "startup projection changed exported counts or metadata")
    native_order = work/"startup.native-order"
    profdata(sdk, "order", prefix_profile, "-o", native_order)
    startup_names = []
    for source, name in parse_order(native_order):
        check(name in by_name and (source or "NOT_RECORDED") == identities[name]["profile_source"],
              "startup BP output changed a training identity")
        if name in expected_names:
            startup_names.append(name)
    expected_startup = set(ordered_names(ARCHIVE/"3.2b2a/startup-symbols.txt"))
    check(len(expected_startup) == len(startup_names) == policy["scope"]["startup_functions"]
          and set(startup_names) == expected_startup, "startup BP does not preserve the frozen 158-name scope")
    check(len(google_names) == len(expected) == policy["scope"]["full_order"]
          and set(google_names) == expected_names, "Google Clustering lost an exact Release rank")
    full_bp = work/"full.native-order"
    profdata(sdk, "order", native, "-o", full_bp)
    native_full = [name for source, name in parse_order(full_bp) if name in expected_names
                   and (source or "NOT_RECORDED") == identities[name]["profile_source"]]
    check(native_full == expected and sha(full_bp) == proof["orderfile_sha256"],
          "real full BP failed the v0.1 byte regression")
    # Two stable partitions preserve the native BP order within both cohorts.
    startup_first = [name for name in native_full if name in expected_startup] + [
        name for name in native_full if name not in expected_startup]
    result = {"G": work/"google.order", "S": work/"startup-bp.order", "S2": work/"startup-first.order"}
    for kind, names in (("G", google_names), ("S", startup_names), ("S2", startup_first)):
        result[kind].write_text("\n".join(names) + "\n")
    write_json(work/"generation.json", {
        "training_build_id": proof["dso_build_id"], "training": source_hashes, "trace_weight_each": 1,
        "full_indexed_sha256": sha(native), "startup_indexed_sha256": sha(prefix_profile),
        "real_counter_records_sha256": hashlib.sha256(counters.encode()).hexdigest(),
        "real_counter_records_text_roundtrip_identical": True,
        "startup_prefixes_roundtrip_identical": True, "derived_profile_use": "llvm-profdata order only",
        "chromium": policy["chromium"], "google_pre_filter_ranks": len(google_native),
        "google_order_sha256": sha(result["G"]), "google_ranks": len(google_names),
        "startup_order_sha256": sha(result["S"]), "startup_ranks": len(startup_names),
        "startup_first_order_sha256": sha(result["S2"]), "startup_first_ranks": len(startup_first),
        "excluded_markers": MARKERS,
        "excluded_inline_only": [n for n, row in identities.items()
                                 if row["evidence"] == "RELEASE_INLINE_INSTANCE_NO_OUT_OF_LINE_SECTION"],
    })
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    strategies = {"google-cluster": "G", "startup-only": "S", "startup-first": "S2"}
    parser.add_argument("--strategy", choices=("llvm-bp", *strategies), required=True)
    for key in ("sdk", "v01", "out"):
        parser.add_argument("--"+key, type=lambda value: Path(value).resolve(), required=True)
    args = parser.parse_args()
    check(any(p.name == "Orderfile" for p in args.out.parents), "new output must be inside Orderfile/")
    args.out.mkdir(mode=0o700)
    outcomes = generate(args.sdk, args.v01, read(Path(__file__).with_name("policy.json")), args.out)
    if args.strategy == "llvm-bp":
        # generate() has just reproduced the complete native BP order from the raw inputs.
        accepted = set(ordered_names(WORKFLOW/"ffmpeg.order"))
        ranks = [name for _, name in parse_order(args.out/"full.native-order") if name in accepted]
        path = args.out/"llvm-bp.order"
        path.write_text("\n".join(ranks) + "\n")
    else:
        path = outcomes[strategies[args.strategy]]
    (args.out/"selected.order").write_bytes(path.read_bytes())
    print(f"{args.strategy}: {path.name} and selected.order, SHA256 {sha(path)}")
