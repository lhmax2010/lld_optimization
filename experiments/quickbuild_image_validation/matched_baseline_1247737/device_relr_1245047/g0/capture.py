#!/usr/bin/env python3
"""Bounded read-only G0 capture from the one authorized SDB device.

The SDB daemon is already in root debug mode. Always restore developer mode.
Raw device data remains local; publication should use derived aggregates only.
"""
import gzip
import hashlib
import json
import pathlib
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

DEVICE = "192.168.108.25:26101"
OUT = pathlib.Path(__file__).resolve().parent
SDB = ["sdb", "-s", DEVICE]
REMOTE = r'''
echo '@@G0_META_BEGIN@@'
date -u +%Y-%m-%dT%H:%M:%SZ
cat /proc/sys/kernel/random/boot_id
cat /proc/loadavg
echo '@@G0_META_END@@'
for kind in meminfo swaps; do
  printf '\n@@G0_FILE_BEGIN@@ system %s\n' "$kind"
  cat "/proc/$kind"
  printf '\n@@G0_FILE_END@@ system %s %s\n' "$kind" "$?"
done
for p in /proc/[0-9]*; do
  pid=${p##*/}
  for kind in stat_before status maps smaps smaps_rollup stat_after exe; do
    printf '\n@@G0_FILE_BEGIN@@ %s %s\n' "$pid" "$kind"
    case "$kind" in
      stat_before|stat_after) cat "$p/stat" ;;
      exe) readlink "$p/exe" ;;
      *) cat "$p/$kind" ;;
    esac
    printf '\n@@G0_FILE_END@@ %s %s %s\n' "$pid" "$kind" "$?"
  done
done
'''


def call(*args, timeout=15):
    return subprocess.run([*SDB, *args], capture_output=True, timeout=timeout)


def remote(command, timeout=15):
    result = call("shell", command, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"SDB command failed: {result.returncode} {result.stderr[:200]!r}")
    return result.stdout.decode(errors="replace").replace("\r", "")


def checks():
    uid = remote("id -u").strip()
    if uid != "0":
        raise RuntimeError(f"root debug mode not active: uid={uid!r}")
    root_test = remote("head -n 4 /proc/1/smaps_rollup")
    if "Pss:" not in root_test:
        raise RuntimeError("cross-process smaps_rollup unavailable")
    seen = []
    for index in range(3):
        text = remote("cat /proc/loadavg; cat /proc/meminfo; cat /proc/sys/kernel/random/boot_id")
        match = re.search(r"^([\d.]+) ([\d.]+) ([\d.]+) (\d+)/(\d+)", text)
        memory = re.search(r"^MemAvailable:\s+(\d+) kB", text, re.M)
        boot = re.search(r"[a-f\d]{8}-[a-f\d-]{27,}", text)
        if not match or not memory or not boot:
            raise RuntimeError("incomplete idle preflight")
        row = dict(time_utc=datetime.now(timezone.utc).isoformat(), load1=float(match[1]),
                   runnable=int(match[4]), mem_available_kib=int(memory[1]), boot_id=boot[0])
        seen.append(row)
        if index < 2:
            time.sleep(5)
    if len({x["boot_id"] for x in seen}) != 1:
        raise RuntimeError("boot ID changed during admission")
    # This four-core headed image idles near load1=1.1 with zero memory PSI.
    # Freeze this bounded admission for all future image legs; record raw values.
    if any(x["load1"] >= 1.5 or x["runnable"] > 4 for x in seen):
        raise RuntimeError("device not stably idle by load/runnable admission")
    if max(x["load1"] for x in seen) - min(x["load1"] for x in seen) > 0.25:
        raise RuntimeError("load drift during idle admission")
    processes = remote("ps -ef")
    (OUT / "preflight-ps.local.txt").write_text(processes)
    suspect = [line for line in processes.splitlines() if re.search(
        r"lld-relr-pilot|qemu-arm|stress-ng|memtester|perf stat|relr_runtime", line, re.I)]
    if suspect:
        raise RuntimeError("another known experiment process appears active")
    (OUT / "idle-preflight.json").write_text(json.dumps(seen, indent=2) + "\n")
    return seen


def capture(index, boot_id):
    path = OUT / f"snapshot-{index}.txt.gz"
    errors = OUT / f"snapshot-{index}.stderr.local.txt"
    start = time.monotonic()
    with gzip.open(path, "wb", compresslevel=5) as data, errors.open("wb") as err:
        proc = subprocess.Popen([*SDB, "shell", REMOTE], stdout=subprocess.PIPE, stderr=err)
        try:
            while True:
                chunk = proc.stdout.read(65536)
                if not chunk:
                    break
                data.write(chunk)
                if time.monotonic() - start > 180:
                    raise TimeoutError(f"snapshot {index} exceeded 180 seconds")
            code = proc.wait(timeout=5)
        except BaseException:
            proc.kill()
            proc.wait(timeout=5)
            raise
    raw = gzip.open(path, "rb").read().replace(b"\r", b"")
    if code or b"@@G0_META_BEGIN@@" not in raw or b"@@G0_FILE_END@@ system swaps 0" not in raw:
        raise RuntimeError(f"snapshot {index} incomplete: rc={code}")
    if boot_id.encode() not in raw:
        raise RuntimeError(f"snapshot {index} boot ID mismatch")
    return dict(index=index, file=path.name, compressed_bytes=path.stat().st_size,
                raw_bytes=len(raw), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                elapsed_s=round(time.monotonic()-start, 3),
                missing_file_reads=len(re.findall(rb"@@G0_FILE_END@@ \d+ \S+ [1-9]", raw)))


def restore():
    result = call("root", "off", timeout=15)
    check = call("shell", "id -u", timeout=12)
    outcome = dict(root_off_returncode=result.returncode,
                   root_off_output=result.stdout.decode(errors="replace").strip(),
                   final_uid=check.stdout.decode(errors="replace").strip(),
                   final_id=remote("id").strip() if check.returncode == 0 else "UNKNOWN")
    (OUT / "restore.json").write_text(json.dumps(outcome, indent=2) + "\n")
    return outcome


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    records = []
    failure = None
    try:
        preflight = checks()
        boot_id = preflight[0]["boot_id"]
        for index in range(1, 4):
            records.append(capture(index, boot_id))
            (OUT / "capture-manifest.json").write_text(json.dumps(records, indent=2) + "\n")
            if index < 3:
                time.sleep(8)
    except BaseException as error:
        failure = repr(error)
        (OUT / "capture-error.txt").write_text(failure + "\n")
    finally:
        restored = restore()
    print(json.dumps(dict(snapshots=records, failure=failure, restore=restored), indent=2))
    if failure or restored["final_uid"] != "5001":
        sys.exit(1)


if __name__ == "__main__":
    main()
