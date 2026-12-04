"""Use LLVM 22.1.8 Orderfile generation with typed, isolated profile inputs."""
from hashlib import md5
import re
import subprocess

from shared import FIXTURE, artifact, require

HEADER = re.compile(r"^Temporal Profile Traces \(samples=(\d+) seen=(\d+)\):$", re.M)
RECORD = re.compile(r"^  Temporal Profile Trace (\d+) \(weight=(\d+) count=(\d+)\):\n((?:    [^\n]+\n)+)", re.M)
TRACE_ONLY = "TRACE_ONLY_SYNTHETIC"


class Profdata:
    def __init__(self, base, settings):
        self.receipt = settings["tool"]
        tool = artifact(base, self.receipt)
        launcher = settings.get("launcher")
        self.probe = [str(tool)]
        loader = settings.get("host_loader")
        require(not (loader and launcher), "profile tool has two launchers")
        if loader:
            linker = artifact(base, loader["tool"])
            require(linker.name == "ld-linux-x86-64.so.2", "wrong pinned host profile loader")
            lib = (base/loader["library_path"]).resolve(strict=True)
            require(lib.is_dir(), "missing host profile library directory")
            self.probe = [str(linker), "--library-path", str(lib), str(tool)]
        if launcher:
            qemu = artifact(base, launcher["tool"])
            require(qemu.name in ("qemu-arm", "qemu-arm-static") and launcher["cpu"] == "cortex-a15",
                    "only the pinned ARM user-mode launcher is supported")
            sysroot = (base/launcher["sysroot"]).resolve(strict=True)
            self.probe = [str(qemu), "-cpu", launcher["cpu"], "-L", str(sysroot), str(tool)]
        self.version = subprocess.check_output([*self.probe, "--version"], timeout=25, text=True).strip()
        require(re.search(r"LLVM version 22\.1\.8\b", self.version), "expected LLVM 22.1.8")

    def run(self, command, *args):
        require(command in ("show", "merge", "order"), "unexpected profile consumer")
        return subprocess.check_output([*self.probe, command, *map(str, args)], timeout=120, text=True)

    def show(self, path):
        return parse_show(self.run("show", "--temporal-profile-traces", "--binary-ids", path))

    def merge(self, inputs, output, traces, *, text=False, frozen_options=None):
        require(traces and all(names for _, names in traces), "empty merge traces")
        args = ["--num-threads=1", f"--temporal-profile-trace-reservoir-size={len(traces)}",
                f"--temporal-profile-max-trace-length={max(len(names) for _, names in traces)}"]
        if frozen_options is not None:
            require(not text and frozen_options == ["--num-threads=1",
                    f"--temporal-profile-trace-reservoir-size={len(traces)}",
                    "--temporal-profile-max-trace-length=1000000"], "unsupported native merge lock")
            args = frozen_options
        if text:
            args.append("--text")
        self.run("merge", *args, *inputs, "-o", output)


def parse_show(text):
    marker = HEADER.search(text)
    require(marker and int(marker[1]) == int(marker[2]) > 0, "Temporal stream empty, truncated, or incomplete")
    binary_ids = re.search(r"^Binary IDs:[ \t]*\n((?:[0-9a-fA-F]+\n)+)", text, re.M)
    ids = binary_ids[1].lower().splitlines() if binary_ids else []
    traces = []
    body = text[marker.end():].lstrip("\n")
    end = 0
    for match in RECORD.finditer(body):
        index, weight, count = map(int, match.groups()[:3])
        names = [line.strip() for line in match[4].splitlines()]
        require(match.start() == end and index == len(traces) and weight > 0 and count == len(names)
                and len(names) == len(set(names)), "Temporal sequence, weight or function identity changed")
        traces.append((weight, names))
        end = match.end()
    require(len(traces) == int(marker[1]) and not body[end:].strip(), "Temporal report has incomplete records")
    return ids, traces


