#!/usr/bin/env python3
"""Compare two READY/DONE process stat samples from the same live PID identity."""
import argparse
import json
import pathlib


def sample(path):
    rows = [json.loads(line) for line in (path / "samples.jsonl").read_text().splitlines()]
    if len(rows) != 1:
        raise ValueError("READY and DONE each require exactly one sample")
    return rows[0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ready", type=pathlib.Path, required=True)
    p.add_argument("--done", type=pathlib.Path, required=True)
    p.add_argument("--out", type=pathlib.Path, required=True)
    a = p.parse_args()
    before, after = sample(a.ready), sample(a.done)
    keys = ("boot_id", "build_id", "pid", "starttime", "variant", "scenario")
    mismatch = {k: (before[k], after[k]) for k in keys if before[k] != after[k]}
    if mismatch:
        raise SystemExit("READY/DONE identity mismatch: " + repr(mismatch))
    delta = {k: after[k] - before[k] for k in ("minor_faults", "major_faults")}
    if any(v < 0 for v in delta.values()):
        raise SystemExit("fault counters decreased")
    result = dict(status="COUNTED", identity={k: before[k] for k in keys},
                  ready_time=before["timestamp_utc"], done_time=after["timestamp_utc"],
                  delta=delta, caveat="Includes all activity between READY/DONE; oracle and workload evidence are separate")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
