#!/usr/bin/env python3
"""Check one-process trace identity, exact FFmpeg decode outputs and the first-frame prefix."""
import hashlib
import json
from pathlib import Path
import re
import sys

work, baseline, previous = map(Path, sys.argv[1:])
sys.path.insert(0, str(previous))
from profile_metrics import MARKERS, parse_trace


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


root = work / "collection"
receipt = json.loads((baseline / "g0.json").read_text())
build_id = re.search(r"Build ID: ([0-9a-f]+)", (root / "libavcodec.identity.txt").read_text())[1]
cases = {}
trace_data = {}
for case, sample in (("AUD1", "AUD_MW_E.264"), ("AUD2", "AUD_MW_E.264"),
                     ("SVA1", "SVA_BA1_B.264"), ("SVA2", "SVA_BA1_B.264")):
    info = receipt["training"][sample]
    expected_lib = work / "build/libavcodec/libavcodec.so.62"
    stdout = (root / f"{case}.stdout").read_text()
    assert f"libavcodec={expected_lib}" in stdout
    assert f'frames={info["frames"]} requested_threads=1 active_thread_type=0' in stdout
    assert sha(root / f"{case}.yuv") == info["decoded_i420_sha256"]
    profile_text = root / f"{case}.trace"
    traces, seen = parse_trace(profile_text)
    assert seen == len(traces) == 1 and build_id in profile_text.read_text()
    trace = traces[0]
    markers = [trace.index(m) + 1 for m in MARKERS]
    assert markers == sorted(markers)
    trace_data[case] = trace
    cases[case] = {
        "frames": info["frames"], "trace_length": len(trace), "markers": markers,
        "raw_sha256": sha(root / f"{case}.profraw"), "output_sha256": sha(root / f"{case}.yuv"),
    }
assert cases["AUD1"] == cases["AUD2"] and cases["SVA1"] == cases["SVA2"]
canonical, seen = parse_trace(root / "canonical.trace")
assert seen == 2 and canonical == [trace_data["AUD1"], trace_data["SVA1"]]
assert (root / "canonical.profdata").read_bytes() == (root / "repeat.profdata").read_bytes()
assert (root / "canonical.order").read_bytes() == (root / "repeat.order").read_bytes()

before_first = dict.fromkeys(name for trace in canonical for name in trace[:trace.index(MARKERS[1])]
                             if name not in MARKERS)
with (root / "startup.order").open("w") as file:
    for raw in before_first:
        source, sep, name = raw.partition(";")
        file.write(f"# {source}\n{name}\n" if sep else f"{raw}\n")
output = {
    "status": "PASS", "dso_build_id": build_id, "cases": cases,
    "indexed_profile_sha256": sha(root / "canonical.profdata"),
    "orderfile_sha256": sha(root / "canonical.order"), "scope": "single-thread decoder",
}
(work / "profile-receipt.json").write_text(json.dumps(output, sort_keys=True, indent=2) + "\n")