def read_native_order(text):
    lines = text.splitlines()
    header = re.fullmatch(r"# Ordered (\d+) functions", lines[0]) if lines else None
    require(header, "unexpected llvm-profdata order header")
    source, result = None, []
    for line in lines[1:]:
        if line.startswith("# Warning:"):
            continue
        if line.startswith("# "):
            require(not source, "unpaired source comment in LLVM order")
            source = line[2:]
        elif line:
            require(not line.startswith("#") and not any(c.isspace() for c in line), "invalid order symbol")
            result.append(f"{source};{line}" if source else line)
            source = None
    require(not source and len(result) == len(set(result)) == int(header[1]), "incomplete or ambiguous LLVM order")
    return result


def checked_order(profdata, indexed, traces, work):
    identities = {name for _, names in traces for name in names}
    require(len({guid(name) for name in identities}) == len(identities), "LLVM GUID collision in one DSO")
    native = work/"native-order.txt"
    profdata.run("order", indexed, "-o", native)
    result = read_native_order(native.read_text())
    require(set(result) == identities,
            "LLVM order did not preserve every exact trace identity or source namespace")
    return result


def guid(name):
    # LLVM's MD5Hash takes the little-endian low 64 bits of the complete IRPGO name.
    return int.from_bytes(md5(name.encode(), usedforsecurity=False).digest()[:8], "little")


def synthetic_bp(profdata, traces, work):
    namespace = sorted({name for _, seq in traces for name in seq})
    require(all(re.fullmatch(r"[^#:,\s]+", name) is not None for name in namespace),
            "synthetic carrier name cannot be represented losslessly")
    require(len({guid(name) for name in namespace}) == len(namespace), "LLVM GUID collision in one DSO")
    lines = [":ir", ":temporal_prof_traces", str(len(traces)), str(len(traces))]
    for weight, names in traces:
        lines.extend((str(weight), ",".join(names)))
    for name in namespace:
        lines.extend(("", name, "0", "1", "1"))
    text, indexed, exported, replay = (work/name for name in ("trace-only.proftext", "trace-only.profdata",
                                                               "trace-only-export.proftext", "trace-only-replay.profdata"))
    text.write_text("\n".join(lines) + "\n")
    profdata.merge([text], indexed, traces)
    require(profdata.show(indexed) == ([], traces), "synthetic indexed import changed names, weights or trace order")
    profdata.merge([indexed], exported, traces, text=True)
    profdata.merge([exported], replay, traces)
    require(profdata.show(replay) == ([], traces), "synthetic LLVM text round-trip changed trace semantics")
    order = checked_order(profdata, indexed, traces, work)
    return order, {"profile_semantic": TRACE_ONLY, "allowed_consumers": ["llvm-profdata merge/show/order"],
                   "measurements": "NO_REAL_COUNTERS", "temporary_profile_only": True,
                   "profile_name_guid": {name: f"{guid(name):016x}" for name in namespace},
                   "text_round_trip": "EXACT_TRACE_LISTS_WEIGHTS_AND_NAMES"}


def native_profile_inputs(profdata, spec, base, expected_id, classification):
    paths, traces, origins = [], [], []
    for entry in spec:
        expected_format = entry["format"]
        fixture = classification == FIXTURE
        require(entry["classification"] == classification
                and entry["origin"] == (FIXTURE if fixture else "NATIVE_LLVM_TEMPORAL")
                and expected_format in ("PROFRAW", "PROFDATA")
                and entry.get("synthetic_profile") is fixture, "J7 requires a native Temporal Profile manifest")
        path = artifact(base, entry["input"])
        require(path not in paths and path.suffix.lower() == "."+expected_format.lower(),
                "unsupported or repeated native profile")
        ids, observed = profdata.show(path)
        require(ids == [expected_id] or (classification == FIXTURE and not ids), "native profile provider differs")
        require(len(entry["trace_origins"]) == len(observed), "native merged profile trace origins are missing")
        paths.append(path)
        traces.extend(observed)
        origins.extend({**origin, "input_sha256": entry["input"]["sha256"]} for origin in entry["trace_origins"])
    require(traces, "native profile has not been provided")
    return paths, traces, origins
