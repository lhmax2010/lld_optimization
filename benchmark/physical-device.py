#!/usr/bin/env python3
"""Stage or run the native ARM32 benchmark with explicit SDB device selection."""
import argparse
import csv
import hashlib
import itertools
import json
import random
import re
import shlex
import shutil
import subprocess
from pathlib import Path

MODES = {"A": "baseline", "B": "llvm-bp", "C": "google"}
SCENARIOS = {"cold": (12, "cold", "held-out", 1), "warm": (12, "warm", "held-out", 1),
             "steady": (6, "warm", "held-out-long", 240)}
MEDIA = {"training-a": 24, "training-b": 18, "held-out": 30}
DSO = "libavcodec.so.62"
DEMO = "liborderfile-demo.so.1"
LOADER = "/lib/ld-linux.so.3"
FIELDS = ("phase", "scenario", "block", "permutation", "position", "variant", "valid", "reason",
          "wall_ms", "first_frame_ms", "user_ms", "system_ms", "total_cpu_ms", "frames", "fps",
          "major_faults", "minor_faults", "max_rss_kib", "affinity", "frequency_khz", "temperature_milli_c",
          "page_size", "codec_residency", "media_residency", "codec_sha256", "codec_build_id",
          "load_verification", "exit_code", "functional_status")


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs).stdout


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dump(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def extract(rpm, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with subprocess.Popen(["rpm2cpio", rpm], stdout=subprocess.PIPE) as stream:
        subprocess.run(["cpio", "-idu", "--quiet", "--no-absolute-filenames"],
                       cwd=dest, stdin=stream.stdout, check=True)
        need(stream.wait() == 0, "rpm2cpio failed")


def image(path):
    notes = command(["readelf", "-n", path])
    build_id = re.findall(r"Build ID: ([a-f0-9]+)", notes)
    need(len(build_id) == 1, "expected one build ID")
    header = command(["readelf", "-h", "-A", path])
    for field in ("ELF32", "Machine:                           ARM", "Version5 EABI",
                  "soft-float ABI", "Tag_CPU_arch: v7", "Tag_THUMB_ISA_use: Thumb-2"):
        need(field in header, f"target evidence missing: {field}")
    return {"sha256": sha(path), "bytes": path.stat().st_size, "build_id": build_id[0],
            "architecture": "ELF32 EM_ARM EABI5 ARMv7-A Thumb-2 softfp"}


def release_plan():
    rng = random.Random(19325)
    plans = {}
    for key, (blocks, cache, scenario, frames) in SCENARIOS.items():
        schedule = ["".join(order) for order in itertools.permutations("ABC")] * (blocks // 6)
        rng.shuffle(schedule)
        plans[key] = {"permutations": schedule, "cache": cache, "input": f"{scenario}.m2v",
                      "frames": frames, "blocks": blocks, "valid_runs": blocks * 3}
    return {"seed": 19325, "scenarios": plans, "pilot": "Three baseline repeats per condition; require two valid",
            "decoder": "same frozen baseline CLI; one codec thread; MPEG-2 to yuv420p rawvideo; output to /dev/null",
            "frame_verification": "FFmpeg progress completion and frame count via an isolated regular file",
            "cache": "zero of both file mappings resident for cold; all pages resident for warm",
            "measurement": "CLOCK_MONOTONIC from before fork until wait4; includes child launch and exit",
            "invalid": "Invalid cache, nonzero exit, wrong frame count or identity; exclude the complete attempted block",
            "replacement": "Repeat an invalid block in the same permutation up to twice, with every attempt retained",
            "first_frame": "NOT_MEASURED_NO_VERIFIED_MARKER"}


def prepare(args):
    stage = args.output / "private/stage"
    stage.mkdir(parents=True)
    works = {"ffmpeg": args.ffmpeg_work, "orderfile-demo": args.demo_work}
    inventory = json.loads(args.receipt.read_text())["build_and_artifacts"] if args.receipt else None
    need((args.artifacts and inventory and args.validation) or all(works.values()),
         "provide both GBS work directories or the artifacts, receipt and validation files")
    manifest = {"variants": {}, "media": {}, "static": {}}
    for variant, mode in MODES.items():
        data = manifest["variants"][variant] = {}
        for name in ("ffmpeg", "orderfile-demo"):
            lane = works[name] / "gbs" / f"{name}-{mode}" if not inventory else None
            identity = (inventory[name][mode] if inventory else json.loads((lane / "artifacts.json").read_text()))
            artifact = identity["rpm"][name]
            basename = Path(artifact["path"]).name
            if inventory:
                rpm = args.artifacts / name / mode / basename
            else:
                rpm, = [Path(path) for path in (lane / "rpms.txt").read_text().splitlines()
                        if Path(path).name == basename]
            need(sha(rpm) == artifact["sha256"], "RPM does not match execution receipt")
            need(command(["rpm", "-qp", "--qf", "%{ARCH}", rpm]) == "armv7l", "wrong RPM architecture")
            dest = args.output / "private/extracted" / name / mode
            extract(rpm, dest)
            dll = DSO if name == "ffmpeg" else DEMO
            dso = next(dest.glob(f"usr/lib*/{dll}"))
            info = image(dso)
            need((info["sha256"], info["build_id"]) == (identity["dso"]["sha256"], identity["build_id"]),
                 "RPM DSO does not match execution receipt")
            place = stage / name / variant
            place.mkdir(parents=True)
            shutil.copy2(dso, place / dll)
            data[name] = {"rpm": rpm.name, "rpm_arch": "armv7l", "rpm_sha256": artifact["sha256"], "dso": info}
            if variant == "A":
                app = dest / "usr/bin" / name
                shutil.copy2(app, place / name)
                data[name]["executable"] = image(app)
                if name == "ffmpeg":
                    library_dirs = list(dest.glob("usr/lib*"))
                    for parent in library_dirs:
                        for lib in parent.glob("lib*.so.*"):
                            if lib.name != DSO:
                                shutil.copy2(lib, place / lib.name)
    (stage / "media").mkdir()
    for name in (*MEDIA, "held-out-long"):
        path = args.media / f"{name}.m2v"
        shutil.copy2(path, stage / "media" / path.name)
        manifest["media"][path.name] = {"sha256": sha(path), "bytes": path.stat().st_size}
    if args.harness:
        extract(args.harness, args.output / "private/harness-extracted")
        executable = args.output / "private/harness-extracted/usr/bin/orderfile-bench"
        shutil.copy2(executable, stage / "orderfile-bench")
        manifest["harness"] = {"rpm_sha256": sha(args.harness), "elf": image(executable)}
    source = (json.loads(args.validation.read_text())["workloads"]["ffmpeg"]["first"]["validated_outcomes"]
              if args.validation else json.loads((args.ffmpeg_work / "results/comparison.json").read_text()))
    for key, metric in (("pages_4096", "4096"), ("windows_65536", "65536")):
        manifest["static"][key] = {v: source["llvm-bp" if v == "A" else MODES[v]]["layout"]
                                  ["ranked_virtual_pages"]["baseline" if v == "A" else "ordered"][metric]
                                  for v in "ABC"}
    for key in ("count", "bytes"):
        manifest["static"]["thunks_" + key] = {v: source["llvm-bp" if v == "A" else MODES[v]]
            ["arm"]["baseline" if v == "A" else "candidate"]["thunks"][key] for v in "ABC"}
    manifest["stage_sha256"] = {str(p.relative_to(stage)): sha(p) for p in sorted(stage.rglob("*")) if p.is_file()}
    dump(args.output / "ARTIFACT_MANIFEST.json", manifest)
    dump(args.output / "BENCHMARK_PLAN.json", release_plan())
    with (args.output / "RAW_BENCHMARK_RESULTS.csv").open("x", newline="") as stream:
        csv.DictWriter(stream, FIELDS).writeheader()


def make_media(args):
    work = args.ffmpeg_work.resolve()
    args.output.mkdir()
    for scenario in MEDIA:
        shutil.copy2(work / "media" / (scenario + ".m2v"), args.output)
    root = work / "gbs/ffmpeg-baseline/extracted"
    sysroot, = (work / "gbs/ffmpeg-training/GBS-ROOT/local/BUILD-ROOTS").glob("scratch.armv7l.*")
    library, = root.glob(f"usr/lib*/{DSO}")
    command(["qemu-arm-static", "-cpu", "cortex-a15", "-L", sysroot, "-E",
             f"LD_LIBRARY_PATH={library.parent}", root / "usr/bin/ffmpeg", "-nostdin", "-v", "error",
             "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=24", "-frames:v", "240", "-threads", "1",
             "-c:v", "mpeg2video", "-f", "mpeg2video", "-n", args.output / "held-out-long.m2v"])


class Device:
    def __init__(self, serial, output, storage):
        self.sdb = ["sdb", "-s", serial]
        self.output = output
        self.raw = output / "private/target-logs"
        self.raw.mkdir(parents=True, exist_ok=True)
        self.root = None
        self.storage = storage
        self.root_pattern = re.escape(storage) + r"/orderfile-hq\.[A-Za-z0-9]{8}"

    def shell(self, script, timeout=35):
        payload = script + "\nstatus=$?; printf '\\n__BENCH_RC__%s\\n' \"$status\""
        result = subprocess.run(self.sdb + ["shell", payload], text=True, capture_output=True, timeout=timeout)
        matches = re.search(r"\n__BENCH_RC__(\d+)\s*$", result.stdout)
        need(result.returncode == 0 and matches is not None, "SDB command did not reach the authorized target")
        return result.stdout[:matches.start()].replace("\r", ""), int(matches[1])

    def ok(self, script, timeout=35):
        out, rc = self.shell(script, timeout)
        need(rc == 0, "target command failed; inspect the device logs")
        return out

    def loader(self, mode, program):
        parent = f"{self.root}/stage/{program}"
        args = [LOADER, "--library-path", f"{parent}/{mode}:{parent}/A", f"{parent}/A/{program}"]
        return shlex.join(args)

    def ffmpeg(self, variant, media, frames, output, progress=None):
        args = ["-nostdin", "-v", "error", "-threads", "1", "-i", f"{self.root}/stage/media/{media}"]
        if frames:
            args += ["-frames:v", str(frames)]
        if progress:
            args += ["-progress", progress]
        args += ["-pix_fmt", "yuv420p", "-threads", "1", "-c:v", "rawvideo", "-f", "rawvideo", "-y", output]
        return self.loader(variant, "ffmpeg") + " " + shlex.join(args)

    def preflight(self):
        storage = shlex.quote(self.storage)
        out = self.ok("uname -smr; cat /etc/os-release; tr -d '\\000' </proc/device-tree/model; echo;"
                      f"id; df -Pk {storage}; df -Pk {storage} | awk 'NR==2 {{print $4}}'; "
                      f"stat -f -c %T {storage}; cat /proc/loadavg; "
                      "test -x /lib/ld-linux.so.3 && getconf PAGE_SIZE")
        (self.raw / "preflight.log").write_text(out)
        need("armv7l" in out and "Raspberry Pi 4" in out and "tizen" in out.lower(), "target identity or architecture mismatch")
        capacity, filesystem, load, page = out.strip().splitlines()[-4:]
        need(int(capacity) >= 450000 and filesystem in ("f2fs", "ext3/4", "ext2/ext3"),
             "isolated directory needs disk-backed storage and at least 450000 KiB free")
        pmu, _ = self.shell("if command -v perf >/dev/null; then "
                            "for e in cycles instructions L1-icache-load-misses iTLB-load-misses; do "
                            "echo ==== \"$e\"; perf stat -e \"$e\" /bin/true 2>&1; echo status=$?; done; "
                            "else echo 'UNAVAILABLE: perf command missing'; fi")
        (self.raw / "pmu.log").write_text(pmu)
        perf_events = {}
        probes = re.split(r"^==== (\S+)\s*$", pmu, flags=re.M)
        for index in range(1, len(probes), 2):
            evidence = probes[index + 1]
            perf_events[probes[index]] = ("AVAILABLE_PROBE" if "status=0" in evidence and
                not re.search("not supported|not counted|no permission|not permitted", evidence, flags=re.I)
                else "UNAVAILABLE")
        dump(self.output / "DEVICE_PREFLIGHT.json",
             {"status": "IDENTITY_PASS", "architecture": "armv7l", "OS": "Tizen", "board": "Raspberry Pi 4",
              "pmu": {key: perf_events.get(key, "UNAVAILABLE") for key in
                      ("cycles", "instructions", "L1-icache-load-misses", "iTLB-load-misses")},
              "page_size": int(page), "filesystem": filesystem, "storage_free_kib": int(capacity),
              "load_average": load.split()[:3]})
        self.system_before = self.system_evidence()

    def system_evidence(self):
        return self.ok("uname -r; sha256sum /lib/ld-linux.so.3 /lib/libc.so.6 /etc/os-release 2>/dev/null; "
                       "grep -Hs . /sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_governor "
                       "/proc/sys/kernel/perf_event_paranoid; true")

    def deploy(self, manifest):
        self.root = self.ok(shlex.join(("mktemp", "-d", self.storage + "/orderfile-hq.XXXXXXXX"))).strip()
        need(re.fullmatch(self.root_pattern, self.root), "unexpected isolation directory")
        stage = self.output / "private/stage"
        directories = [str(p.relative_to(stage)) for p in sorted(stage.rglob("*")) if p.is_dir()]
        self.ok("mkdir -p " + shlex.join([f"{self.root}/stage/{d}" for d in directories]))
        for name in manifest["stage_sha256"]:
            command(self.sdb + ["push", str(stage / name), f"{self.root}/stage/{name}"], timeout=180)
        verify = self.ok(f"cd {self.root}/stage && find . -type f -exec sha256sum {{}} +")
        files = {p.removeprefix("./"): digest for digest, p in (row.split(maxsplit=1) for row in verify.splitlines())}
        need(files == manifest["stage_sha256"], "device deployment file hashes differ")
        if "harness" in manifest:
            self.ok(f"chmod u+x {self.root}/stage/orderfile-bench")
        dump(self.output / "DEPLOYMENT_RECEIPT.json", {"status": "PASS", "all_file_hashes_verified": True,
                                                       "isolation": "temporary directory; no RPM installed"})

    def functional(self, manifest):
        result = {}
        for variant in "ABC":
            demo = {}
            for route, value, expected in (("east", 4, "19"), ("west", 7, "36"), ("held-out", 9, "46 34")):
                out = self.ok(self.loader(variant, "orderfile-demo") +
                              f" {self.root}/stage/orderfile-demo/{variant}/{DEMO} {route} {value}").strip()
                need(out == expected, "demo functional oracle failed")
                demo[route] = out
            decode = {}
            checked = []
            for name, frames in MEDIA.items():
                dst = self.root + "/oracle.i420"
                out, rc = self.shell("LD_DEBUG=libs " + self.ffmpeg(variant, name + ".m2v", None, dst) + " 2>&1")
                (self.raw / f"ffmpeg-{variant}-{name}.log").write_text(out)
                need(rc == 0, "FFmpeg functional decode failed")
                paths = re.findall(r"calling init:\s+(\S+)", out)
                codec = [p for p in paths if p.endswith("/" + DSO)]
                need(codec == [f"{self.root}/stage/ffmpeg/{variant}/{DSO}"], "wrong actual loaded codec")
                if not checked:
                    checked = [p.replace(self.root, "$ISOLATED") for p in paths]
                stats = self.ok(f"stat -c %s {dst} && sha256sum {dst} && rm -- {dst}").splitlines()
                need(int(stats[0]) == frames * 160 * 96 * 3 // 2, "I420 frame count mismatch")
                decode[name] = {"frames": frames, "i420_sha256": stats[1].split()[0]}
                if variant != "A":
                    need(decode[name] == result["A"]["decode"][name], "I420 differential oracle failed")
            dst = self.root + "/long.i420"
            self.ok(self.ffmpeg(variant, "held-out-long.m2v", None, dst), timeout=150)
            size, digest = self.ok(f"stat -c %s {dst} && sha256sum {dst} && rm -- {dst}").splitlines()
            need(int(size) == 240 * 1280 * 720 * 3 // 2, "long I420 frame count mismatch")
            long_oracle = {"frames": 240, "i420_sha256": digest.split()[0]}
            if variant != "A":
                need(long_oracle == result["A"]["long_oracle"], "long I420 differential oracle failed")
            result[variant] = {"demo": demo, "decode": decode,
                               "long_oracle": long_oracle,
                               "loaded_codec": manifest["variants"][variant]["ffmpeg"]["dso"],
                               "loader_init_paths": checked}
        self.verify_shared_loads(result)
        dump(self.output / "FUNCTIONAL_RESULTS.json", {"status": "PASS", "results": result,
                                                       "functional_unwind": "NOT_MEASURED"})

    @staticmethod
    def verify_shared_loads(result):
        def common(case):
            return set(p for p in case["loader_init_paths"] if not p.endswith("/" + DSO))
        need(all(common(result["A"]) == common(result[v]) for v in "BC"), "runtime dependency closure differs")

    def monitor(self):
        out, _ = self.shell("grep -Hs . /sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq; "
                            "grep -Hs . /sys/class/thermal/thermal_zone*/temp; cat /proc/loadavg")
        return out

    def precheck_files(self, manifest, variant, name):
        dso = f"{self.root}/stage/ffmpeg/{variant}/{DSO}"
        media = f"{self.root}/stage/media/{name}.m2v"
        expected = [manifest["variants"][variant]["ffmpeg"]["dso"]["sha256"],
                    manifest["media"][f"{name}.m2v"]["sha256"]]
        reported = self.ok(shlex.join(("sha256sum", dso, media))).splitlines()
        need([line.split()[0] for line in reported] == expected, "target file hash changed before benchmark")

    def run_one(self, phase, key, block, order, position, variant, manifest):
        _, cache, name, frames = SCENARIOS[key]
        dso = self.root + f"/stage/ffmpeg/{variant}/{DSO}"
        media = self.root + f"/stage/media/{name}.m2v"
        harness = self.root + "/stage/orderfile-bench"
        prefix = shlex.join((harness, cache, dso, media))
        progress = self.root + "/progress.txt"
        self.precheck_files(manifest, variant, name)
        before = self.monitor()
        ffmpeg = self.ffmpeg(variant, name + ".m2v", frames, "/dev/null", progress)
        output, status = self.shell(f"rm -f -- {progress}; {prefix} {ffmpeg} 2>&1; "
                                    f"status=$?; if test -f {progress}; then cat {progress}; "
                                    f"rm -- {progress}; fi; (exit \"$status\")", timeout=150)
        after = self.monitor()
        (self.raw / f"{phase}-{key}-{block}-{position}-{variant}.log").write_text(before + output + after)
        content = manifest["variants"][variant]["ffmpeg"]["dso"]
        row = dict(phase=phase, scenario=key, block=block, permutation=order, position=position, variant=variant,
                   valid=0, reason="", first_frame_ms="NOT_MEASURED",
                   temperature_milli_c="|".join(re.findall(r"thermal_zone\d+/temp:(\d+)", before + after)) or "UNKNOWN",
                   frequency_khz="|".join(re.findall(r"scaling_cur_freq:(\d+)", before + after)) or "UNKNOWN",
                   codec_sha256=content["sha256"], codec_build_id=content["build_id"],
                   load_verification="HASH_VERIFIED_BEFORE_CACHE_PREP; LOADED_PATH_VERIFIED_IN_SEPARATE_ORACLE",
                   exit_code=status,
                   functional_status="PRETEST_PASS")
        for label, field in (("codec", "codec_residency"), ("media", "media_residency")):
            state = re.search(fr"^residency {label} (\d+) (\d+) (\d+)$", output, re.M)
            row[field] = f"{state[1]}/{state[2]};advice={state[3]}" if state else "UNKNOWN"
        affinity = re.search(r"^affinity (.+)$", output, re.M)
        page = re.search(r"^page_size (\d+)$", output, re.M)
        row["affinity"] = affinity[1] if affinity else "UNKNOWN"
        row["page_size"] = page[1] if page else "UNKNOWN"
        facts = re.search(r"^metrics (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", output, re.M)
        final = re.findall(r"^frame=(\d+)\s*$", output, re.M)
        if facts:
            ns, user, system, major, minor, rss, exit_code = map(int, facts.groups())
            row.update(wall_ms=ns/1e6, user_ms=user/1000, system_ms=system/1000,
                       total_cpu_ms=(user+system)/1000, major_faults=major, minor_faults=minor, max_rss_kib=rss,
                       exit_code=exit_code)
            if final and ns > 0:
                row.update(frames=int(final[-1]), fps=int(final[-1])*1e9/ns if key == "steady" else "")
        if status or not facts:
            row["reason"] = "CACHE_GATE" if status == 3 and not facts else "EXECUTION_FAILURE"
        elif not final or row["frames"] != frames or "progress=end" not in output:
            row["reason"] = "WRONG_FRAME_COUNT"
        else:
            row["valid"] = 1
        return row

    def benchmark(self, manifest, plan):
        gate = {}
        with (self.output / "RAW_BENCHMARK_RESULTS.csv").open("a", newline="") as stream:
            writer = csv.DictWriter(stream, FIELDS)
            for key in plan["scenarios"]:
                valid = 0
                for i in range(3):
                    row = self.run_one("pilot", key, i + 1, "A", 1, "A", manifest)
                    valid += row["valid"]
                    writer.writerow(row)
                    stream.flush()
                gate[key] = {"valid": valid, "status": "PASS" if valid >= 2 else "BLOCKED_PILOT"}
            dump(self.output / "PILOT_GATE.json", gate)
            for key, data in plan["scenarios"].items():
                if gate[key]["status"] != "PASS":
                    continue
                for i, order in enumerate(data["permutations"], start=1):
                    for attempt in range(1, 4):
                        rows = []
                        for position, variant in enumerate(order, start=1):
                            row = self.run_one("formal", key, f"{i}.{attempt}", order, position, variant, manifest)
                            rows.append(row)
                            writer.writerow(row)
                            stream.flush()
                        if all(row["valid"] for row in rows):
                            break

    def memory(self):
        results = {}
        for variant in "ABC":
            target = f"{self.root}/stage/ffmpeg/{variant}/{DSO}"
            samples = results[variant] = []
            for index in range(3):
                argv = self.ffmpeg(variant, "held-out-long.m2v", 240, "/dev/null")
                script = (f"{argv} >/dev/null 2>&1 & pid=$!; sleep 1; "
                          f"cat /proc/$pid/smaps 2>&1; wait \"$pid\"")
                out, rc = self.shell(script, timeout=150)
                current = False
                pairs = {"Rss": [], "Pss": []}
                for line in out.splitlines():
                    if re.match(r"^[0-9a-f]+-[0-9a-f]+ ", line):
                        current = line.split()[1] == "r-xp" and line.split()[-1] == target
                    if current and (match := re.match(r"^(Rss|Pss):\s*(\d+) kB", line)):
                        pairs[match[1]].append(int(match[2]))
                (self.raw / f"memory-{variant}-{index + 1}.log").write_text(out)
                samples.append({"rss_kib": sum(pairs["Rss"]), "pss_kib": sum(pairs["Pss"]),
                                "status": "PASS"} if rc == 0 and all(pairs.values()) else
                               {"status": "UNAVAILABLE", "reason": "no complete accessible codec r-x mapping snapshot"})
        dump(self.output / "CODEC_MEMORY.json", {"condition": "untimed, 720p, snapshot after 1 second; descriptive",
                                                  "samples": results})

    def cleanup(self):
        if self.root is not None:
            need(re.fullmatch(self.root_pattern, self.root), "unsafe cleanup path")
            proc = self.ok(f"for f in /proc/[0-9]*/cmdline; do "
                           f"test -r \"$f\" || continue; if tr '\\000' '\\n' < \"$f\" 2>/dev/null | "
                           f"grep -q '^'{self.root}/; then echo \"$f\"; fi; done; true")
            need(not proc.strip(), "benchmark process still active; cleanup needs inspection")
            self.ok(f"rm -rf -- {self.root} && test ! -e {self.root}")
        after = self.system_evidence() if hasattr(self, "system_before") else None
        dump(self.output / "DEVICE_CLEANUP.json", {"status": "REMOVED_AND_CHECKED" if self.root else "NO_DEPLOYMENT",
             "observed_system_fingerprint_unchanged": self.system_before == after if after else None})


def run(args):
    manifest = json.loads((args.output / "ARTIFACT_MANIFEST.json").read_text())
    plan = json.loads((args.output / "BENCHMARK_PLAN.json").read_text())
    need(args.functional_only or "harness" in manifest, "prepare the GBS-built benchmark harness before timing")
    with (args.output / "RAW_BENCHMARK_RESULTS.csv").open() as stream:
        need(len(stream.readlines()) == 1, "use a fresh output directory for another execution")
    need(re.fullmatch(r"/[A-Za-z0-9_/-]+", args.storage) and ".." not in args.storage,
         "use an absolute disk-backed storage directory")
    target = Device(args.serial, args.output, args.storage.rstrip("/"))
    try:
        target.preflight()
        target.deploy(manifest)
        target.functional(manifest)
        if not args.functional_only:
            target.benchmark(manifest, plan)
            target.memory()
    finally:
        target.cleanup()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="stage")
    prep = sub.add_parser("prepare")
    for val in ("output", "media"):
        prep.add_argument("--" + val, type=Path, required=True)
    for val in ("artifacts", "receipt", "validation", "ffmpeg-work", "demo-work"):
        prep.add_argument("--" + val, type=Path)
    prep.add_argument("--harness", type=Path)
    media = sub.add_parser("make-media")
    media.add_argument("--output", type=Path, required=True)
    media.add_argument("--ffmpeg-work", type=Path, required=True)
    invoke = sub.add_parser("run")
    invoke.add_argument("--output", type=Path, required=True)
    invoke.add_argument("--serial", required=True, help="explicitly authorized SDB serial")
    invoke.add_argument("--storage", required=True, help="writable disk-backed target directory")
    invoke.add_argument("--functional-only", action="store_true", help="finish after native correctness checks")
    args = parser.parse_args()
    if args.stage == "prepare":
        prepare(args)
    elif args.stage == "make-media":
        make_media(args)
    else:
        run(args)


if __name__ == "__main__":
    main()
