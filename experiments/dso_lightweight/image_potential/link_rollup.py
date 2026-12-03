#!/usr/bin/env python3
"""Inventory visible link flags in historical logs using dso-diagnose in read-only mode."""

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import sys
from urllib.parse import unquote

EXPECTED = ["--as-needed", "-z,relro", "-O1", "--hash-style=gnu", "-z,max-page-size=4096", "--gc-sections"]
DRIVER = re.compile(r"(?:[\w.+-]+-)?(?:clang(?:\+\+)?|gcc|g\+\+|cc|c\+\+)(?:-[\d.]+)?$")
TIME = re.compile(r"^\[\s*\d+(?:\.\d+)?s\]\s*")
NOISE = re.compile(r"^(?:(?:\+\s+)|(?:libtool: link: )|(?:\[\d+/\d+\]\s+))+")
ENV_FLAGS = re.compile(r"^\++\s+(?:export\s+)?LDFLAGS=(.*)$")
ARM = re.compile(r"arm(?:v[5-8][\w-]*)?-.*(?:gnueabi|linux)|--target=arm")
PROBE = re.compile(r"(^|/)(?:conftest|cmTC_|crtfastmath|SanityCheck|sanitycheck|testCCompiler)")


def read_diag(path):
    spec = importlib.util.spec_from_file_location("dso_diagnose", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def forwarded(args):
    """Show only the order visible in the driver log. Driver injection stays unknown."""
    result = []
    tokens = iter(args)
    for arg in tokens:
        if arg.startswith("-Wl,"):
            result.extend(arg[4:].split(","))
        elif arg == "-Xlinker":
            result.append(next(tokens))
        elif arg in {"-l", "-L", "-z", "-o", "-T", "-u"}:
            result.extend((arg, next(tokens)))
        elif arg.startswith(("-l", "-L", "-z", "--library", "@")) or arg in {"-static", "-shared"}:
            result.append(arg)
        elif not arg.startswith("-") and re.search(r"\.so(?:\..+)?$|\.a$", arg):
            result.append(arg)
    return result


def flag_bits(argv, default, diag):
    model = diag.linker_model(argv, default, EXPECTED)
    inputs = [lib for lib in model["library_inputs"] if not lib["static"] and lib["kind"] != "archive"]
    pos_on = [e["index"] for e in model["as_needed_events"] if e["option"] == "--as-needed"]
    cut = pos_on[-1] if pos_on else 0
    off_before_later_on = [lib["input"] for lib in inputs if lib["index"] < cut and lib["as_needed"] is False]
    unknown_before_later_on = [lib["input"] for lib in inputs if lib["index"] < cut and lib["as_needed"] is None]
    flags = {e["expected"]: e["status"] for e in model["expected_flags"]}
    return dict(
        flags=flags, as_needed_on_tokens=len(pos_on),
        library_inputs=len(inputs), on_inputs=sum(x["as_needed"] is True for x in inputs),
        off_inputs=sum(x["as_needed"] is False for x in inputs),
        unknown_inputs=sum(x["as_needed"] is None for x in inputs),
        off_before_later_on=off_before_later_on, unknown_before_later_on=unknown_before_later_on,
    )


def commands(line):
    tokens = shlex.split(NOISE.sub("", line))
    start = 0
    for i, token in enumerate([*tokens, "&&"]):
        if token not in {"&&", ";", "||", "|"}:
            continue
        segment = tokens[start:i]
        start = i + 1
        while segment and (Path(segment[0]).name in {"ccache", "sccache", "env", ":"}
                           or re.match(r"^\w+=", segment[0])):
            segment = segment[1:]
        if segment:
            yield segment


def inspect_log(path, diag):
    detail = Counter()
    flags = {f: Counter() for f in EXPECTED}
    assignments = []
    payload = path.read_bytes()
    content = gzip.decompress(payload).decode("utf-8", errors="replace")
    for line_no, line in enumerate(content.splitlines(), 1):
        line = TIME.sub("", line).strip()
        assign = ENV_FLAGS.fullmatch(line)
        if assign:
            try:
                normalized = " ".join(shlex.split(assign[1]))
            except ValueError:
                continue
            if "$" not in normalized and (not assignments or assignments[-1][1] != normalized):
                assignments.append((line_no, normalized))
        if " -o " not in line or not re.search(r"(?:clang|gcc|g\+\+|c\+\+|\bcc\b|\bld\b)", line):
            continue
        try:
            candidates = list(commands(line))
        except ValueError:
            detail["unparsed_shell_candidates"] += 1
            continue
        for argv in candidates:
            name = Path(argv[0]).name
            linker = diag.is_linker(name)
            if not (linker or DRIVER.fullmatch(name)):
                continue
            if any(x in argv for x in ("-c", "-E", "-S", "-M", "-MM", "-r", "--relocatable", "-###")):
                continue
            if "-o" not in argv or argv.index("-o") == len(argv) - 1:
                continue
            output = argv[argv.index("-o") + 1]
            if PROBE.search(output):
                continue
            detail["visible_lines"] += 1
            target = bool(ARM.search(argv[0])) or any(ARM.search(x) for x in argv[1:]
                                                     if x.startswith(("--target=", "arm")))
            detail["explicit_arm_lines"] += target
            if any(arg.startswith("@") or arg.startswith("-Wl,@") for arg in argv[1:]):
                detail["response_contents_unavailable"] += 1
                continue
            try:
                args = argv if linker else ["ld", *forwarded(argv[1:])]
                report = flag_bits(args, None, diag)
            except (ValueError, StopIteration):
                detail["unmodeled_flag_state"] += 1
                continue
            tier = "literal_linker" if linker else "driver"
            detail[f"{tier}_modeled"] += 1
            detail["with_potential_dso_inputs"] += bool(report["library_inputs"])
            detail["as_needed_token"] += bool(report["as_needed_on_tokens"])
            detail["as_needed_missing_token"] += not report["as_needed_on_tokens"]
            detail["explicit_off_before_later_on"] += bool(report["off_before_later_on"])
            detail["unknown_before_later_on"] += bool(report["unknown_before_later_on"])
            for flag, status in report["flags"].items():
                flags[flag][status] += 1
    environment = []
    for line_no, assignment in assignments:
        report = flag_bits(["ld", *forwarded(shlex.split(assignment))], None, diag)
        visible = [flag for flag, status in report["flags"].items()
                   if status == "present" or flag == "--as-needed" and report["as_needed_on_tokens"]]
        environment.append({"line": line_no, "value": assignment, "visible_policy": visible})
    return {"package": unquote(path.name.removesuffix(".buildlog.txt.gz")),
            "sha256": hashlib.sha256(payload).hexdigest(), "commands": dict(detail),
            "flags": {f: dict(hits) for f, hits in flags.items()}, "ldflags_assignments": environment}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--diagnose", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    diag = read_diag(args.diagnose)
    records = [inspect_log(path, diag) for path in sorted(args.logs.glob("*.buildlog.txt.gz"))]
    if not records:
        parser.error("no historical build logs")
    counts = Counter()
    flags = {f: Counter() for f in EXPECTED}
    for item in records:
        counts.update(item["commands"])
        for name, hits in item["flags"].items():
            flags[name].update(hits)
    samples = {}
    for label, relative, initial in [
        ("libpsl-A", "libpsl/A/final-argv.log", False),
        ("libpsl-B", "libpsl/B/final-argv.log", False),
        ("Bluetooth-A", "bluetooth/A/build.log", None),
    ]:
        path = args.archive / relative
        argv = diag.link_argv(path)
        if any(x.startswith("@") for x in argv[1:]):
            raise ValueError(f"archived trace requires response files: {relative}")
        sample = flag_bits(argv, initial, diag)
        samples[label] = dict(path=relative, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                              linker=Path(argv[0]).name, **sample)
    summary = {
        "log_snapshot": "Tizen 20261120.082536 headed ARMv7l",
        "historical_logs": len(records), "commands": dict(counts),
        "logs_with_modeled_driver_or_linker": sum(bool(x["commands"].get("driver_modeled")
                                                  or x["commands"].get("literal_linker_modeled")) for x in records),
        "logs_with_unknown_inputs_before_later_on": sum(bool(x["commands"].get("unknown_before_later_on")) for x in records),
        "logs_with_explicit_off_before_later_on": sum(bool(x["commands"].get("explicit_off_before_later_on")) for x in records),
        "visible_policy_status_on_modeled_commands": {flag: dict(hits) for flag, hits in flags.items()},
        "logs_with_initial_ldflags": sum(bool(x["ldflags_assignments"]) for x in records),
        "initial_ldflags_top": dict(Counter(x["ldflags_assignments"][0]["value"] for x in records
                                          if x["ldflags_assignments"]).most_common(5)),
        "logs_with_later_ldflags_losing_initial_policy": sum(
            any(set(x["ldflags_assignments"][0]["visible_policy"]) - set(a["visible_policy"])
                for a in x["ldflags_assignments"][1:]) for x in records
        ),
        "exact_archived_linker_traces": samples,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "link-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    with (args.out / "historical-logs.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["package", "sha256", "commands", "flags", "ldflags_assignments"])
        for item in records:
            writer.writerow([item["package"], item["sha256"],
                             *(json.dumps(item[key], sort_keys=True) for key in ("commands", "flags", "ldflags_assignments"))])
    print(summary["historical_logs"], summary["commands"])


if __name__ == "__main__":
    main()
