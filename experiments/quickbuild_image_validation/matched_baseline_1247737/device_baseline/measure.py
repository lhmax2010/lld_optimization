#!/usr/bin/env python3
"""Bounded, read-only SDB /proc sampler for one identified Tizen process.

Raw /proc text stays in the local output directory. No command is installed on
the device. This reuses the G0 parser and its PID/mapping drift checks.
"""
import argparse
import hashlib
import importlib.util
import json
import pathlib
import re
import signal
import subprocess
import time
from datetime import datetime, timezone

G0 = pathlib.Path(__file__).resolve().parents[3] / "system_runtime_memory_hotspots/g0/run_20261203_root/analyze.py"
WORKSPACE = G0.parents[4]
spec = importlib.util.spec_from_file_location("g0_analyze", G0)
g0 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g0)
FIELDS = g0.FIELDS
BLOCK = re.compile(r"^@@SAMPLE_BEGIN@@ (\w+)\n(.*?)\n@@SAMPLE_END@@ \1 (\d+)$", re.M | re.S)


def sdb(device, *args, timeout=20):
    started = time.monotonic_ns()
    result = subprocess.run(["sdb", "-s", device, *args], capture_output=True, timeout=timeout)
    wall_ms = (time.monotonic_ns() - started) / 1e6
    if result.returncode:
        raise RuntimeError(f"sdb {' '.join(args[:2])} rc={result.returncode}: {result.stderr[:160]!r}")
    return result.stdout.decode(errors="replace").replace("\r", ""), wall_ms


def shell(device, command, timeout=20):
    return sdb(device, "shell", command, timeout=timeout)


def stat_fields(body):
    tail = body.strip().split(") ", 1)[1].split()
    return dict(minor_faults=int(tail[7]), major_faults=int(tail[9]), starttime=int(tail[19]))


def block_data(raw):
    return {m[1]: (m[2], int(m[3])) for m in BLOCK.finditer(raw)}


def capture(device, pid, full):
    kinds = ["stat_before", "status", "maps"] + (["smaps", "smaps_rollup"] if full else []) + ["stat_after"]
    script = []
    for kind in kinds:
        file = "stat" if kind.startswith("stat_") else kind
        script.append(f"printf '\\n@@SAMPLE_BEGIN@@ {kind}\\n'; cat /proc/{pid}/{file}; printf '\\n@@SAMPLE_END@@ {kind} %s\\n' \"$?\"")
    raw, wall_ms = shell(device, "; ".join(script), timeout=30)
    blocks = block_data(raw)
    if any(k not in blocks or blocks[k][1] != 0 for k in kinds):
        raise RuntimeError("incomplete /proc read: " + repr({k: blocks.get(k, (None, None))[1] for k in kinds}))
    before, after = stat_fields(blocks["stat_before"][0]), stat_fields(blocks["stat_after"][0])
    if before["starttime"] != after["starttime"]:
        raise RuntimeError("PID reused during sample")
    maps = g0.maps_headers(blocks["maps"][0])
    if not maps:
        raise RuntimeError("empty maps")
    status = blocks["status"][0]
    uid = re.search(r"^Uid:\s+(\d+)", status, re.M)
    record = dict(pid=pid, starttime=before["starttime"], uid=int(uid[1]) if uid else None,
                  mode="full" if full else "light", sdb_wall_ms=round(wall_ms, 3),
                  raw_bytes=len(raw.encode()), map_count=len(maps),
                  minor_faults=after["minor_faults"], major_faults=after["major_faults"],
                  sample_minor_fault_delta=after["minor_faults"]-before["minor_faults"],
                  sample_major_fault_delta=after["major_faults"]-before["major_faults"])
    if full:
        entries = g0.parse_smaps(blocks["smaps"][0])
        if maps != [e["header"] for e in entries]:
            raise RuntimeError("maps/smaps mapping drift")
        rollup, seen = g0.metrics(blocks["smaps_rollup"][0])
        if not set(FIELDS).issubset(seen) or any(not set(FIELDS).issubset(e["seen"]) for e in entries):
            raise RuntimeError("missing smaps metric")
        gap = rollup["Pss"] - sum(e["metrics"]["Pss"] for e in entries)
        if abs(gap) > max(16, len(entries)):
            raise RuntimeError("non-atomic smaps/rollup PSS")
        record.update(process={g0.KEY[k]: rollup[k] for k in FIELDS},
                      code_rss_kib=sum(e["metrics"]["Rss"] for e in entries if "x" in e["header"][2]),
                      pss_rounding_gap_kib=gap)
    else:
        entries = []
    return record, raw, maps, entries


