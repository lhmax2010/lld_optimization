"""Run only the frozen ARM32 L0 assembly and link experiment."""
import hashlib
import json
import os
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT / "g0/experiment.json").read_text())
BUDGET = PLAN["limits"]
TOOLS = Path("/review-inputs/llvm-toolchain/usr")
GROUPS = PLAN["layout_options"]
ENVP = dict(os.environ, LC_ALL="C", TZ="UTC")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def check_frozen():
    gate = json.loads((ROOT / "g0/admission.json").read_text())
    if gate["status"] != "PASS":
        raise SystemExit("G0 failed. No assembly/link authorized.")
    for receipt in ("toolchain.sha256", "freeze.sha256", "validator.sha256"):
        with (ROOT / "g0" / receipt).open() as stream:
            for line in stream:
                expected, name = line.rstrip("\n").split("  ", 1)
                actual = digest(ROOT / name)
                if actual != expected:
                    raise ValueError(f"Frozen input changed: {name}")


class Runner:
    def __init__(self):
        self.start = time.monotonic()
        self.assemblies = self.links = 0

    def invoke(self, tool, args, folder, kind):
        if time.monotonic() - self.start > BUDGET["wall_budget_seconds"]:
            raise RuntimeError("Total wall budget exceeded")
        count = kind + "s" if kind == "link" else "assemblies"
        value = getattr(self, count) + 1
        setattr(self, count, value)
        if value > BUDGET["max_" + count]:
            raise RuntimeError(f"Exceeded {kind} count")
        folder.mkdir(parents=True)
        limits = ["/usr/bin/prlimit", f"--as={BUDGET['process_as_bytes']}",
                  f"--cpu={BUDGET['process_cpu_seconds']}", f"--fsize={BUDGET['file_bytes']}", "--"]
        wrapper = [str(TOOLS / "lib64/ld-linux-x86-64.so.2"), "--library-path", str(TOOLS / "lib64"),
                   str(TOOLS / "bin" / tool)]
        command = ["/usr/bin/time", "-f", "%e\t%M", "-o", "gnu-time.tsv", *limits, *wrapper, *args]
        dump(folder / "command.json", {"command": command, "cwd": str(folder), "env": {"LC_ALL": "C", "TZ": "UTC"}})
        dump(folder / "argv.json", args)
        start = time.monotonic_ns()
        with (folder / "stdout.txt").open("wb") as out, (folder / "stderr.txt").open("wb") as err:
            with subprocess.Popen(command, stdout=out, stderr=err, cwd=folder, env=ENVP,
                                  start_new_session=True) as proc:
                try:
                    proc.wait(timeout=BUDGET["process_timeout_seconds"])
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                    raise
        wall_ms = (time.monotonic_ns() - start) / 1_000_000
        raw = (folder / "gnu-time.tsv").read_text().splitlines()
        gnu_time, rss = raw[-1].split("\t")
        dump(folder / "resources.json", {"wall_ms": wall_ms, "gnu_elapsed_s": float(gnu_time),
                                        "peak_rss_kib": int(rss), "returncode": proc.returncode})
        if proc.returncode or int(rss) > BUDGET["peak_link_rss_kib"]:
            raise RuntimeError(f"Failed resource/tool gate: {folder}")
        disk = sum(p.stat().st_size for p in (ROOT / "runs").rglob("*") if p.is_file())
        if disk > BUDGET["run_data_mib"] * 1024**2:
            raise RuntimeError("Run data budget exceeded")

    def assemble(self, name, source, defines):
        folder = ROOT / "runs/objects" / name
        args = ["-filetype=obj", "-triple=" + PLAN["target"], "-mcpu=" + PLAN["cpu"],
                *(f"--defsym={d}" for d in defines), str(ROOT / "inputs" / source), "-o", f"{name}.o"]
        self.invoke("llvm-mc", args, folder, "assembly")
        obj = folder / f"{name}.o"
        receipt = subprocess.run(["/usr/bin/readelf", "-A", str(obj)], env=ENVP, check=True,
                                 capture_output=True, text=True)
        (folder / "arm-attributes.txt").write_text(receipt.stdout)
        expected = ("Tag_CPU_arch: v7", "Tag_CPU_arch_profile: Application",
                    "Tag_THUMB_ISA_use: Thumb-2")
        if not all(line in receipt.stdout.splitlines() or
                   any(s.strip() == line for s in receipt.stdout.splitlines()) for line in expected):
            raise RuntimeError(f"Missing required ARMv7 EABI attributes: {obj}")
        (folder / "input.sha256").write_text(f"{digest(obj)}  {obj.name}\n")
        return obj

    def link(self, name, group, number, obj, entry, roots, script=None, threshold=False):
        folder = ROOT / "runs" / name / group / f"r{number}"
        args = ["-m", "armelf_linux_eabi", "--threads=1", "-static", "--gc-sections", "--icf=all",
                "--print-icf-sections", "--print-gc-sections", "--emit-relocs", "--build-id=sha1",
                "--bp-startup-sort=none", "--bp-compression-sort=none", "-Map", "layout.map",
                "-e", entry, "-o", "result.elf"]
        for root in roots:
            args += ["-u", root]
        if script:
            args += ["-T", str(ROOT / "inputs" / script)]
        names = "threshold.orderfile" if threshold else "primary.orderfile"
        args += [arg.format(primary_orderfile=ROOT / "inputs" / names) for arg in GROUPS[group]]
        args.append(str(obj))
        self.invoke("ld.lld", args, folder, "link")
        elf = folder / "result.elf"
        map_file = folder / "layout.map"
        hashes = {"result.elf": digest(elf), "layout.map": digest(map_file), "object": digest(obj),
                  "stdout": digest(folder / "stdout.txt"), "stderr": digest(folder / "stderr.txt")}
        dump(folder / "link-hashes.json", hashes)
        if number > 1:
            baseline = json.loads((folder.parent / "r1/link-hashes.json").read_text())
            if hashes != baseline:
                raise RuntimeError(f"Repeat output mismatch. Both artifacts retained at {folder}")
            # The identical result is already present in r1. Preserve this run's
            # map, provenance, timing, diagnostics and the exact ELF hash.
            elf.unlink()

    def run(self):
        core = self.assemble("core", "core.s", ["WITH_GRAPH=1"])
        stress = self.assemble("stress", "stress.s", [])
        no_graph = self.assemble("core_no_graph", "core.s", [])
        core_roots = ["hot_from", "cold_gap", "hot_to", "pin_right", "icf_left", "icf_right", "side_code"]
        stress_roots = ["range_src", "gap_pad", "range_dst", "pin_right", "thumb_jump", "arm_target"]
        for repeat, sequence in enumerate(PLAN["measured_repetitions"], 1):
            for name, obj, roots in [("core", core, core_roots), ("stress", stress, stress_roots)]:
                for group in sequence:
                    self.link(name, group, repeat, obj, "pin_left", roots)
        for group in ("A1", "A2"):
            self.link("no_graph", group, 1, no_graph, "pin_left", core_roots)
            self.link("two_isds", group, 1, core, "pin_left", core_roots, "two-isds.ld")
        for name, live_bytes in PLAN["controls"]["threshold"].items():
            defines = [f"PAD_BYTES={live_bytes - 12}"]
            if name == "at_nonexec":
                defines.append("NON_EXEC=1")
            obj = self.assemble("threshold_" + name, "threshold.s", defines)
            self.link("threshold_" + name, "B0", 1, obj, "before_marker",
                      ["bulk_marker", "after_marker", "ordered_marker"], threshold=True)
        dump(ROOT / "runs/execution.json", {"assemblies": self.assemblies, "links": self.links,
                                            "wall_s": time.monotonic() - self.start,
                                            "new_binary_executions": 0})


if __name__ == "__main__":
    check_frozen()
    (ROOT / "runs").mkdir()
    Runner().run()
