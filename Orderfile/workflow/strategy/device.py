#!/usr/bin/env python3
"""Deploy one verified bundle to the authorized RPi4, run paired blocks, and clean up."""
import argparse
import base64
import csv
import os
from pathlib import Path
import random
import re
import select
import shlex
import signal
import subprocess
import tarfile

from generate import check, read, sha, write_json
from prepare_device import VARIANTS

CPU = 3
MAX_TEMP = 75000
SEED = 46021
BASE = "/home/owner/media"
SYSTEM_FILES = ("/usr/lib/libavcodec.so.62", "/usr/lib/libavutil.so.60",
                "/lib/ld-linux.so.3", "/usr/lib/libc.so.6")
HARDWARE = "UNSUPPORTED"
MEASURES = ("process_first_ns", "decoder_init_ns", "decoder_first_ns", "wall_ns", "steady_ns", "decode_fps",
            "frames", "user_us", "system_us", "minor_faults", "major_faults", "voluntary_cs", "involuntary_cs",
            "code_rss_kib", "code_pss_kib", "process_rss_kib", "process_pss_kib")
FIELDS = ("stage", "scene", "cache_request", "block", "position", "variant", "status", "reason",
          "cache_state", "dso_pages", "input_pages", "dso_advice", "input_advice", "temp_start_mC", "temp_end_mC",
          "cpu_start_kHz", "cpu_end_kHz", "load1_start", "load1_end", "cpu", "memory_marker",
          "memory_probe", "loaded_build_id", "loaded_sha256", *MEASURES, "cycles", "instructions", "L1I_misses",
          "iTLB_misses")


def quote(value):
    return shlex.quote(str(value))


