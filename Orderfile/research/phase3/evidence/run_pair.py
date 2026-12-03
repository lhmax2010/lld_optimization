"""Run the six admitted host-side links from the frozen FFmpeg G0 manifest."""
import hashlib
import json
import os
import resource
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parent
G0 = EVIDENCE / "g0"
RUNS = EVIDENCE / "links"

def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def read_json(path):
    return json.loads(path.read_text())

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")

def verify_paths(entries):
    for entry in entries:
        path = Path(entry["path"])
        if str(path.resolve()) != entry["resolved"] or sha256(path) != entry["sha256"]:
            raise ValueError(f"Frozen input changed: {path}")

def main():
    for line in (G0 / "freeze.sha256").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        if sha256(G0 / name) != expected:
            raise ValueError(f"G0 archive changed: {name}")
    experiment = read_json(G0 / "experiment.json")
    if experiment["status"] != "PASS":
        raise ValueError("G0 has not passed")
    arguments = {name: read_json(G0 / f"{name}.argv.json") for name in ("R-A1", "R-A2")}
    off, on = arguments["R-A1"], arguments["R-A2"]
    if off[:-1] != on[:-1] or (off[-1], on[-1]) != (
        "--call-graph-profile-sort=none", "--call-graph-profile-sort=cdsort"
    ):
        raise ValueError("Invalid paired linker arguments")
    cwd = Path(experiment["cwd"])
    work = Path(off[off.index("-o") + 1]).parent
    products = ("result.elf", "layout.map", "link.d")
    limits = experiment["limits"]
    if len(experiment["order"]) > limits["maximum_links"]:
        raise ValueError("Link budget exceeded")
    if shutil.disk_usage(work).free < limits["minimum_scratch_available_gib"] * 2**30:
        raise ValueError("Insufficient workspace")
    lock = read_json(G0 / "link-input-lock.json")
    inputs = [entry for kind in ("objects", "library_and_script_member_hashes", "metadata", "tools")
              for entry in lock[kind]]
    verify_paths(inputs)
    RUNS.mkdir(exist_ok=False)
    repetitions = Counter()
    first_hashes = {}
    known_paths = {Path(entry["resolved"]) for entry in inputs}
    for group in experiment["order"]:
        repetitions[group] += 1
        dest = RUNS / group / f"r{repetitions[group]}"
        dest.mkdir(parents=True)
        verify_paths(inputs)
        os.sched_setaffinity(0, {experiment["cpu"]})
        for name in products:
            if (work / name).exists():
                raise ValueError(f"Unexpected existing output: {work / name}")
        cmd = experiment["tool_wrapper"] + arguments[group]
        recorded_argv = ["/usr/bin/time", "-f", "%M", "-o", str(dest / "peak-rss.txt"),
                         "/usr/bin/timeout", "--kill-after=2s",
                         str(limits["wall_seconds_per_link"]), *cmd]
        write_json(dest / "ld.argv.json", arguments[group])
        write_json(dest / "command.json", {"cwd": str(cwd), "argv": recorded_argv, "cpu": experiment["cpu"]})
        vsize = limits["vsize_limit_kib"] * 1024
        def set_limits():
            resource.setrlimit(resource.RLIMIT_AS, (vsize, vsize))
        start = time.monotonic_ns()
        with (dest / "ld.stdout.txt").open("wb") as stdout, (dest / "ld.stderr.txt").open("wb") as stderr:
            proc = subprocess.run(recorded_argv, cwd=cwd, stdout=stdout, stderr=stderr,
                                  env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, preexec_fn=set_limits)
        wall_ms = (time.monotonic_ns() - start) / 1e6
        rss = int((dest / "peak-rss.txt").read_text().splitlines()[-1])
        write_json(dest / "resources.json", {"wall_ms": wall_ms, "peak_rss_kib": rss,
                                            "returncode": proc.returncode})
        for name in products:
            if (work / name).is_file():
                shutil.move(work / name, dest / name)
        if proc.returncode or rss > limits["peak_rss_kib_per_link"]:
            raise RuntimeError(f"Link failure or resource limit, see {dest}")
        # LLD emits subsequent empty dependency rules. The first target has all actual files.
        def resolve(token):
            return (cwd / token).resolve()
        dep_text = (dest / "link.d").read_text().replace("\\\n", " ")
        dependency_line = dep_text.splitlines()[0]
        observed = {resolve(token) for token in dependency_line.split(":", 1)[1].split()}
        if not observed or not observed <= known_paths:
            raise RuntimeError(f"LLD dependencies outside frozen inputs: {sorted(observed - known_paths)}")
        object_paths = {Path(entry["resolved"]) for entry in lock["objects"]}
        if not object_paths <= observed:
            raise RuntimeError(f"Missing frozen .o dependency: {sorted(object_paths - observed)}")
        write_json(dest / "dependency-paths.json", sorted(map(str, observed)))
        hashes = {name: sha256(dest / name)
                  for name in (*products, "ld.stdout.txt", "ld.stderr.txt", "dependency-paths.json")}
        write_json(dest / "hashes.json", hashes)
        if hashes != first_hashes.setdefault(group, hashes):
            raise RuntimeError(f"Nonreproducible ELF, Map or diagnostics: {dest}")
        print(group, repetitions[group], len(observed), f"{wall_ms:.3f} ms", f"{rss} KiB", flush=True)
    verify_paths(inputs)
    write_json(RUNS / "completion.json", {"status": "PASS", "repetitions": dict(repetitions)})

if __name__ == "__main__":
    main()
