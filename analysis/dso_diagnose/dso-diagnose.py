#!/usr/bin/env python3
"""Read captured GNU/LLD arguments and ELF metadata. Never link or load a target."""

import argparse
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shlex
import shutil
import subprocess

LINKERS = {"ld", "ld.bfd", "ld.lld", "ld.gold", "lld"}
AS_NEEDED = {"--as-needed": True, "--no-as-needed": False}
VALUE_OPTIONS = {
    "-o", "--output", "-L", "--library-path", "-m", "-T", "--script", "-z", "-Map",
    "--sysroot", "-rpath", "--rpath", "-rpath-link", "--rpath-link", "--soname", "-soname",
    "--dynamic-linker", "--version-script", "--exclude-libs", "--defsym", "--undefined",
    "-u", "--wrap", "--dependency-file", "--symbol-ordering-file", "--hash-style",
}
TOGGLES = {
    "--gc-sections": "--no-gc-sections", "--no-gc-sections": "--gc-sections",
    "-z,relro": "-z,norelro", "-z,norelro": "-z,relro",
    "-z,now": "-z,lazy", "-z,lazy": "-z,now",
}


def link_argv(log):
    content = log.read_text()
    if content.lstrip().startswith("["):
        argv = json.loads(content)
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
            raise ValueError("expected a JSON array of linker argv strings")
        if not is_linker(argv[0]):
            raise ValueError("JSON argv must start with an actual linker executable")
        return argv
    matches = []
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        head = re.match(r'^"([^"]+)"|^([^\s]+)', line)
        if head and is_linker(head.group(1) or head.group(2)):
            matches.append(shlex.split(line))
    if len(matches) != 1:
        raise ValueError("capture must contain exactly one actual linker command")
    return matches[0]


def is_linker(arg):
    name = re.sub(r"-\d+(?:\.\d+)*$", "", Path(arg).name)
    return name in LINKERS or any(name.endswith("-" + linker) for linker in LINKERS)


def expand_response(args, cwd, opened=()):
    for arg in args:
        if arg.startswith("@") and len(arg) > 1:
            path = (cwd / arg[1:]).resolve()
            if path in opened or len(opened) >= 16:
                raise ValueError(f"cyclic or deeply nested response file: {path}")
            yield from expand_response(shlex.split(path.read_text()), cwd, (*opened, path))
        else:
            yield arg


def linker_model(argv, default, expected):
    state = {"as_needed": default, "static": False}
    stack, options, libraries, events = [], [], [], []
    tokens = iter(enumerate(argv[1:], 1))
    for position, arg in tokens:
        if arg in AS_NEEDED:
            state["as_needed"] = AS_NEEDED[arg]
        elif arg == "--push-state":
            stack.append(state.copy())
        elif arg == "--pop-state":
            if not stack:
                raise ValueError("unbalanced --pop-state")
            state = stack.pop()
        elif arg in ("-static", "--static", "-Bstatic", "-dn", "-non_shared"):
            state["static"] = True
        elif arg in ("-Bdynamic", "-dy", "-call_shared"):
            state["static"] = False
        elif (arg in ("-l", "--library") or arg.startswith("--library=")
              or (arg.startswith("-l") and not arg.startswith(("-lto-", "-lazy", "-load")))):
            if arg in ("-l", "--library"):
                library = link_option_value(tokens, arg)
            else:
                library = arg.removeprefix("--library=") if arg.startswith("--library=") else arg[2:]
            kind = "archive" if library.startswith(":") and library.endswith(".a") else "search"
            libraries.append({"index": position, "input": library, "kind": kind,
                              **state})
        elif arg in VALUE_OPTIONS:
            value = link_option_value(tokens, arg)
            separator = "=" if arg == "--hash-style" else ","
            options.append(f"{arg}{separator}{value}")
        elif not arg.startswith("-") and re.search(r"\.so(?:\..+)?$|\.a$", arg):
            kind = "archive" if arg.endswith(".a") else "shared-path"
            libraries.append({"index": position, "input": arg, "kind": kind, **state})
        else:
            options.append(arg)
        if arg in AS_NEEDED or arg in ("--push-state", "--pop-state"):
            events.append({"index": position, "option": arg, **state})
    if stack:
        raise ValueError("unbalanced --push-state")
    flags = []
    for flag in expected:
        if flag in AS_NEEDED:
            scoped = [lib for lib in libraries if not lib["static"] and lib["kind"] != "archive"]
            counts = {label: sum(lib["as_needed"] is value for lib in scoped)
                      for value, label in ((True, "on"), (False, "off"), (None, "unknown"))}
            desired = "on" if AS_NEEDED[flag] else "off"
            status = "all-dso-inputs" if scoped and counts[desired] == len(scoped) else "per-input-review"
            flags.append({"expected": flag, "status": status, "dso_input_states": counts})
            continue
        inverse = TOGGLES.get(flag)
        hits = [o for o in options if o == flag or inverse is not None and o == inverse]
        flags.append({"expected": flag, "last": hits[-1] if hits else None,
                      "status": "missing" if not hits else "present" if hits[-1] == flag else "overridden"})
    return {"linker": argv[0], "policy_as_needed_default": default,
            "expected_flags": flags, "library_inputs": libraries, "as_needed_events": events}


