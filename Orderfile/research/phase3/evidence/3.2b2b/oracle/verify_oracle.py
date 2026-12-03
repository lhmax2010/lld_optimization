#!/usr/bin/env python3
"""Verify every tightly packed I420 display frame against the frozen FATE oracles."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("oracle", "training", "held-out", "evidence"):
        cli.add_argument("--" + name, type=Path, required=True)
    arg = cli.parse_args()
    pinned = json.loads((arg.evidence / "3.2b1/g0.json").read_text())["training"]
    cases = {}
    for sample, expected in pinned.items():
        original = (arg.training / (sample + ".yuv")).read_bytes()
        assert sha(original) == expected["decoded_i420_sha256"]
        assert sha((arg.training / sample).read_bytes()) == expected["stream_sha256"]
        width, height = map(int, expected["dimensions"].split("x"))
        frame_size = width * height * 3 // 2
        assert len(original) == expected["frames"] * frame_size
        per_frame = [sha(original[i:i+frame_size]) for i in range(0, len(original), frame_size)]
        cases[sample] = (width, height, 0, expected["stream_sha256"], expected["decoded_i420_sha256"], per_frame)
    h1 = "CABASTBR3_Sony_B.jsv"
    expected_h1 = (arg.held_out / "cabac.aggregate").read_text().strip().split("=", 1)[1]
    assert expected_h1 == "785309af8601d278741a2fe1d347250b069bccc4515e9569723ef4d60f959c69"
    h1_input = sha((arg.held_out / h1).read_bytes())
    assert h1_input == "b2da637b6447340e8a63764bee20a49c255e2b59a9520ce45a303a5402752177"
    expected_h1_frames = [line.split()[-1] for line in (arg.held_out / "cabac.framehash").read_text().splitlines()
                          if line and not line.startswith("#")]
    assert len(expected_h1_frames) == 25
    cases[h1] = (352, 288, 2, h1_input, expected_h1, expected_h1_frames)
    oracle = arg.oracle
    groups = {}
    results = []
    for group in ("R-A1", "R-A2", "R-E0", "R-E1"):
        directory = oracle / group
        handle = directory / "libavcodec.so.62"
        elf = subprocess.check_output(["readelf", "-Wn", str(handle)], text=True)
        build_id = re.search(r"Build ID: ([0-9a-f]+)", elf)[1]
        samples = {}
        for sample, (width, height, delay, input_hash, aggregate, expected) in cases.items():
            pixels = (directory / (sample + ".yuv")).read_bytes()
            size = width * height * 3 // 2
            assert len(pixels) == len(expected) * size and sha(pixels) == aggregate
            stdout = (directory / (sample + ".stdout")).read_text().splitlines()
            assert stdout == [f"libavcodec={handle}", f"frames={len(expected)} requested_threads=1 active_thread_type=0"]
            opened = (directory / (sample + ".opens")).read_text().splitlines()
            assert any(str(handle) in line and re.search(r" = \d+$", line) for line in opened)
            for i, reference in enumerate(expected):
                actual = sha(pixels[i*size:(i+1)*size])
                assert actual == reference, (group, sample, i)
                results.append((group, sample, i+1, size, reference, actual))
            samples[sample] = {"input_sha256": input_hash, "frames": len(expected), "dimensions": [width,height],
                               "format": "yuv420p", "stream_video_delay": delay, "raw_i420_sha256": aggregate,
                               "all_frame_digests_match": True}
        groups[group] = {"loaded_dso_build_id": build_id, "loaded_dso_sha256": sha(handle.read_bytes()), "cases": samples}
    assert len(results) == 568
    with (oracle / "oracle-frames.tsv").open("w", newline="") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        writer.writerow(("group","sample","display_frame","i420_bytes","expected_sha256","output_sha256"))
        writer.writerows(results)
    (oracle / "oracle-results.json").write_text(json.dumps({
        "status": "PASS", "qemu_only": True, "total_matching_frames": len(results),
        "harness_sha256": sha((oracle / "decode_release").read_bytes()),
        "harness_source_sha256": sha((oracle / "decode_release.c").read_bytes()), "groups": groups,
    }, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
