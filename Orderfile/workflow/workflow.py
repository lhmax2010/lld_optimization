#!/usr/bin/env python3
"""Bind first-seen profiles to exact names and dispatch the existing orderfile tools."""
import argparse
from collections import Counter, defaultdict
from hashlib import file_digest
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PHASE2 = ROOT.parent / "research/phase2"
PHASE3 = ROOT.parent / "research/phase3"
sys.path.insert(0, str(PHASE2 / "validator"))
from elf import ELF

sys.path.insert(0, str(ROOT / "vendor/chromium"))
from cluster import Clustering

MARKERS = ("av_poc_phase_open", "av_poc_phase_first_frame", "av_poc_phase_flush", "av_poc_phase_end")


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def sha(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def event(name=None, **details):
    return {"symbol": name, "role": "marker" if name in MARKERS else "function", **details}


def describe_phases(events):
    marks = [e["symbol"] for e in events if e["role"] == "marker"]
    check(not marks or marks == list(MARKERS), f"missing/duplicated business marker: {marks}")
    phase = "before_open" if marks else "UNKNOWN"
    for e in events:
        if e["role"] == "marker":
            phase = MARKERS.index(e["symbol"])
        e["business_phase"] = phase
    return bool(marks)


def temporal(path, scenes):
    raw = path.read_text().splitlines()
    header = re.search(r"Temporal Profile Traces \(samples=(\d+) seen=(\d+)\):", "\n".join(raw))
    ids = [line.strip() for line in raw if re.fullmatch(r"[0-9a-fA-F]{40,64}", line.strip())]
    check(header and len(ids) == 1, "expected Temporal report with one training DSO Build ID")
    captures = []
    current = None
    for line in raw:
        match = re.fullmatch(r"  Temporal Profile Trace (\d+) \(weight=(\d+) count=(\d+)\):", line)
        if match:
            index, weight, count = map(int, match.groups())
            check(index == len(captures) and index < len(scenes), "unregistered Temporal scene or trace index")
            current = {"scene": scenes[index], "run": index, "weight": weight, "count": count, "events": []}
            captures.append(current)
        elif current and line.startswith("    "):
            raw_name = line.strip()
            src, sep, name = raw_name.partition(";")
            check(bool(src) and (not sep or bool(name)), "malformed LLVM linkage identity")
            current["events"].append(event(name if sep else src, source=src if sep else None,
                                           profile_identity=raw_name, mapping="SYMBOL_FROM_PROFILE"))
    check(len(captures) == len(scenes) == int(header[1]) and int(header[2]) >= int(header[1]), "Temporal trace count mismatch")
    for item in captures:
        check(len(item["events"]) == item["count"], "Temporal trace length mismatch")
        item["marker_semantics"] = describe_phases(item["events"])
    return {"schema": 1, "collector": "llvm-temporal", "capture_semantics": "per-function first seen, timestamp rank",
            "container_sha256": sha(path), "build_id": ids[0], "traces_seen": int(header[2]), "captures": captures}


class ELFNames:
    def __init__(self, path):
        self.elf = ELF(path)
        syms = self.elf.symbols()
        check(syms is not None, "matching full symbol table required")
        self.text_index = next(i for i, s in enumerate(self.elf.sections) if s.name == ".text")
        self.defined = Counter(s.name for s in syms if s.section != 0)
        self.functions = [s for s in syms if s.type == 2 and s.section == self.text_index]
        self.positive = [(self.elf.code_address(s), self.elf.code_address(s) + s.size, s.name)
                         for s in self.functions if s.size > 0]
        self.lookup = {s.name: s for s in self.functions if self.defined[s.name] == 1 and s.size > 0}

    def map_offsets(self, positions):
        """Sweep positive-size .text ranges using half-open addresses; expose all overlaps."""
        starts = sorted(self.positive)
        active = []
        index = 0
        result = {}
        for address in sorted(set(positions)):
            while index < len(starts) and starts[index][0] <= address:
                active.append(starts[index])
                index += 1
            active = [item for item in active if address < item[1]]
            result[address] = sorted({item[2] for item in active})
        return result


def offsets(recordings, elf_path, expected_sha, format_name, tool_anchor):
    check(sha(elf_path) == expected_sha, "offset profile/ELF hash mismatch")
    elf = ELFNames(elf_path)
    check(elf.elf.machine == 40 and not elf.elf.is_64 and elf.elf.endian == "<" and elf.elf.build_id,
          "PoC offset mapper requires ARM ELF32 with Build ID")
    if format_name == "chromium":
        anchors = elf.elf.symbols(wanted={tool_anchor})
        check(len(anchors) == 1, "Chromium start-of-text anchor absent or ambiguous")
        base = elf.elf.code_address(anchors[0]) & ~1
    else:
        # ET_DYN image-relative offsets are link-time VAs only for a zero-based image.
        phoff = elf.elf.unpack("I", 28)[0]
        stride, count = elf.elf.unpack("HH", 42)
        segments = [elf.elf.unpack("IIIIIIII", phoff + i * stride) for i in range(count)]
        loads = [row[2] - row[1] for row in segments if row[0] == 1]
        check(elf.elf.type == 3 and loads and min(loads) == 0, "expected zero-based Tizen ET_DYN")
        base = 0
    cases = []
    for scenario in recordings:
        scene, run, phase, dump = scenario.split(":", 3)
        file = Path(dump)
        lines = file.read_text().splitlines()
        dropped = None
        module = elf_path.name
        pid = None
        if format_name == "tizen":
            check(lines and lines[0] == "# tizen-orderfile-dump v1", "wrong offset dump version")
            meta = dict(line.removeprefix("# ").split(": ", 1) for line in lines[1:] if line.startswith("# "))
            dropped = int(meta["dropped"])
            module = Path(meta["module"]).name
            pid = int(meta["pid"])
            values = [(int(fields[0]), int(fields[1], 16)) for line in lines if not line.startswith("#")
                      and (fields := line.split())]
        else:
            values = [(int(phase), int(line)) for line in lines if line.strip()]
        check(values and all(p >= 0 and n >= 0 for p, n in values), "empty or invalid offset dump")
        addresses = [base + (n & ~1) for _, n in values]
        mapped = elf.map_offsets(addresses)
        events = []
        for (source_phase, raw_offset), address in zip(values, addresses):
            names = mapped[address]
            state = "EXACT_RANGE" if len(names) == 1 else "AMBIGUOUS" if names else "UNKNOWN"
            events.append(event(names[0] if len(names) == 1 else None, raw_offset=raw_offset,
                                source_phase=source_phase, candidate_names=names, mapping=state))
        cases.append({"scene": scene, "run": run, "weight": 1, "process": "decoder",
                      "pid": pid, "module_basename": module, "drop_count": dropped,
                      "dump_sha256": sha(file), "marker_semantics": describe_phases(events), "events": events})
    return {"schema": 1, "collector": "tizen-chromium-style" if format_name == "tizen" else "chromium-offsets",
            "capture_semantics": "first hit per module offset" if format_name == "tizen"
            else "Chromium text-anchor per-phase return address, first hit in collector granularity",
            "offset_coordinate": "elf-vaddr" if format_name == "tizen" else "code-anchor-relative",
            "training_elf_sha256": expected_sha, "build_id": elf.elf.build_id, "captures": cases}


def ranked_order(path):
    names = [line.strip() for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith("#")]
    check(names and len(names) == len(set(names)), "expected non-empty unique orderfile names")
    check(all(not any(c.isspace() for c in n) for n in names), "unsupported orderfile token")
    return {"schema": 1, "kind": "symbol-rank-only", "source_sha256": sha(path),
            "capture_semantics": "UNKNOWN", "scenario": "UNKNOWN", "phase": "UNKNOWN", "ranked_symbols": names}


def unique(items):
    return list(dict.fromkeys(items))


def projection(captures, release):
    raw = unique(e["symbol"] for c in captures for e in c["events"] if e["role"] == "function" and e["symbol"])
    qualified = {n for n in raw if n in release.lookup}
    return qualified, {"named_unique": len(raw), "unique_exact_release": len(qualified),
                       "unresolved_release_names": [n for n in raw if n not in qualified],
                       "ambiguous_release_names": [n for n in raw if release.defined[n] > 1],
                       "unresolved_offset_events": sum(e["symbol"] is None for c in captures for e in c["events"])}


def matrix(temporal_input, chromium_input, release, output):
    inputs = {"T": load(temporal_input), "C": load(chromium_input)}
    cases = {}
    for lane, profile in inputs.items():
        by_scene = {}
        for c in profile["captures"]:
            # Bare capture repeats are evidence. Consume the first repeat once per scene.
            if c["scene"] not in by_scene:
                by_scene[c["scene"]] = c
        check(by_scene and all(c["weight"] == 1 for c in by_scene.values()), "matrix requires one unit-weight run per scene")
        check(all(c.get("drop_count") in (0, None) for c in by_scene.values()), "capture reports dropped events")
        cases[lane] = list(by_scene.values())
    check([x["scene"] for x in cases["T"]] == [x["scene"] for x in cases["C"]], "capture scenes differ")
    elf = ELFNames(release)
    names = {lane: projection(trace, elf) for lane, trace in cases.items()}
    common = names["T"][0] & names["C"][0]
    check(len(common) >= 2, "insufficient exact common names for comparison")
    output.mkdir(parents=True, exist_ok=True)
    info = {"release_sha256": sha(release), "release_build_id": elf.elf.build_id,
            "common_names": sorted(common), "collectors": {}}
    for lane, traces in cases.items():
        lists = [unique(e["symbol"] for e in cap["events"] if e["symbol"] in common) for cap in traces]
        check(all(lists), "empty projected scene")
        save(output / f"{lane}.json", {"schema": 1, "collector": inputs[lane]["collector"],
              "scenes": [cap["scene"] for cap in traces], "symbol_lists": lists})
        stats = names[lane][1]
        stats["exact_pct"] = 100 * stats["unique_exact_release"] / stats["named_unique"]
        info["collectors"][lane] = {**stats, "projected_trace_sha256": sha(output / f"{lane}.json"),
                                    "lengths": list(map(len, lists)),
                                    "dropped_events": [cap.get("drop_count") for cap in traces]}
    save(output / "identity.json", info)


def llvm(*args, sdk):
    if sdk is None:
        command = ["llvm-profdata", *args]
    else:
        sysroot = sdk.resolve() / "sysroot"
        command = ["qemu-arm-static", "-cpu", "cortex-a15", "-L", str(sysroot),
                   str(sysroot / "usr/bin/llvm-profdata"), *args]
    version = subprocess.check_output([*command[:-len(args)], "--version"], text=True)
    check("22.1.8" in version, "expected llvm-profdata 22.1.8")
    subprocess.run(command, check=True, timeout=45)


def generate(projected, backend, output, sdk=None):
    data = load(projected)
    lists = data["symbol_lists"]
    required = set().union(*map(set, lists))
    check(all(len(l) == len(set(l)) for l in lists) and len(required) > 1, "invalid projected first-seen lists")
    if backend == "chromium":
        result = Clustering.ClusteredSymbolLists(lists, None)
    else:
        check(all(re.fullmatch(r"[^\s,;:]+", n) for n in required), "symbol unavailable in projected LLVM text grammar")
        text = output.with_suffix(".proftext")
        profile = output.with_suffix(".profdata")
        native = output.with_suffix(".native-order")
        records = [":ir", ":temporal_prof_traces", str(len(lists)), str(len(lists))]
        for l in lists:
            records.extend(("1", ",".join(l)))
        # Placeholder counters make a valid trace-carrier profile. Used for llvm-profdata order only.
        for i, name in enumerate(sorted(required), 1):
            records.extend(("", name, str(i), "1", "1"))
        text.write_text("\n".join(records) + "\n")
        llvm("merge", "--num-threads=1", f"--temporal-profile-trace-reservoir-size={len(lists)}",
             f"--temporal-profile-max-trace-length={max(map(len, lists))}", str(text), "-o", str(profile), sdk=sdk)
        llvm("order", str(profile), "-o", str(native), sdk=sdk)
        result = [line.strip() for line in native.read_text().splitlines() if line.strip() and not line.startswith("#")]
    check(len(result) == len(required) and set(result) == required, f"{backend}: incomplete or duplicate rank")
    output.write_text("\n".join(result) + "\n")
    save(output.with_suffix(".receipt.json"), {"backend": backend, "trace_sha256": sha(projected),
         "orderfile_sha256": sha(output), "ranks": len(result)})


def strategy(mode, order=None, cdsort=False):
    if mode == "h1":
        h1 = PHASE3 / "evidence/3.3c/H1.order"
        check(sha(h1) == load(h1.with_name("g0.json"))["h1_order_sha256"], "frozen H1 changed")
        return {"scope": "frozen FFmpeg E1 release only", "argv":
                ["--call-graph-profile-sort=cdsort", f"--symbol-ordering-file={h1}"]}
    flags = ["--call-graph-profile-sort=cdsort" if mode == "cdsort" or cdsort else "--call-graph-profile-sort=none"]
    if mode == "orderfile":
        check(order is not None and order.is_file(), "explicit orderfile required")
        flags.append(f"--symbol-ordering-file={order.resolve()}")
    return {"scope": "ELF LLD 22.1.8; bind configured target inputs before linking", "argv": flags}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--version", action="version", version="Unified Orderfile Workflow 0.1")
    sub = cli.add_subparsers(dest="command", required=True)
    t = sub.add_parser("adapt-temporal")
    t.add_argument("--trace", type=Path, required=True)
    t.add_argument("--scenes", nargs="+", required=True)
    t.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("adapt-offsets")
    c.add_argument("--format", choices=("tizen", "chromium"), required=True)
    c.add_argument("--elf", type=Path, required=True)
    c.add_argument("--elf-sha256", required=True)
    c.add_argument("--text-anchor", default="linker_script_start_of_text")
    c.add_argument("--recording", action="append", required=True, help="scene:run:phase:path")
    c.add_argument("--out", type=Path, required=True)
    o = sub.add_parser("adapt-orderfile")
    o.add_argument("--order", type=Path, required=True)
    o.add_argument("--out", type=Path, required=True)
    m = sub.add_parser("matrix-inputs")
    for name in ("temporal", "chromium", "release", "out"):
        m.add_argument("--" + name, required=True, type=Path)
    g = sub.add_parser("generate")
    g.add_argument("--backend", choices=("llvm-bp", "chromium"), required=True)
    g.add_argument("--trace", type=Path, required=True)
    g.add_argument("--sdk", type=Path)
    g.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("strategy")
    s.add_argument("mode", choices=("baseline", "cdsort", "h1", "orderfile"))
    s.add_argument("--order", type=Path)
    s.add_argument("--cdsort", action="store_true")
    v = sub.add_parser("validate")
    v.add_argument("--manifest", type=Path, required=True)
    v.add_argument("--out", type=Path, required=True)
    a = cli.parse_args()
    if a.command == "adapt-temporal":
        save(a.out, temporal(a.trace, a.scenes))
    elif a.command == "adapt-offsets":
        save(a.out, offsets(a.recording, a.elf, a.elf_sha256, a.format, a.text_anchor))
    elif a.command == "adapt-orderfile":
        save(a.out, ranked_order(a.order))
    elif a.command == "matrix-inputs":
        matrix(a.temporal, a.chromium, a.release, a.out)
    elif a.command == "generate":
        generate(a.trace, a.backend, a.out, a.sdk)
    elif a.command == "strategy":
        print(json.dumps(strategy(a.mode, a.order, a.cdsort), indent=2))
    else:
        subprocess.run([sys.executable, "-B", str(PHASE2 / "validator/validate.py"),
                        "--manifest", str(a.manifest), "--out", str(a.out)], check=True)


if __name__ == "__main__":
    main()
