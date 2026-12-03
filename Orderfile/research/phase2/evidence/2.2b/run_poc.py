"""Run the frozen synthetic-profile and ARM32 native link matrix."""
from collections import Counter
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT / "g0/experiment.json").read_text())
LIMITS = PLAN["limits"]
TOOLS = Path("/review-inputs/llvm-toolchain/usr")
RUNS = ROOT / "runs"
ENV = dict(os.environ, LC_ALL="C", TZ="UTC")


def sha(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


def load(path):
    return json.loads(path.read_text())


def check_frozen():
    if load(ROOT / "g0/admission.json")["status"] != "PASS":
        raise RuntimeError("G0 has not passed")
    for receipt in ("freeze.sha256", "toolchain.sha256", "validator.sha256"):
        for row in (ROOT / "g0" / receipt).read_text().splitlines():
            digest, filename = row.split("  ", 1)
            if sha(ROOT / filename) != digest:
                raise RuntimeError(f"Frozen artifact changed: {filename}")


def read_show(text):
    header = re.search(r"Temporal Profile Traces \(samples=(\d+) seen=(\d+)\):", text)
    if not header:
        raise ValueError("No temporal trace section printed by llvm-profdata show")
    samples, seen = map(int, header.groups())
    records = []
    for line in text[header.end():].splitlines():
        if not line:
            continue
        trace = re.fullmatch(r"  Temporal Profile Trace (\d+) \(weight=(\d+) count=(\d+)\):", line)
        if trace:
            index, weight, count = map(int, trace.groups())
            assert index == len(records)
            records.append({"weight": weight, "count": count, "symbols": []})
        elif line.startswith("    ") and records:
            records[-1]["symbols"].append(line.strip())
        else:
            raise ValueError(f"Unexpected trace line: {line}")
    assert len(records) == samples and all(len(t["symbols"]) == t["count"] for t in records)
    return {"samples": samples, "seen": seen, "traces": records}


class Runner:
    def __init__(self):
        self.counts = Counter()
        self.start = time.monotonic()

    def tool(self, kind, tool, args, folder, label, *, failure=False):
        assert time.monotonic() - self.start <= LIMITS["wall_budget_s"]
        self.counts[kind] += 1
        assert self.counts[kind] <= LIMITS[kind]
        folder.mkdir(parents=True, exist_ok=True)
        res = "/usr/bin/prlimit"
        bounded = [res, f"--as={LIMITS['process_as_bytes']}", f"--cpu={LIMITS['process_cpu_seconds']}",
                   f"--fsize={LIMITS['process_max_file_bytes']}", "--"]
        wrapper = [str(TOOLS / "lib64/ld-linux-x86-64.so.2"), "--library-path", str(TOOLS / "lib64"),
                   str(TOOLS / "bin" / tool)]
        command = ["/usr/bin/time", "-f", "%e\t%M", "-o", f"{label}.time.tsv", *bounded, *wrapper, *args]
        dump(folder / f"{label}.command.json", {"command": command, "cwd": str(folder),
             "env": {"LC_ALL": "C", "TZ": "UTC"}, "cpu": PLAN["cpu_affinity"]})
        dump(folder / f"{label}.argv.json", args)
        before = time.monotonic_ns()
        out_path = folder / f"{label}.stdout.txt"
        err_path = folder / f"{label}.stderr.txt"
        with out_path.open("wb") as out, err_path.open("wb") as err:
            with subprocess.Popen(command, cwd=folder, env=ENV, stdout=out, stderr=err,
                                  start_new_session=True) as process:
                try:
                    code = process.wait(timeout=LIMITS["process_timeout_s"])
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    raise
        elapsed = (time.monotonic_ns() - before)/1_000_000
        raw = (folder / f"{label}.time.tsv").read_text().splitlines()
        gnu, peak = raw[-1].split("\t")
        dump(folder / f"{label}.resources.json",
             {"returncode": code, "wall_ms": elapsed, "gnu_elapsed_s": float(gnu), "peak_rss_kib": int(peak)})
        assert (code == 1 if failure else code == 0) and int(peak) <= LIMITS["peak_rss_kib"], (folder, label, code)
        assert sum(path.stat().st_size for path in RUNS.rglob("*") if path.is_file()) < LIMITS["allocated_run_mib"]*1024**2
        return out_path.read_text(), err_path.read_text()

    def profdata(self, args, folder, label, **kwargs):
        return self.tool("profile_calls", "llvm-profdata", args, folder, label, **kwargs)

    def create_profile(self, name, files, cap, limit, repeat, order=True):
        folder = RUNS / "profiles" / name / f"r{repeat}"
        args = ["merge", "--num-threads=1", f"--temporal-profile-trace-reservoir-size={cap}",
                f"--temporal-profile-max-trace-length={limit}", "-o", "input.profdata",
                *[str(ROOT / "inputs" / f"{source}.proftext") for source in files]]
        _, err = self.profdata(args, folder, "merge")
        assert not err
        shown, err = self.profdata(["show", "--profile-version", "--temporal-profile-traces", "input.profdata"],
                                   folder, "show")
        assert not err
        decoded = read_show(shown)
        input_traces = [entry for f in files for entry in PLAN["profile"]["traces"][f]]
        expected_samples = min(cap, len(input_traces)) if limit else 0
        assert decoded["samples"] == expected_samples
        assert decoded["seen"] == (len(input_traces) if limit and cap else 0)
        prefixes = {weight: symbols[:limit] for weight,symbols in input_traces}
        assert all(trace["symbols"] == prefixes[trace["weight"]] for trace in decoded["traces"])
        weights = [trace["weight"] for trace in decoded["traces"]]
        assert len(set(weights)) == len(weights)
        if cap >= len(input_traces) and limit:
            assert weights == [weight for weight,_ in input_traces]
        dump(folder / "decoded.json", decoded)
        order_names = []
        if order:
            _, err = self.profdata(["order","--num-test-traces=0","input.profdata","-o","generated.orderfile"],
                                   folder,"order")
            assert not err
            order_names = [s for line in (folder / "generated.orderfile").read_text().splitlines()
                           if (s := line.strip()) and not s.startswith("#")]
        return {"decoded":decoded, "weights":weights, "profile_sha256":sha(folder / "input.profdata"),
                "order_sha256":sha(folder / "generated.orderfile") if order else None,
                "order_names":order_names}

    def assemble(self):
        folder = RUNS / "objects"
        args = ["-filetype=obj", "-triple="+PLAN["target"], "-mcpu="+PLAN["cpu"],
                str(ROOT / "inputs/temporal.s"), "-o", "temporal.o"]
        _, err = self.tool("assemblies", "llvm-mc", args, folder, "mc")
        assert not err
        obj = folder / "temporal.o"
        attributes = subprocess.check_output(["/usr/bin/readelf","-A",str(obj)],env=ENV,text=True)
        assert all(s in attributes for s in ("Tag_CPU_arch: v7","Tag_CPU_arch_profile: Application","Tag_THUMB_ISA_use: Thumb-2"))
        (folder / "attributes.txt").write_text(attributes)
        return obj

    def link(self, group, repeat, obj, profile, order, *, control=None):
        folder = RUNS / "links" / group / f"r{repeat}"
        graph, bp, explicit = PLAN["layouts"][group] if control is None else ("none","function",False)
        args = ["-m", "armelf_linux_eabi", "--threads=1", "-static", "--gc-sections", "--icf=all",
                "--print-icf-sections", "--print-gc-sections", "--emit-relocs", "--build-id=sha1",
                f"--call-graph-profile-sort={graph}", f"--bp-startup-sort={bp}", "--bp-compression-sort=none",
                "--verbose-bp-section-orderer","-Map","layout.map","-e","boot_a","-o","result.elf"]
        if control != "bp_missing_profile":
            args.append(f"--irpgo-profile={profile}")
        if explicit:
            args.append(f"--symbol-ordering-file={order}")
        if control == "bp_text_graph_conflict":
            args.append(f"--call-graph-ordering-file={ROOT / 'inputs/control.callgraph'}")
        for name in PLAN["root_symbols"]:
            args.extend(["-u",name])
        args.append(str(obj))
        failure = control in {"bp_missing_profile","bp_text_graph_conflict"}
        _, err = self.tool("links","ld.lld",args,folder,"ld",failure=failure)
        if failure:
            expected = {"bp_missing_profile":"must be used with --irpgo-profile",
                        "bp_text_graph_conflict":"incompatible with --call-graph-ordering-file"}[control]
            assert expected in err and not (folder / "result.elf").exists()
            return
        receipts = {name: sha(folder / name) for name in ("layout.map","result.elf","ld.stdout.txt","ld.stderr.txt")}
        dump(folder / "hashes.json", receipts | {"input_object":sha(obj),"profile":sha(profile),
                                              "orderfile":sha(order) if explicit else None})
        if repeat > 1:
            assert load(folder.parent / "r1/hashes.json") == load(folder / "hashes.json")
        if group in ("E0","E1"):
            names = sorted(re.findall("symbol ordering file: no such symbol: ([^\n]+)", err))
            assert names == sorted(PLAN["symbol_distinctions"]["expected_explicit_absent"])
            assert len(err.splitlines()) == len(names)
        elif group == "F0":
            expect = PLAN["expected_bp_aggregate"]
            assert f"Functions for startup: {expect['count']} ({expect['bytes']} bytes)" in err
            assert not any("warning:" in line or "error:" in line for line in err.splitlines())
        elif control == "bp_empty_trace":
            assert "Functions for startup: 0 (0 bytes)" in err
        else:
            assert not err

    def run(self):
        p = PLAN["profile"]
        main = [self.create_profile("main",["main"],p["main_cap"],p["main_max_length"],i) for i in (1,2)]
        assert main[0] == main[1] and main[0]["order_names"] == PLAN["expected_offline_order"]
        main_folder = RUNS / "profiles/main/r1"
        profile = main_folder / "input.profdata"
        orderfile = main_folder / "generated.orderfile"
        _, err = self.profdata(["order","--num-test-traces=1",str(profile),"-o","rejected.orderfile"],
                               RUNS / "profiles/invalid_holdout", "order",failure=True)
        assert "must be smaller than the total number of traces" in err
        # Bind indexed bytes and the generated names before compiling fixture.
        dump(RUNS / "link-input-profile-lock.json", {"profile_sha256":sha(profile),
            "order_sha256":sha(orderfile),"main_profile":main[0],"locked_before_assembly":True})
        sensitivities = {}
        for name in p["sensitivity"]:
            v = p["sensitivity"][name]
            repeats = [self.create_profile(name,v["files"],v["cap"],v["limit"],i,order=bool(v["limit"])) for i in (1,2)]
            assert repeats[0] == repeats[1]
            sensitivities[name] = repeats[0]
        dump(RUNS / "profile-validation.json", {"main":main[0],"sensitivity":sensitivities,
                                                "same_settings_repetitions":2})
        obj = self.assemble()
        assert sha(profile) == load(RUNS / "link-input-profile-lock.json")["profile_sha256"]
        assert sha(orderfile) == load(RUNS / "link-input-profile-lock.json")["order_sha256"]
        for i, sequence in enumerate(PLAN["measurement_orders"],1):
            for group in sequence:
                self.link(group,i,obj,profile,orderfile)
        for name in ("bp_missing_profile","bp_text_graph_conflict","bp_empty_trace"):
            control_profile = RUNS/"profiles/drop_ab/r1/input.profdata" if name=="bp_empty_trace" else profile
            self.link(name,1,obj,control_profile,orderfile,control=name)
        dump(RUNS / "execution.json", {"calls":dict(self.counts),"wall_s":time.monotonic()-self.start,
                                        "arm_elf_executions":0})


if __name__ == "__main__":
    check_frozen()
    os.sched_setaffinity(0,{PLAN["cpu_affinity"]})
    RUNS.mkdir()
    Runner().run()
