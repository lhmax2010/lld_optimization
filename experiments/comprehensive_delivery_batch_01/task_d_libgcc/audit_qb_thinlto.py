#!/usr/bin/env python3
"""Strict ThinLTO QB evidence classifier; requests alone never prove a backend."""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "analysis"))
from elf_audit import parse_elf  # Existing Phase 1 ELF parser; import has no scan side effects.
from scan_archive import inspect as inspect_archive


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve(base, value):
    path = Path(value)
    return path if path.is_absolute() else base / path


def read(path):
    with gzip.open(path, "rt", errors="replace") if path.suffix == ".gz" else path.open(errors="replace") as f:
        return f.read()


def trace_commands(path):
    commands = []
    for line in read(path).splitlines():
        m = re.search(r'execve\("([^" ]+)", \[(.*?)\], ', line)
        if not m:
            continue
        executable = m.group(1)
        # strace uses quoted argv elements. Reading only quoted tokens keeps
        # this conservative when it truncates a long response file.
        argv = []
        for item in re.findall(r'"(?:\\.|[^"\\])*"', m.group(2)):
            try:
                argv.append(json.loads(item))
            except json.JSONDecodeError:
                pass
        commands.append((executable, argv))
    return commands


def effective_lto(args):
    switches = [x for x in args if x in ("-flto=thin", "-fno-lto")]
    return "THIN" if switches and switches[-1] == "-flto=thin" else "NATIVE_OR_DISABLED"


def failure_class(text):
    for line in text.splitlines():
        if not re.search(r"(?:error:|fatal error:|FAILED|out of memory|killed|No such file|undefined symbol)", line, re.I):
            continue
        lower = line.lower()
        kind = ("RESOURCE" if any(x in lower for x in ("out of memory", "oom", "killed"))
                else "LINKER" if any(x in lower for x in ("ld.lld", "ld.gold", "ld.bfd", "undefined symbol", "relocation"))
                else "DEPENDENCY" if any(x in lower for x in ("not found", "no such file", "dependency"))
                else "TEST" if any(x in lower for x in ("test", "assert")) else "COMPILER_OR_BUILD")
        return {"class": kind, "first_diagnostic": line[:500]}
    return {"class": "UNKNOWN", "first_diagnostic": None}


def build_log_requests(base, paths):
    """Reuse Phase 1 command-vs-config distinction, without promoting log text to execve."""
    counts = collections.Counter()
    for value in paths:
        for line in read(resolve(base, value)).splitlines():
            body = re.sub(r"^\[\s*\d+s\]\s*", "", line).lstrip("+ ")
            if "-flto=thin" not in body and "-fno-lto" not in body:
                continue
            command = bool(re.match(r"(?:[\w./+-]*/)?(?:clang(?:\+\+)?|gcc|g\+\+|armv7l-tizen-linux-gnueabi-clang(?:\+\+)?)\s", body))
            kind = ("compile_command" if command and re.search(r"(?:^|\s)-c\s", body)
                    else "link_command" if command and (" -o " in body or " -shared" in body)
                    else "configuration_or_other")
            counts[kind] += 1
    return dict(counts)


def elf_metadata(path):
    data = path.read_bytes()
    if not data.startswith(b"\x7fELF"):
        return {"status": "NOT_ELF"}
    row = parse_elf(data)
    dyn = subprocess.run(["readelf", "-W", "--dyn-syms", "--version-info", "-d", "-l", str(path)],
                         capture_output=True, text=True)
    names = set()
    for line in dyn.stdout.splitlines():
        m = re.match(r"\s*\d+:\s+[0-9a-fA-F]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", line)
        if m and m.group(4) != "UND" and m.group(2) in ("GLOBAL", "WEAK"):
            names.add((m.group(5), m.group(1), m.group(2), m.group(3)))
    soname = re.findall(r"\(SONAME\).*?\[([^\]]+)\]", dyn.stdout)
    needed = sorted(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dyn.stdout))
    versions = sorted(set(re.findall(r"(?:File|Name):\s+([^\s]+)", dyn.stdout)))
    stack = next((line.split()[-2] for line in dyn.stdout.splitlines() if "GNU_STACK" in line), None)
    return {"status": "OK" if dyn.returncode == 0 else "READELF_FAILED",
            "sha256": digest(path), "elf_class": row["elf_class"], "machine": row["machine"],
            "soname": soname, "needed": needed, "exports": sorted(names),
            "versions": versions, "wx": any((x["flags"] & 3) == 3 for x in row["loads"]),
            "textrel": any(tag == 22 for tag, _ in row["dynamic_tags"]),
            "gnu_stack_flags": stack,
            "relro_count": row["relro_count"], "text_bytes": row["text"]}


