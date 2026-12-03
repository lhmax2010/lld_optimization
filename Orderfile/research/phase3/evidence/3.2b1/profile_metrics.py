#!/usr/bin/env python3
"""Validate decoded profile traces and write the measured Phase 3.2b-1 rows."""
import csv
import hashlib
import json
from pathlib import Path
import re
import sys


MARKERS = ["av_poc_phase_open", "av_poc_phase_first_frame", "av_poc_phase_flush", "av_poc_phase_end"]


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def parse_trace(path):
    text = path.read_text()
    retained, seen = map(int, re.search(r"Traces \(samples=(\d+) seen=(\d+)\):", text).groups())
    entries = []
    for match in re.finditer(r"^  Temporal Profile Trace \d+ \(weight=1 count=(\d+)\):\n"
                             r"((?:    [^\n]+\n)*)", text, re.MULTILINE):
        names = [line.strip() for line in match[2].splitlines()]
        assert len(names) == int(match[1]) == len(set(names)), (path, "trace size or duplicate")
        entries.append(names)
    assert len(entries) == retained
    return entries, seen


def main():
    run = Path(sys.argv[1])
    table = Path(sys.argv[2])
    startup = Path(sys.argv[3])
    lock = json.loads((run.parent / "g0.json").read_text())
    build_id = re.search(r"Build ID: ([\da-f]+)", (run / "codec.elf.txt").read_text())[1]
    traces = {}
    rows = []
    statuses = {}
    for key in ("AUD1", "AUD2", "SVA1", "SVA2", "MTB1", "MTB2"):
        path = run / f"{key}.trace"
        seqs, seen = parse_trace(path)
        assert len(seqs) == seen == 1 and build_id in path.read_text()
        seq = seqs[0]
        markers = [seq.index(name) + 1 for name in MARKERS if name in seq]
        assert len(markers) == len(MARKERS) and markers == sorted(markers)
        trace_prefix = f"{key}"
        traces[key] = seq
        stdout = (run / f"{key}.stdout").read_text()
        m = re.search(r"frames=(\d+) requested_threads=(\d+) active_thread_type=(\d+)", stdout)
        assert m, stdout
        frames, requested, active = map(int, m.groups())
        sample = "SVA_BA1_B.264" if key.startswith("SVA") else "AUD_MW_E.264"
        digest = sha(run / f"{key}.yuv")
        assert digest == lock["training"][sample]["decoded_i420_sha256"]
        assert frames == lock["training"][sample]["frames"]
        assert (requested, active) == ((2, 1) if key.startswith("MTB") else (1, 0))
        rows.append((key, "diagnostic" if key.startswith("MTB") else "training", requested, active, frames,
                     seen, len(seqs), len(seq), ",".join(map(str, markers)), 0,
                     sha(run / f"{trace_prefix}.profraw"), "", digest))

    canonical = [traces["AUD1"], traces["SVA1"]]
    for name in ("canonical", "identical", "rerun", "reverse", "truncated", "reservoir", "reservoir_repeat"):
        seqs, seen = parse_trace(run / f"{name}.trace")
        assert seen == 2
        if name.startswith("reservoir"):
            assert len(seqs) == 1 and seqs[0] in canonical
        elif name == "truncated":
            assert seqs == [trace[:32] for trace in canonical]
        elif name == "rerun":
            assert seqs == [traces["AUD2"], traces["SVA2"]]
        else:
            assert seqs == (canonical[::-1] if name == "reverse" else canonical)
        dropped_by_cap = sum(len(trace)-32 for trace in canonical) if name == "truncated" else 0
        rows.append((name, "offline_merge", "", "", "", seen, len(seqs),
                     ",".join(str(len(seq)) for seq in seqs), "", dropped_by_cap,
                     sha(run / f"{name}.profdata"), sha(run / f"{name}.order"), ""))

    for a, b in (("AUD1", "AUD2"), ("SVA1", "SVA2"), ("MTB1", "MTB2")):
        first, second = traces[a], traces[b]
        statuses[f"{a}-{b}"] = {"trace_equal": first == second,
                                 "trace_membership_delta": len(set(first) ^ set(second)),
                                 "positions_differ_in_common_prefix": sum(x != y for x, y in zip(first, second)),
                                 "raw_equal": sha(run / f"{a}.profraw") == sha(run / f"{b}.profraw")}
    for name in ("identical", "rerun", "reverse", "reservoir_repeat"):
        base = "reservoir" if name.startswith("reservoir") else "canonical"
        statuses[name] = {ext + "_equal": sha(run / f"{base}.{ext}") == sha(run / f"{name}.{ext}")
                          for ext in ("profdata", "order")}
    statuses["training_dso_build_id"] = build_id

    headers = ("case", "role", "requested_threads", "active_thread_type", "decoded_frames",
               "seen", "retained", "trace_lengths", "marker_positions_one_based", "length_dropped_entries",
               "profile_sha256", "order_sha256", "decoded_yuv_sha256")
    with table.open("w", newline="") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        writer.writerow(headers)
        writer.writerows([value if value != "" else "NA" for value in row] for row in rows)
    (table.parent / "profile-reproducibility.json").write_text(json.dumps(statuses, indent=2, sort_keys=True) + "\n")
    before_first = dict.fromkeys(name for seq in canonical
                                 for name in seq[:seq.index(MARKERS[1])]
                                 if name not in MARKERS)
    with startup.open("w") as file:
        for raw in before_first:
            src, sep, name = raw.partition(";")
            if sep:
                file.write(f"# {src}\n{name}\n")
            else:
                file.write(f"{raw}\n")


if __name__ == "__main__":
    main()