def link_option_value(tokens, option):
    item = next(tokens, None)
    if item is None:
        raise ValueError(f"missing argument for {option}")
    return item[1]


@dataclass
class Elf:
    needed: list
    soname: str | None
    interpreter: str | None
    rpath: str | None
    runpath: str | None
    versions: set
    identity: tuple
    nodeflib: bool
    weak: set
    strong: set
    exports: set
    init: bool
    lookup: bool


class Root:
    def __init__(self, root, directories, read_cache, readelf, replacements):
        self.root = root.resolve()
        self.directories = directories
        self.readelf = readelf
        self.replacements = replacements
        self.cache = {}
        self.cache_status = "disabled"
        if read_cache:
            self.cache_status = "unavailable"
            cache = self.path("/etc/ld.so.cache")
            ldconfig = shutil.which("ldconfig")
            if ldconfig and cache and cache[1].is_file():
                result = subprocess.run(
                    [ldconfig, "-p", "-C", str(cache[1])], check=True, capture_output=True,
                    text=True, env={**os.environ, "LC_ALL": "C"},
                )
                self.cache_status = "read"
                for line in result.stdout.splitlines():
                    match = re.fullmatch(r"\s*(\S+) \(([^)]+)\) => (\S+)\s*", line)
                    if match and "hwcap" not in match[2]:
                        self.cache.setdefault(match[1], []).append(match[3])

    @lru_cache(maxsize=None)
    def path(self, name):
        if not name.startswith("/"):
            return None
        pending, parts, hops = deque(name.split("/")), [], 0
        while pending:
            part = pending.popleft()
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
                continue
            path = self.root.joinpath(*parts, part)
            if path.is_symlink():
                hops += 1
                if hops > 40:
                    return None
                target = os.readlink(path)
                if target.startswith("/"):
                    parts.clear()
                pending.extendleft(reversed(target.split("/")))
            else:
                parts.append(part)
        image_path = "/" + "/".join(parts)
        return image_path, self.root.joinpath(*parts)

    @lru_cache(maxsize=None)
    def elf(self, name, candidate):
        path = self.path(name)
        if not path:
            return None
        logical, file = path
        if candidate:
            file = self.replacements.get(logical, file)
        if not file.is_file():
            return None
        with file.open("rb") as f:
            if f.read(4) != b"\x7fELF":
                return None
        result = subprocess.run(
            [self.readelf, "-W", "-h", "-l", "-d", "-V", "--dyn-syms", str(file)],
            check=True, capture_output=True, text=True, errors="replace",
            env={**os.environ, "LC_ALL": "C"},
        ).stdout
        def values(tag):
            return re.findall(r"\(" + tag + r"\).*?\[(.*?)\]", result)
        def first(tag):
            return next(iter(values(tag)), None)
        weak, strong, exports = set(), set(), set()
        for line in result.splitlines():
            parts = line.split()
            if len(parts) < 8 or not parts[0].endswith(":") or not parts[0][:-1].isdigit():
                continue
            bind, visibility, index, symbol = parts[4:8]
            if bind not in ("WEAK", "GLOBAL", "UNIQUE") or visibility not in ("DEFAULT", "PROTECTED"):
                continue
            base, marker, version = symbol.partition("@")
            key = (base, version.lstrip("@"))
            if index == "UND":
                (weak if bind == "WEAK" else strong).add(key)
            else:
                exports.add(key)
                if not marker or version.startswith("@"):
                    exports.add((base, ""))
        identity = tuple(re.findall(r"^\s*(?:Class|Data|Machine):\s*(.*?)\s*$", result, re.M))
        return Elf(
            values("NEEDED"), first("SONAME"),
            next(iter(re.findall(r"Requesting program interpreter: (.*?)\]", result)), None),
            first("RPATH"), first("RUNPATH"), set(re.findall(r"\bFile: (\S+)", result)),
            identity, bool(re.search(r"\(FLAGS_1\).*\bNODEFLIB\b", result)),
            weak, strong, exports, bool(re.search(r"\((?:INIT|INIT_ARRAY|PREINIT_ARRAY)\)", result)),
            any(key[0] in {"dlopen", "dlmopen", "dlsym", "dlvsym"} for key in weak | strong),
        )

    def expand_paths(self, value, origin, identity):
        lib = "lib64" if "ELF64" in identity else "lib"
        for part in (value or "").replace(";", ":").split(":"):
            part = part.replace("${ORIGIN}", origin).replace("$ORIGIN", origin)
            part = part.replace("${LIB}", lib).replace("$LIB", lib)
            if part.startswith("/") and "$" not in part:
                yield part

    def closure(self, entry, edge=None, candidate=False):
        root = self.elf(entry, candidate)
        if not root:
            raise ValueError(f"missing ELF input {entry}")
        order, known, unresolved, pinned = [entry], {}, [], []
        if root.soname:
            known[root.soname] = entry
        queue = deque([(entry, ())])
        if root.interpreter:
            interp = self.path(root.interpreter)
            if interp and self.elf(interp[0], candidate):
                queue.append((interp[0], ()))
                order.append(interp[0])
                known[posixpath.basename(root.interpreter)] = interp[0]
            else:
                unresolved.append([entry, root.interpreter])
        while queue:
            path, inherited = queue.popleft()
            meta = self.elf(path, candidate)
            origin = posixpath.dirname(path)
            rpath = list(self.expand_paths(meta.rpath, origin, root.identity)) if meta.runpath is None else []
            runpath = list(self.expand_paths(meta.runpath, origin, root.identity))
            immediate = runpath if meta.runpath is not None else rpath + list(inherited)
            for name in meta.needed:
                if (path, name) == edge:
                    if name in meta.versions:
                        pinned.append([path, name])
                    continue
                target = known.get(name)
                if not target:
                    if "/" in name:
                        choices = list(self.expand_paths(name, origin, root.identity))
                    else:
                        choices = [posixpath.join(d, name) for d in immediate]
                        choices += [loc for loc in self.cache.get(name, ())
                                    if not meta.nodeflib or posixpath.dirname(loc) not in self.directories]
                        if not meta.nodeflib:
                            choices += [posixpath.join(d, name) for d in self.directories]
                    for choice in choices:
                        location = self.path(choice)
                        found = self.elf(location[0], candidate) if location else None
                        if found and found.identity == root.identity:
                            target = location[0]
                            known[name] = target
                            if found.soname:
                                known.setdefault(found.soname, target)
                            break
                if not target:
                    unresolved.append([path, name])
                elif target not in order:
                    order.append(target)
                    queue.append((target, tuple(dict.fromkeys([*rpath, *inherited]))))
        return order, unresolved, pinned