def target_rows(elf, maps, entries):
    headers = [m for m in maps if m[6] == elf]
    if not headers:
        raise RuntimeError(f"target ELF not mapped: {elf}")
    ids = {(m[4], m[5], m[6]) for m in headers}
    if len(ids) != 1 or next(iter(ids))[1] == "0":
        raise RuntimeError(f"ambiguous or anonymous target mapping: {elf}")
    identity = next(iter(ids))
    result = dict(path=elf, dev=identity[0], inode=identity[1], segments=len(headers),
                  mappings=[dict(start=m[0], end=m[1], perms=m[2], offset=m[3]) for m in headers])
    if entries:
        selected = [e for e in entries if e["header"][6] == elf]
        result["metrics"] = {g0.KEY[k]: sum(e["metrics"][k] for e in selected) for k in FIELDS}
        result["metrics"]["code_rss_kib"] = sum(e["metrics"]["Rss"] for e in selected if "x" in e["header"][2])
    return result


def identity(device):
    command = "id -u; cat /proc/sys/kernel/random/boot_id; cat /etc/tizen-build.conf; uname -m; getconf PAGESIZE; cat /proc/loadavg; grep '^MemAvailable:' /proc/meminfo"
    raw, _ = shell(device, command)
    uid, boot = raw.splitlines()[:2]
    build = re.search(r'^TZ_BUILD_ID=(.*)$', raw, re.M)
    return dict(uid=int(uid), boot_id=boot, build_id=build[1].strip('"') if build else "UNKNOWN", raw=raw)


def idle_admission(device, require_idle):
    rows = []
    for i in range(3):
        raw, _ = shell(device, "cat /proc/loadavg; ps -ef")
        first = raw.splitlines()[0].split()
        suspects = [line for line in raw.splitlines()[1:] if re.search(
            r"lld-relr-pilot|relr_runtime|qemu-arm|stress-ng|memtester|perf stat|g0.capture", line, re.I)]
        row = dict(load1=float(first[0]), runnable=int(first[3].split("/")[0]), suspects=suspects)
        rows.append(row)
        if suspects or (require_idle and (row["load1"] >= 1.5 or row["runnable"] > 4)):
            raise RuntimeError("device not idle or another experiment active: " + repr(row))
        if i < 2:
            time.sleep(3)
    if require_idle and max(x["load1"] for x in rows) - min(x["load1"] for x in rows) > 0.25:
        raise RuntimeError("load drift during idle admission")
    return rows