def runtime_dependency_changes(old, new):
    """Report compiler runtime ABI changes separately from generic ABI diffs."""
    runtime_names = {"libgcc_s.so.1", "libunwind.so.1", "libc++abi.so.1"}
    runtime_names |= {name for name in old["needed"] + new["needed"]
                      if name.startswith(("libclang_rt.", "libLLVMUnwind"))}
    before = set(old["needed"]) & runtime_names
    after = set(new["needed"]) & runtime_names
    compiler_versions = lambda row: {v for v in row["versions"]
                                     if v.startswith(("GCC_", "CXXABI_", "LIBUNWIND_"))}
    return {"added_needed": sorted(after - before),
            "removed_needed": sorted(before - after),
            "added_versions": sorted(compiler_versions(new) - compiler_versions(old)),
            "removed_versions": sorted(compiler_versions(old) - compiler_versions(new))}


def audit_case(base, case):
    name = case["name"]
    result = {"name": name, "status": "UNKNOWN", "toolchain_identity": "UNKNOWN",
              "compile_request": "UNKNOWN", "link_request": "UNKNOWN", "backend": "UNKNOWN",
              "archives": "UNKNOWN", "resources": "UNKNOWN", "abi": "UNKNOWN"}
    if case.get("rebuilt") is False:
        result["status"] = "NOT_REBUILT"
        return result
    if case.get("build_exit") not in (None, 0):
        result["status"] = "FAILED"
        log = resolve(base, case["failure_log"])
        result["failure"] = failure_class(read(log)) if log.is_file() else {"class": "UNKNOWN", "first_diagnostic": None}
        return result
    if case.get("build_logs"):
        logs = [resolve(base, x) for x in case["build_logs"]]
        result["missing_build_logs"] = [str(p) for p in logs if not p.is_file()]
        result["build_log_requests"] = build_log_requests(base, [str(p) for p in logs if p.is_file()])
    tool = case.get("lld_binary")
    if tool:
        path = resolve(base, tool)
        actual = digest(path) if path.is_file() else None
        result["toolchain_identity"] = ("PASS" if actual and actual == case.get("expected_lld_sha256")
                                         else "FAIL" if actual else "UNKNOWN")
        result["actual_lld_sha256"] = actual
    traces = [resolve(base, x) for x in case.get("traces", [])]
    result["missing_traces"] = [str(p) for p in traces if not p.is_file()]
    traces = [p for p in traces if p.is_file()]
    commands = [c for p in traces for c in trace_commands(p)]
    clang = [(exe, args) for exe, args in commands if re.search(r"(?:clang(?:-\d+)?|clang\+\+)$", exe)]
    compile_cmds = [args for _, args in clang if "-c" in args]
    link_cmds = [args for _, args in clang if "-shared" in args or ("-o" in args and "-c" not in args)]
    result["compile_command_count"] = len(compile_cmds)
    result["link_command_count"] = len(link_cmds)
    result["lld_execve_paths"] = sorted({exe for exe, _ in commands if re.search(r"(?:ld\.lld|/lld)$", exe)})
    expected_paths = set(case.get("expected_lld_execve_paths", []))
    result["actual_lld_execve"] = bool(expected_paths.intersection(result["lld_execve_paths"]))
    for label, groups in (("compile_request", compile_cmds), ("link_request", link_cmds)):
        if groups:
            result[label] = "THIN" if all(effective_lto(a) == "THIN" for a in groups) else "NATIVE_OR_DISABLED"
    explicit_fno = bool(compile_cmds) and all(effective_lto(a) == "NATIVE_OR_DISABLED" and
                                              "-fno-lto" in a for a in compile_cmds)
    spec_optout = False
    if case.get("optout_spec_file") and case.get("actual_spec_sha256"):
        spec = resolve(base, case["optout_spec_file"])
        spec_optout = (spec.is_file() and digest(spec) == case["actual_spec_sha256"] and
                       bool(re.search(r"^%(?:global|define)\s+_lto_disable\s+1\s*$", spec.read_text(), re.M)))
    result["optout_evidence"] = "COMMAND_FNO_LTO" if explicit_fno else "MATCHED_SPEC" if spec_optout else "NONE"
    samples = [resolve(base, x) for x in case.get("object_samples", [])]
    formats = []
    for p in samples:
        if p.is_file():
            b = p.read_bytes()[:4]
            formats.append("BITCODE" if b in (b"BC\xc0\xde", b"\xde\xc0\x17\x0b")
                           else "NATIVE_ELF" if b == b"\x7fELF" else "UNKNOWN")
    result["object_formats"] = formats
    index = [resolve(base, x) for x in case.get("index_files", [])]
    backend = [resolve(base, x) for x in case.get("backend_objects", [])]
    index_ok = bool(index) and all(p.is_file() and p.stat().st_size for p in index)
    backend_ok = bool(backend) and all(p.is_file() and p.read_bytes()[:4] == b"\x7fELF" for p in backend)
    if (result["toolchain_identity"] == "PASS" and result["actual_lld_execve"] and
            result["compile_request"] == result["link_request"] == "THIN" and
            "BITCODE" in formats and index_ok and backend_ok):
        result["backend"] = "CONFIRMED"
        result["status"] = "THIN_BACKEND_CONFIRMED"
    elif ((explicit_fno or spec_optout) and result["compile_request"] == "NATIVE_OR_DISABLED" and
          formats and all(x == "NATIVE_ELF" for x in formats)):
        result["status"] = "EXPLICIT_OPTOUT"
    elif (result["compile_request"] == "NATIVE_OR_DISABLED" and formats and
          all(x == "NATIVE_ELF" for x in formats)):
        result["status"] = "NATIVE_ONLY"
    elif result["compile_request"] == "THIN" or "BITCODE" in formats:
        result["status"] = "THIN_REQUEST_UNVERIFIED"
    archive_paths = [resolve(base, x) for x in case.get("delivered_archives", [])]
    if archive_paths:
        checks = [inspect_archive(p) if p.is_file() else {"path": str(p), "status": "MISSING"}
                  for p in archive_paths]
        result["archive_checks"] = checks
        result["archives"] = ("PASS" if all(x["status"] == "NATIVE_ELF" for x in checks)
                              else "FAIL" if any(x["status"] in ("BITCODE", "MIXED") for x in checks)
                              else "UNKNOWN")
    result["archive_violation"] = result["archives"] == "FAIL"
    if case.get("resource_json"):
        resource_path = resolve(base, case["resource_json"])
        if resource_path.is_file():
            resource = json.loads(resource_path.read_text())
            result["resource_source_sha256"] = digest(resource_path)
            if resource.get("wall_seconds") is not None and resource.get("peak_rss_kib") is not None:
                result["resources"] = "CGROUP_OR_TIME_PEAK_REPORTED"
                result["resource_values"] = {k: resource[k] for k in ("wall_seconds", "peak_rss_kib")}
            elif resource.get("elapsed_seconds") is not None and resource.get("peak_process_tree_rss_sum_bytes") is not None:
                result["resources"] = "PROCESS_TREE_SUM_UPPER_BOUND"
                result["resource_values"] = {"wall_seconds": resource["elapsed_seconds"],
                                             "peak_process_tree_rss_sum_bytes": resource["peak_process_tree_rss_sum_bytes"],
                                             "note": resource.get("rss_note", "Not a cgroup peak")}
            else:
                result["resources"] = "PARTIAL"
                result["resource_values"] = resource
    pair = case.get("elf_pair")
    if pair:
        before, after = resolve(base, pair["baseline"]), resolve(base, pair["candidate"])
        if before.is_file() and after.is_file():
            old, new = elf_metadata(before), elf_metadata(after)
            keys = ("elf_class", "machine", "soname", "needed", "exports", "versions", "wx", "textrel", "gnu_stack_flags", "relro_count")
            changes = {k: {"baseline": old[k], "candidate": new[k]} for k in keys if old.get(k) != new.get(k)}
            result["abi"] = "PASS_STATIC" if old["status"] == new["status"] == "OK" and not changes else "FAIL_OR_UNKNOWN"
            result["abi_changes"] = changes
            result["runtime_dependency_changes"] = runtime_dependency_changes(old, new)
            result["runtime_dependency_status"] = (
                "CHANGED_REVIEW_REQUIRED" if any(result["runtime_dependency_changes"].values()) else "UNCHANGED")
            result["elf_pair_sha256"] = {"baseline": old.get("sha256"), "candidate": new.get("sha256")}
    result["promotion_gate"] = ("BLOCKED" if result["archive_violation"] or result["abi"] == "FAIL_OR_UNKNOWN" or
                                result["toolchain_identity"] == "FAIL" else "NOT_TESTED")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    cases = [audit_case(args.manifest.parent, case) for case in manifest["cases"]]
    names = {x["name"] for x in cases}
    for name in manifest.get("expected_packages", []):
        if name not in names:
            cases.append({"name": name, "status": "UNKNOWN", "reason": "Expected package has no evidence record"})
    summary = {"status_counts": dict(collections.Counter(x["status"] for x in cases)),
               "expected_packages": len(manifest.get("expected_packages", [])),
               "backend_confirmed": sum(x.get("backend") == "CONFIRMED" for x in cases),
               "archive_violations": sum(x.get("archive_violation", False) for x in cases),
               "unknown_or_missing": sum(x["status"] == "UNKNOWN" for x in cases)}
    args.output.write_text(json.dumps({"scope": manifest.get("scope"), "summary": summary, "cases": cases}, indent=2) + "\n")
    print(json.dumps({x["name"]: x["status"] for x in cases}, indent=2))


if __name__ == "__main__":
    main()
