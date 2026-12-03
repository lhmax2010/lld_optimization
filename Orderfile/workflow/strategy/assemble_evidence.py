#!/usr/bin/env python3
"""Rebuild the public board archive from the two existing off-board receipts."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from device import FIELDS
from generate import check, read, sha, write_json
from prepare_device import VARIANTS

RAW = "REAL_DEVICE_RAW_RESULTS.tsv"
INPUTS = (RAW, "DEVICE_PREFLIGHT.json", "DEVICE_ORACLE.json", "DEVICE_CLEANUP.json", "device-design.json")
SCENES = ("AUD_MW_E.264", "CABASTBR3_Sony_B.jsv", "SVA_BA1_B.264", "long.h264")
PREFLIGHT = ("model", "arch", "kernel", "uid", "page_size", "governor", "online_cpus", "pmu_events",
             "perf_event_paranoid", "randomize_va_space", "free_kib", "available_mem_kib", "smaps",
             "temp_mC", "cpu_kHz", "loadavg", "tizen_id", "system_elf_sha256", "pmu_probe_returncode",
             "pmu_probe_stdout", "mode")
DESIGN = ("seed", "stages", "cpu", "temperature_stop_mC", "groups", "pairing", "cache_scope", "system_page_size")
CLEANUP = ("status", "isolated_directory_removed", "residual_executables", "unchanged")
SCENE_FIELDS = ("all_frame_digests_match", "dimensions", "format", "frames", "input_sha256",
                "raw_i420_sha256", "stream_video_delay", "source", "host_ffmpeg_version", "host_QEMU_identical")
LOCAL = re.compile(r"(?<![\w])/(?:home|opt|run|tmp|var|mnt|Users|dev|proc|sys|build)/|"
                   r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2[0-9]|3[01]))\.\d{1,3}\.\d{1,3}\b|"
                   r"tizen-unified-toolchain_\d|BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9_]{20,}")


def pick(record, keys):
    return {key: value for key, value in record.items() if key in keys}


def fingerprint(value):
    check(isinstance(value, str) and bool(value.strip()), "missing board image identity")
    return sha256(value.encode()).hexdigest()


def tsv_bytes(rows, fields):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fields, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode()


def raw_fields(lane):
    check(lane in ("timing", "memory"), "unknown measurement pass")
    return FIELDS if lane == "memory" else tuple(field for field in FIELDS if field != "memory_probe")


def reconstruct_raw(rows, lane):
    fields = raw_fields(lane)
    return tsv_bytes((pick(row, fields) for row in rows if row["measurement_pass"] == lane), fields)


def raw_rows(directory, lane, expected_hash):
    file = directory/RAW
    check(sha(file) == expected_hash, f"{lane}: original RAW SHA256 mismatch")
    fields = raw_fields(lane)
    with file.open(newline="") as stream:
        parser = csv.DictReader(stream, delimiter="\t")
        check(tuple(parser.fieldnames or ()) == fields, f"{lane}: RAW schema changed")
        rows = []
        for row in parser:
            check(None not in row and all(value is not None for value in row.values()), "malformed RAW row")
            check(row["variant"] in VARIANTS and row["scene"] in SCENES, "unknown RAW variant or scene")
            if lane == "timing":
                row["memory_probe"] = "NOT_APPLICABLE"
            rows.append({"measurement_pass": lane, **row})
    check(sha256(reconstruct_raw(rows, lane)).hexdigest() == expected_hash, f"{lane}: projection is not reversible")
    return rows


def public_oracle(value):
    payload = value["payload"]
    names = {f"{name}/libavcodec.so.62" for name in VARIANTS}
    names.update(f"samples/{scene}" for scene in SCENES)
    names.update(f"common/{file}" for file in ("decode-timed", "launch", "libavutil.so.60", "oracle", "pmu-probe"))
    check(set(payload["files"]) == names, "unexpected payload file keys")
    check(set(payload["variants"]) == set(VARIANTS) and set(payload["scenes"]) == set(SCENES),
          "unexpected oracle variants or scenes")
    checks = [pick(rec, ("variant", "scene", "frames", "actual_i420_sha256", "expected_i420_sha256", "loaded_sha256"))
              for rec in value["checks"]]
    check(value["status"] == "PASS"
          and {(rec["variant"], rec["scene"]) for rec in checks} == {(v, s) for v in VARIANTS for s in SCENES}
          and len(checks) == len(VARIANTS) * len(SCENES)
          and all(rec["actual_i420_sha256"] == rec["expected_i420_sha256"] for rec in checks), "oracle gate failed")
    return {"status": value["status"], "checks": checks,
            "payload": {"files": payload["files"],
                        "variants": {name: pick(p, ("build_id", "sha256")) for name, p in payload["variants"].items()},
                        "scenes": {name: pick(p, SCENE_FIELDS) for name, p in payload["scenes"].items()}}}


def public_cleanup(value):
    result = pick(value, CLEANUP)
    result["unchanged"] = pick(result["unchanged"], ("kernel", "uid", "governor", "randomize_va_space",
                                                     "perf_event_paranoid", "system_elf_sha256"))
    check(result["status"] == "PASS" and result["isolated_directory_removed"] is True
          and result["residual_executables"] == 0 and all(result["unchanged"].values()), "cleanup gate failed")
    return result


def assemble(timing, memory, revisions, supplement):
    lanes = {"timing": timing, "memory": memory}
    source_hashes = {lane: {name: sha(directory/name) for name in INPUTS} for lane, directory in lanes.items()}
    rows = []
    for lane, directory in lanes.items():
        selected = raw_rows(directory, lane, revisions["passes"][lane]["raw_sha256"])
        check(Counter(row["status"] for row in selected) == revisions["passes"][lane]["status_counts"],
              f"{lane}: original status counts differ")
        rows.extend(selected)
    t, m = (read(directory/"DEVICE_PREFLIGHT.json") for directory in lanes.values())
    build = fingerprint(t["tizen_build"])
    check(build == fingerprint(m["tizen_build"]), "Timing and Memory board build hashes differ")
    preflight = pick(t, PREFLIGHT)
    preflight["system_elf_sha256"] = pick(t["system_elf_sha256"], ("libavcodec", "libavutil", "loader", "libc"))
    preflight.update(build_fingerprint_sha256=build, memory_pass_same_device_build_fingerprint=True,
                     memory_pass_pmu_probe_stdout=m["pmu_probe_stdout"])
    primary, secondary = (public_oracle(read(directory/"DEVICE_ORACLE.json")) for directory in lanes.values())
    check(primary["checks"] == secondary["checks"] and primary["payload"]["variants"] == secondary["payload"]["variants"],
          "independent oracle or Release identities differ")
    primary["memory_pass_repeated_oracle"] = {"status": secondary["status"], "checks": secondary["checks"],
                                             "payload_sha256": secondary["payload"]["files"]}
    cleanup = {"status": "PASS", **{lane: public_cleanup(read(directory/"DEVICE_CLEANUP.json"))
                                     for lane, directory in lanes.items()}}
    # Older attempts and the later read-only scan are already-public supplemental evidence.
    if "calibration" in supplement:
        cleanup["calibration"] = public_cleanup(supplement["calibration"])
    if "earlier_setup_attempts" in supplement:
        cleanup["earlier_setup_attempts"] = [public_cleanup(value) for value in supplement["earlier_setup_attempts"]]
    if "post_run_read_only_scan" in supplement:
        cleanup["post_run_read_only_scan"] = pick(supplement["post_run_read_only_scan"],
                                                   ("remaining_isolated_dirs", "remaining_upload_shells"))
    merged = {"DEVICE_PREFLIGHT.json": preflight, "DEVICE_ORACLE.json": primary, "DEVICE_CLEANUP.json": cleanup,
              "device-design.json": {lane: pick(read(path/"device-design.json"), DESIGN) for lane, path in lanes.items()}}
    return rows, merged, source_hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("timing", "memory", "revisions", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--cleanup-supplement", type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    check(any(p.name == "Orderfile" for p in out.parents), "output must stay inside Orderfile/")
    supplement = read(args.cleanup_supplement) if args.cleanup_supplement else {}
    rows, merged, source_hashes = assemble(args.timing, args.memory, read(args.revisions), supplement)
    contents = {name: (json.dumps(value, indent=2) + "\n").encode() for name, value in merged.items()}
    contents[RAW] = tsv_bytes(rows, ("measurement_pass", *FIELDS))
    check(all(not LOCAL.search(data.decode()) for data in contents.values()), "private path, image name or address in public data")
    out.mkdir()
    for name, data in contents.items():
        (out/name).write_bytes(data)
    write_json(out/"EVIDENCE_ASSEMBLY.json", {
        "original_pass_receipt_sha256": source_hashes,
        "public_output_sha256": {name: sha256(data).hexdigest() for name, data in sorted(contents.items())},
        "historical_revision_index_sha256": sha(args.revisions),
        "public_cleanup_supplement_sha256": sha(args.cleanup_supplement) if args.cleanup_supplement else None,
        "raw_row_count": len(rows), "public_raw_is_reversible_projection": True,
        "added_public_fields": {"measurement_pass": "SOURCE_BATCH_LABEL", "timing.memory_probe": "NOT_APPLICABLE"},
        "loaded_sha256": "DEPLOYMENT_MANIFEST_EXPECTED_SHA256",
        "preflight_image_identifier": "SHA256_OF_ORIGINAL_TIZEN_BUILD_STRING",
        "merged_json_is_derived": True,
    })


if __name__ == "__main__":
    main()