def provider_changes(root, before, after, candidate):
    def providers(scope, variant):
        result = {}
        for path in scope:
            for key in root.elf(path, variant).exports:
                result.setdefault(key, path)
        return result
    old, new = providers(before, False), providers(after, candidate)
    weak, strong = [], []
    for path in sorted(set(before) & set(after)):
        a, b = root.elf(path, False), root.elf(path, candidate)
        for tier, source, dest, rows in (
            ("weak", a.weak, b.weak, weak), ("strong", a.strong, b.strong, strong),
        ):
            for key in sorted(source & dest):
                if old.get(key) != new.get(key):
                    rows.append({"importer": path, "symbol": key[0], "version": key[1],
                                 "before": old.get(key), "after": new.get(key)})
    return weak, strong


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--link-argv", type=Path, help="JSON argv or one compiler -### log")
    parser.add_argument("--cwd", type=Path, default=Path.cwd(), help="link working directory for @files")
    parser.add_argument("--initial-as-needed", choices=("on", "off", "unknown"), default="unknown")
    parser.add_argument("--expect", action="append", default=[], help="expected flag, for example -z,relro")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--elf", help="absolute image path to the linker output or edge owner")
    parser.add_argument("--entry", action="append", default=[], help="repeatable closure root")
    parser.add_argument("--drop-needed", help="one hypothetical DT_NEEDED name in --elf")
    parser.add_argument("--candidate", type=Path, help="compare an existing replacement ELF at --elf")
    parser.add_argument("--library-dir", action="append")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--readelf", default="readelf")
    args = parser.parse_args()
    if args.drop_needed and args.candidate:
        parser.error("choose either a hypothetical edge drop or an existing candidate")
    if (args.drop_needed or args.candidate or args.entry) and not (args.root and args.elf):
        parser.error("ELF or closure comparisons need --root and --elf")
    if (args.root is None) != (args.elf is None):
        parser.error("use --root and --elf together")
    if not args.link_argv and not args.elf:
        parser.error("provide a linker command, an ELF, or both")
    if not args.link_argv and (args.expect or args.initial_as_needed != "unknown"):
        parser.error("link flag diagnostics need --link-argv")
    report = {}
    if args.link_argv:
        argv = list(expand_response(link_argv(args.link_argv), args.cwd))
        default = {"on": True, "off": False, "unknown": None}[args.initial_as_needed]
        report["link"] = linker_model(argv, default, args.expect)
    if args.elf:
        if args.candidate and not args.candidate.is_file():
            parser.error("candidate ELF file does not exist")
        dirs = tuple(args.library_dir or ("/lib", "/usr/lib", "/lib64", "/usr/lib64"))
        if any(not d.startswith("/") for d in dirs):
            parser.error("library directories must be absolute image paths")
        root = Root(args.root, dirs, not args.no_cache, args.readelf, {})
        source_path = root.path(args.elf)
        if not source_path or not (source := root.elf(source_path[0], False)):
            parser.error("cannot open source ELF inside root")
        owner = source_path[0]
        if args.candidate:
            root.replacements[owner] = args.candidate.resolve()
        if args.drop_needed and source.needed.count(args.drop_needed) != 1:
            parser.error("requested edge must appear exactly once in DT_NEEDED")
        candidate = root.elf(owner, True)
        if not candidate or candidate.identity != source.identity:
            parser.error("candidate ELF has a different architecture")
        comparison = "actual-elf" if args.candidate else "simulated-edge" if args.drop_needed else "baseline"
        candidate_needed = [n for n in candidate.needed if n != args.drop_needed]
        report["elf"] = {
            "path": owner, "comparison": comparison, "needed": source.needed,
            "candidate_needed": candidate_needed, "version_files": sorted(source.versions),
            "candidate_version_files": sorted(candidate.versions), "cache": root.cache_status,
        }
        report["closures"] = []
        for path in args.entry or [owner]:
            entry_path = root.path(path)
            if not entry_path:
                parser.error("entry paths must be absolute inside the root")
            entry = entry_path[0]
            before, missing, _ = root.closure(entry)
            if args.candidate or args.drop_needed:
                edge = (owner, args.drop_needed) if args.drop_needed else None
                after, missing_after, pinned = root.closure(entry, edge, bool(args.candidate))
                if args.candidate and owner in before:
                    pinned = [[owner, soname] for soname in source.needed
                              if soname not in candidate.needed and soname in candidate.versions]
            else:
                after, missing_after, pinned = before, missing, []
            lost = [p for p in before if p not in after]
            weak, strong = provider_changes(root, before, after, bool(args.candidate))
            report["closures"].append({
                "entry": entry, "owner_in_baseline": owner in before, "owner_in_candidate": owner in after,
                "baseline": before, "candidate": after, "removed_paths": lost,
                "added_paths": [p for p in after if p not in before],
                "unresolved_baseline": missing, "unresolved_candidate": missing_after,
                "dropped_version_anchors": pinned,
                "removed_initializers": [p for p in lost if root.elf(p, False).init],
                "remaining_dynamic_lookup": [p for p in after if root.elf(p, bool(args.candidate)).lookup],
                "weak_provider_changes": weak, "strong_provider_changes": strong,
            })
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, StopIteration, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"dso-diagnose: {exc}") from None