def hash_target(device, path):
    # Absolute paths from /proc/maps only; no arbitrary command fragments.
    if not path.startswith("/") or "'" in path or "\n" in path:
        raise ValueError("unsafe ELF path")
    result, _ = shell(device, f"sha256sum '{path}'", timeout=45)
    sha = result.split()[0]
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise RuntimeError("target hash unavailable")
    return sha


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--device", default="192.168.108.25:26101")
    p.add_argument("--pid", type=int, required=True)
    p.add_argument("--elf", action="append", default=[], help="Exact /proc/PID/maps path; repeatable")
    p.add_argument("--variant", required=True, choices=("current", "baseline", "relr", "icf"))
    p.add_argument("--scenario", required=True)
    p.add_argument("--expected-build-id", required=True)
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--interval", type=float, default=3)
    p.add_argument("--mode", choices=("full", "overhead"), default="full")
    p.add_argument("--business", action="store_true", help="Known business process already READY; check competing experiments but not idle load")
    p.add_argument("--debug-root", action="store_true", help="Temporarily use authorized SDB root mode")
    p.add_argument("--output", type=pathlib.Path, required=True)
    args = p.parse_args()
    if not args.output.resolve().is_relative_to(WORKSPACE):
        p.error("output must remain inside the current workspace")
    if args.device != "192.168.108.25:26101" or not 1 <= args.pid <= 4194304 or not 1 <= args.repeat <= 12 or not 0 <= args.interval <= 30:
        p.error("device/PID/repetition/interval outside approved bounded range")
    if args.output.exists() and any(args.output.iterdir()):
        p.error("output directory must be empty")
    args.output.mkdir(parents=True, exist_ok=True)
    before = identity(args.device)
    (args.output / "identity-before.json").write_text(json.dumps(before, indent=2) + "\n")
    if before["build_id"] != args.expected_build_id:
        raise RuntimeError("image build ID mismatch")
    (args.output / "admission.json").write_text(json.dumps(idle_admission(args.device, not args.business), indent=2) + "\n")
    elevated = False
    failure = None
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        if before["uid"] != 0 and args.debug_root:
            sdb(args.device, "root", "on", timeout=20)
            elevated = True
        now = identity(args.device)
        if now["boot_id"] != before["boot_id"] or now["build_id"] != before["build_id"]:
            raise RuntimeError("device changed before capture")
        if args.debug_root and now["uid"] != 0:
            raise RuntimeError("SDB root mode unavailable")
        initial_hashes = {elf: hash_target(args.device, elf) for elf in args.elf}
        initial_start = None
        with (args.output / "samples.jsonl").open("x") as stream:
            for i in range(args.repeat * (2 if args.mode == "overhead" else 1)):
                full = args.mode == "full" or i % 2 == 1
                rec, raw, maps, entries = capture(args.device, args.pid, full)
                if initial_start is None:
                    initial_start = rec["starttime"]
                if rec["starttime"] != initial_start:
                    raise RuntimeError("PID changed across samples")
                rec.update(index=i, timestamp_utc=datetime.now(timezone.utc).isoformat(),
                           boot_id=before["boot_id"], build_id=before["build_id"],
                           variant=args.variant, scenario=args.scenario,
                           targets=[target_rows(elf, maps, entries) for elf in args.elf])
                path = args.output / f"sample-{i:02}-{rec['mode']}.txt"
                path.write_text(raw)
                rec["raw_file"] = path.name
                rec["raw_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                stream.write(json.dumps(rec, sort_keys=True) + "\n")
                stream.flush()
                if i + 1 < args.repeat * (2 if args.mode == "overhead" else 1):
                    time.sleep(args.interval)
        final_hashes = {elf: hash_target(args.device, elf) for elf in args.elf}
        if final_hashes != initial_hashes:
            raise RuntimeError("target ELF content changed")
        after = identity(args.device)
        if after["boot_id"] != before["boot_id"] or after["build_id"] != before["build_id"]:
            raise RuntimeError("device changed during capture")
        (args.output / "target-hashes.json").write_text(json.dumps(initial_hashes, indent=2) + "\n")
    except BaseException as exc:
        failure = repr(exc)
        (args.output / "failure.txt").write_text(failure + "\n")
    finally:
        if elevated:
            try:
                sdb(args.device, "root", "off", timeout=20)
            except BaseException as exc:
                failure = (failure or "") + f"; ROOT_RESTORE_FAILED: {exc!r}"
        restored = identity(args.device)
        (args.output / "identity-after.json").write_text(json.dumps(restored, indent=2) + "\n")
        if restored["uid"] != before["uid"]:
            failure = (failure or "") + f"; UID_RESTORE_MISMATCH: {before['uid']}->{restored['uid']}"
        if failure:
            (args.output / "failure.txt").write_text(failure + "\n")
    if failure:
        raise SystemExit(failure)
    print(json.dumps(dict(status="PASS", samples=args.repeat, mode=args.mode,
                          output=str(args.output), final_uid=restored["uid"])))


if __name__ == "__main__":
    main()