class Device:
    def __init__(self, serial, out):
        self.sdb = ["sdb", "-s", serial, "shell"]
        self.out = out
        self.root = None

    def shell(self, command, *, timeout=35, required=True):
        wrapped = command + '\nrc=$?; printf "\\nORDERFILE_RC=%s\\n" "$rc"'
        proc = subprocess.run([*self.sdb, wrapped], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=timeout, check=True)
        content, mark, rc = proc.stdout.rpartition("\nORDERFILE_RC=")
        check(bool(mark) and rc.strip().isdigit(), "missing device exit receipt")
        if required:
            check(rc.strip() == "0", f"device command failed ({rc.strip()}): {content[-320:]}")
        return content.strip(), int(rc.strip())

    def snapshot(self):
        command = r'''
printf 'model='; tr -d '\000' </sys/firmware/devicetree/base/model; echo
printf 'arch='; uname -m
printf 'kernel='; uname -r
printf 'uid='; id -u
printf 'page_size='; getconf PAGESIZE
printf 'governor='; cat /sys/devices/system/cpu/cpu3/cpufreq/scaling_governor
printf 'online_cpus='; cat /sys/devices/system/cpu/online
printf 'pmu_events='; ls /sys/bus/event_source/devices | tr '\n' ','; echo
printf 'perf_event_paranoid='; cat /proc/sys/kernel/perf_event_paranoid
printf 'randomize_va_space='; cat /proc/sys/kernel/randomize_va_space
printf 'free_kib='; df -Pk /home/owner/media | awk 'END {print $4}'
printf 'available_mem_kib='; awk '/MemAvailable:/ {print $2}' /proc/meminfo
printf 'smaps='; if test -r /proc/self/smaps; then echo readable; else echo unavailable; fi
printf 'temp_mC='; cat /sys/class/thermal/thermal_zone0/temp
printf 'cpu_kHz='; cat /sys/devices/system/cpu/cpu3/cpufreq/scaling_cur_freq
printf 'loadavg='; awk '{print $1, $2, $3}' /proc/loadavg
printf 'tizen_id='; awk -F= '$1=="ID" {gsub(/"/,"",$2); print $2}' /etc/os-release
printf 'tizen_build='; awk -F= '$1=="BUILD_ID" {gsub(/"/,"",$2); print $2}' /etc/os-release
'''
        stdout, _ = self.shell(command)
        data = dict(line.split("=", 1) for line in stdout.splitlines())
        system, _ = self.shell("sha256sum " + " ".join(map(quote, SYSTEM_FILES)))
        data["system_elf_sha256"] = dict(zip(("libavcodec", "libavutil", "loader", "libc"),
                                             (line.split()[0] for line in system.splitlines()), strict=True))
        return data

    def deploy(self, bundle):
        self.root, _ = self.shell(f"umask 077; mktemp -d {BASE}/ffmpeg-orderfile.XXXXXXXX")
        check(re.fullmatch(re.escape(BASE) + r"/ffmpeg-orderfile\.[A-Za-z0-9]{8}", self.root), "invalid isolated path")
        packed = self.out/"payload.tar.gz"
        with tarfile.open(packed, "x:gz", compresslevel=2) as tar:
            for path in sorted(bundle.rglob("*")):
                if path.is_file():
                    tar.add(path, arcname=path.relative_to(bundle).as_posix(), recursive=False)
        command = (f"cd {quote(self.root)} && stty -echo && printf 'READY\\n' && "
                   "while IFS= read -r line && test \"$line\" != END_ORDERFILE_UPLOAD; do "
                   "printf '%s\\n' \"$line\"; done | base64 -d | gzip -dc | tar -xf -; "
                   "rc=$?; stty echo; printf '\\nUPLOAD_RC=%s\\n' \"$rc\"")
        with subprocess.Popen([*self.sdb, command], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as proc:
            try:
                check(select.select([proc.stdout], [], [], 12)[0] and proc.stdout.readline().strip() == b"READY",
                      "SDB upload transport did not become ready")
                encoded = base64.b64encode(packed.read_bytes())
                data = b"\n".join(encoded[i:i+3072] for i in range(0, len(encoded), 3072)) + b"\nEND_ORDERFILE_UPLOAD\n"
                output, _ = proc.communicate(data, timeout=300)
                check(proc.returncode == 0 and b"UPLOAD_RC=0" in output, "SDB streamed bundle upload failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
        self.verify_bundle()

    def verify_bundle(self):
        self.shell(f"cd {quote(self.root)} && sha256sum -c payload.sha256", timeout=45)

    def cleanup(self, before):
        removed = False
        residual = None
        if self.root and re.fullmatch(re.escape(BASE) + r"/ffmpeg-orderfile\.[A-Za-z0-9]{8}", self.root):
            root = quote(self.root)
            command = (f"found=0; for p in /proc/[0-9]*/cmdline; do "
                       f"if tr '\\000' '\\n' 2>/dev/null <\"$p\" | grep -Fxq "
                       f"-e {root}/common/oracle -e {root}/common/decode-timed "
                       f"-e {root}/common/launch -e {root}/common/pmu-probe; "
                       f"then found=$((found+1)); fi; done; printf '%s\\n' \"$found\"; "
                       f"test \"$found\" -eq 0 && rm -rf -- {root} && test ! -e {root}")
            stdout, code = self.shell(command, required=False)
            residual, removed = int(stdout), code == 0
        after = self.snapshot()
        stable = ("kernel", "uid", "governor", "randomize_va_space", "perf_event_paranoid", "system_elf_sha256")
        checks = {k: before[k] == after[k] for k in stable}
        write_json(self.out/"DEVICE_CLEANUP.json", {"status": "PASS" if removed and all(checks.values()) else "CHECK_REQUIRED",
                   "isolated_directory_removed": removed, "residual_executables": residual, "unchanged": checks})
        check(removed and all(checks.values()), "device cleanup or system identity verification failed")


def oracle(device, root, manifest):
    proofs = []
    util = f"{root}/common"
    oracles = [(name, case, spec) for name in VARIANTS for case, spec in manifest["scenes"].items()]
    for variant, scene, spec in oracles:
        directory = f"{root}/{variant}"
        codec = f"{directory}/libavcodec.so.62"
        sample, output = f"{root}/samples/{scene}", f"{root}/oracle.i420"
        args = " ".join(map(quote, (sample, output, 1, *spec["dimensions"], spec["stream_video_delay"])))
        libpath = quote(directory+':'+util)
        command = (f"timeout 35 taskset -c {CPU} env LD_LIBRARY_PATH={libpath} "
                   f"/lib/ld-linux.so.3 --library-path {libpath} {quote(util+'/oracle')} {args} && "
                   f"sha256sum {quote(output)} && rm -- {quote(output)}")
        stdout, _ = device.shell(command, timeout=50)
        with (device.out/"oracle-private.log").open("a") as log:
            log.write(f"{variant}/{scene}\n{stdout}\n")
        lines = stdout.splitlines()
        # The libc loader can return the backing mount path of our admitted /home alias.
        logical_lines = [ln.replace("libavcodec=/opt/usr"+BASE, "libavcodec="+BASE, 1)
                         if ln.startswith("libavcodec=/opt/usr"+BASE+"/") else ln for ln in lines]
        check(len(lines) == 3 and logical_lines[:2] == [f"libavcodec={codec}",
              f"frames={spec['frames']} requested_threads=1 active_thread_type=0"] and
              lines[2].split()[0] == spec["raw_i420_sha256"], f"{variant}/{scene}: board I420 oracle mismatch")
        proofs.append({"variant": variant, "scene": scene, "frames": spec["frames"],
                       "actual_i420_sha256": lines[2].split()[0], "expected_i420_sha256": spec["raw_i420_sha256"],
                       "loaded_sha256": manifest["variants"][variant]["sha256"]})
    return proofs


def trial(device, root, manifest, stage, scene, mode, variant, block, position, marker=0):
    spec = manifest["scenes"][scene]
    directory = f"{root}/{variant}"
    common = f"{root}/common"
    codec, sample = f"{directory}/libavcodec.so.62", f"{root}/samples/{scene}"
    arguments = " ".join(map(quote, (mode, codec, f"{directory}:{common}", f"{common}/decode-timed",
                                    sample, "/dev/null", 1, *spec["dimensions"], spec["stream_video_delay"])))
    command = r'''
snapshot() {
  read -r t </sys/class/thermal/thermal_zone0/temp
  read -r f </sys/devices/system/cpu/cpu3/cpufreq/scaling_cur_freq
  read -r l rest </proc/loadavg
  printf '%s=%s,%s,%s\n' "$1" "$t" "$f" "$l"
}
'''
    command += f"snapshot before; BENCH_MEMORY={marker} timeout 35 taskset -c {CPU} {quote(common+'/launch')} {arguments}\n"
    command += 'rc=$?; snapshot after; exit "$rc"'
    # Keep the SDB shell alive to emit its exit status, including on decoder failure.
    stdout, rc = device.shell("(\n" + command + "\n)", timeout=50, required=False)
    lines = dict(line.split("=", 1) for line in stdout.splitlines() if "=" in line and not line.startswith("metrics "))
    for key in ("libavcodec", "libavutil"):
        if lines.get(key, "").startswith("/opt/usr"+BASE+"/"):
            lines[key] = lines[key].removeprefix("/opt/usr")
    metric = next((line for line in stdout.splitlines() if line.startswith("metrics ")), "")
    measurements = {k: int(v) for k, v in re.findall(r"([a-z0-9_]+)=(-?\d+)", metric)}
    errors = []
    if rc or not measurements:
        errors.append(f"DECODER_RC_{rc}")
    expected = manifest["variants"][variant]
    if lines.get("libavcodec") != codec or lines.get("libavutil") != f"{common}/libavutil.so.60" or \
            lines.get("loaded_build_id") != expected["build_id"] or measurements.get("frames") != spec["frames"]:
        errors.append("LOADED_DSO_OR_FRAME_ID")
    if not errors and measurements.get("steady_ns", 0) > 0:
        measurements["decode_fps"] = round((spec["frames"] - 1) * 1e9 / measurements["steady_ns"], 6)
    if marker and any(measurements.get(k, -1) < 0 for k in ("code_rss_kib", "code_pss_kib", "process_rss_kib", "process_pss_kib")):
        errors.append("SMAPS_UNAVAILABLE_OR_MAPPING_UNKNOWN")
    before = lines.get("before", "UNKNOWN,UNKNOWN,UNKNOWN").split(",")
    after = lines.get("after", "UNKNOWN,UNKNOWN,UNKNOWN").split(",")
    if all(t.isdigit() for t in (before[0], after[0])) and max(int(before[0]), int(after[0])) >= MAX_TEMP:
        errors.append("THERMAL_LIMIT")
    cache = "VERIFIED_FILE_COLD" if mode == "cold" else "VERIFIED_WARM"
    cache_fields = {}
    for role in ("dso", "input"):
        match = re.search(rf"^{role}=(\d+)/(\d+) advice_{role}=(\d+)$", stdout, re.MULTILINE)
        if not match:
            cache = "PROCESS_START_ONLY"
            continue
        pages, total, advice = map(int, match.groups())
        cache_fields.update({f"{role}_pages": f"{pages}/{total}", f"{role}_advice": advice})
        if advice or (pages != 0 if mode == "cold" else pages != total):
            cache = "PROCESS_START_ONLY"
    row = {key: "UNKNOWN" for key in FIELDS}
    row.update({k: value for k, value in measurements.items() if k in MEASURES and value >= 0})
    row.update(cache_fields)
    row.update(stage=stage, scene=scene, cache_request=mode, block=block, position=position, variant=variant,
               status="INVALID" if errors else "PASS", reason="|".join(errors) if errors else "",
               cache_state=cache, temp_start_mC=before[0], temp_end_mC=after[0], cpu_start_kHz=before[1],
               cpu_end_kHz=after[1], load1_start=before[2], load1_end=after[2], cpu=CPU,
               memory_marker={0: "NONE", 1: "FIRST", 2: "LAST"}[marker],
               memory_probe=lines.get("memory_probe", "UNKNOWN" if marker else "NOT_APPLICABLE"),
               loaded_build_id=lines.get("loaded_build_id", "UNKNOWN"),
               loaded_sha256=expected["sha256"] if not errors else "UNKNOWN",
               cycles=HARDWARE, instructions=HARDWARE, L1I_misses=HARDWARE, iTLB_misses=HARDWARE)
    return row, stdout


def benchmark(args, device, manifest):
    state = random.Random(SEED)
    scenes = list(manifest["scenes"])
    cabac = next(scene for scene in scenes if scene.startswith("CAB"))
    stages = []
    if not args.memory_only:
        stages += [("PILOT", scene, "warm", args.pilot, 0) for scene in (scenes[0], cabac)]
        stages += [("STARTUP", scene, mode, args.start, 0) for scene in scenes[:-1] for mode in ("cold", "warm")]
        stages += [("STEADY", scenes[-1], "warm", args.steady, 0)]
    if not args.timing_only:
        stages += [("MEMORY", scene, "warm", args.memory, marker) for scene in scenes for marker in (1, 2)]
    write_json(args.out/"device-design.json", {"seed": SEED, "stages": stages, "cpu": CPU,
               "temperature_stop_mC": MAX_TEMP, "groups": VARIANTS, "pairing": "six arms in each seeded permuted block",
               "cache_scope": "isolated codec and input only; proof immediately before exec", "system_page_size": 4096})
    with (args.out/"REAL_DEVICE_RAW_RESULTS.tsv").open("x", newline="") as stream, (args.out/"board-private.log").open("x") as log:
        writer = csv.DictWriter(stream, FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for stage, scene, mode, repeats, marker in stages:
            invalid = 0
            run_order = list(VARIANTS)
            state.shuffle(run_order)
            for index in range(repeats):
                order = run_order[index % len(run_order):] + run_order[:index % len(run_order)]
                if index // len(run_order) % 2:
                    order.reverse()
                for position, variant in enumerate(order, 1):
                    row, stdout = trial(device, device.root, manifest, stage, scene, mode, variant, index + 1, position, marker)
                    writer.writerow(row)
                    stream.flush()
                    log.write(f"{stage} {scene} {mode} {index+1} {variant}\n{stdout}\n")
                    log.flush()
                    invalid += row["status"] != "PASS"
                    if "THERMAL_LIMIT" in row["reason"]:
                        raise RuntimeError("device reached frozen thermal limit")
                check(invalid < 2, f"{stage}/{scene}/{mode}: two invalid observations, retain raw and stop device phase")
            print(f"{stage} {scene} {mode} marker={marker}: {repeats}×{len(VARIANTS)} rows; {invalid} invalid", flush=True)


def main(args):
    args.out.mkdir(mode=0o700)
    manifest = read(args.prepared/"bundle.json")
    bundle = args.prepared/"bundle"
    check(all(sha(bundle/name) == digest for name, digest in manifest["files"].items()), "local bundle hashes changed")
    device = Device(args.serial, args.out)
    before = device.snapshot()
    check(before["arch"] == "armv7l" and "Raspberry Pi 4" in before["model"] and before["uid"] == "5001"
          and before["page_size"] == "4096" and int(before["temp_mC"]) < MAX_TEMP and
          int(before["free_kib"]) >= 1024**2 and int(before["available_mem_kib"]) >= 512 * 1024,
          "board identity or resource preflight failed")
    print("Device identity, ordinary user, thermal, memory and disk preflight PASS", flush=True)
    try:
        device.deploy(bundle)
        print("Isolated payload SHA256 verification PASS", flush=True)
        probe, code = device.shell(f"taskset -c {CPU} {quote(device.root+'/common/pmu-probe')}", required=False)
        before["pmu_probe_returncode"] = code
        before["pmu_probe_stdout"] = probe.splitlines()
        before["mode"] = "SOFTWARE_ONLY"
        write_json(args.out/"DEVICE_PREFLIGHT.json", before)
        events = {parts[0]: parts[1] for line in probe.splitlines() if len(parts := line.split("\t")) >= 2}
        check(code == 0 and all(events.get(event) == "OPEN_ERROR" for event in
              ("cycles:u", "instructions:u", "L1-icache-load-misses:u", "iTLB-load-misses:u"))
              and all(events.get(event) == "OPEN_OK" for event in ("task-clock:u", "minor-faults:u", "major-faults:u")),
              "software/PMU event capability could not be confirmed")
        proofs = oracle(device, device.root, manifest)
        write_json(args.out/"DEVICE_ORACLE.json", {"status": "PASS", "checks": proofs, "payload": manifest})
        print(f"On-device independent I420 digest oracle PASS: {len(proofs)} variant-scene pairs", flush=True)
        benchmark(args, device, manifest)
        device.verify_bundle()
    finally:
        if device.root:
            device.cleanup(before)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="explicitly authorized SDB device")
    for field in ("prepared", "out"):
        parser.add_argument("--"+field, required=True, type=lambda value: Path(value).resolve())
    for field, default in (("pilot", 3), ("start", 10), ("steady", 5), ("memory", 3)):
        parser.add_argument("--"+field, type=int, choices=range(1, 21), default=default)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--memory-only", action="store_true")
    modes.add_argument("--timing-only", action="store_true")
    cli = parser.parse_args()
    check(any(p.name == "Orderfile" for p in cli.out.parents), "device run output must stay inside Orderfile/")
    # Route Ctrl+C/SIGTERM through the finally block to remove the isolated payload.
    signal.signal(signal.SIGTERM, lambda *_: os.kill(os.getpid(), signal.SIGINT))
    main(cli)
