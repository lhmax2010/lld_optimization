"""Scoped host checks for kernel images. Never invokes a linker or publishes RPMs."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import re
import shlex
import sys
from tempfile import TemporaryDirectory


TARGET_TYPES = {"vmlinux": 2, "module": 1, "object": 1}
STRATEGIES = {"FTRACE_DERIVED_GOOGLE": "google", "KERNEL_TEMPORAL": "llvm-bp"}


def attach(common):
    sys.path[:0] = [str(common / "workflow/generic"), str(common / "workflow/vendor/validator")]


def symbols(path, kind, names, build_id, debug_path=None):
    from elf import ELF
    from provenance import descriptor, need

    need(names and len(set(names)) == len(names), "expected distinct requested symbol names")
    with ExitStack() as stack:
        image = ELF(path)
        stack.callback(image.data.close)
        need((image.machine, image.is_64, image.endian, image.type) ==
             (40, False, "<", TARGET_TYPES[kind]), "wrong ARM ELF type")
        flags, = image.unpack("I", 36)
        need(flags & 0xff000000 == 0x05000000 and not flags & 0x400, "wrong ARM EABI")
        need((kind == "object" and build_id is None) or
             (isinstance(build_id, str) and build_id and image.build_id == build_id),
             "ELF Build ID does not match target")
        table = image
        evidence = {"target_type": kind, "elf": descriptor(path), "build_id": image.build_id,
                    "e_flags": flags, "debug_match": []}
        if debug_path:
            need(kind != "object", "use the unstripped input object for ET_REL provenance")
            table = ELF(debug_path)
            stack.callback(table.data.close)
            evidence.update(debug=descriptor(debug_path), debug_match=image.verify_debug(table))
        rows = table.symbols(wanted=set(names))
        need(rows is not None, "full symbol table or matching debuginfo required")
        locations = {}
        for name in names:
            matching = [sym for sym in rows if sym.name == name and sym.type == 2 and sym.section > 0]
            need(len(matching) == 1 and matching[0].size > 0, f"missing or ambiguous sized STT_FUNC: {name}")
            sym, = matching
            need(sym.section < len(image.sections), f"missing linked section for {name}")
            section = table.sections[sym.section]
            actual = image.sections[sym.section]
            start = table.code_address(sym)
            offset = start if image.type == 1 else start - actual.address
            need(actual.name == section.name and actual.flags & 6 == 6 and actual.kind == 1
                 and 0 <= offset < offset + sym.size <= actual.size, f"inconsistent executable range: {name}")
            if image.type == 1:
                need(actual.address == 0, "unexpected nonzero ET_REL section address")
            locations[name] = {"section_index": sym.section, "section": actual.name, "offset": offset,
                               "address": start if image.type == 2 else None, "size": sym.size,
                               "arm_state": "THUMB" if sym.value & 1 else "ARM", "binding": sym.binding}
        return {**evidence, "symbols": locations, "scope": "ELF_SYMBOL_COORDINATES"}


def check_tu(root, object_file, source, command_file, guest_root):
    from provenance import descriptor, need

    rel_obj, rel_src = (path.relative_to(root) for path in (object_file, source))
    expected_obj, expected_src = str(guest_root / rel_obj), str(guest_root / rel_src)
    keys = {"savedcmd_" + expected_obj, "source_" + expected_obj}
    rows = {}
    for line in command_file.read_text().splitlines():
        key, separator, value = line.partition(" := ")
        if separator and key in keys:
            need(key not in rows, "ambiguous Kbuild command evidence")
            rows[key] = value
    need(rows.get("source_" + expected_obj) == expected_src, "Kbuild source/object TU binding differs")
    argv = shlex.split(rows.get("savedcmd_" + expected_obj, ""))
    need(argv.count("-o") == 1 and argv[argv.index("-o") + 1:][:1] == [expected_obj]
         and argv.count("-c") == 1 and argv.count(expected_src) == 1,
         "recorded compile argv does not bind the TU")
    return {"source": descriptor(source), "object": descriptor(object_file),
            "command": descriptor(command_file), "logical_tu": rel_src.as_posix(),
            "guest_source": expected_src, "guest_object": expected_obj, "argv": argv}


def validate_placement(coordinates, inputs, mapping, order):
    """Prove ordered coordinates from a locked vmlinux Map and ET_REL receipts."""
    from layout import parse_map
    from provenance import need

    need(coordinates["target_type"] == "vmlinux" and len(order) == len(set(order))
         and set(order) == coordinates["symbols"].keys() == inputs.keys(), "target or whitelist differs")
    rows = parse_map(mapping)
    placements = {}
    for name in order:
        final, source = coordinates["symbols"][name], inputs[name]
        code = source["location"]
        need(code["section"] == ".text." + name and code["offset"] == 0
             and final["section"] == ".text" and code["size"] == final["size"]
             and code["arm_state"] == final["arm_state"], f"not a single ordinary function section: {name}")
        matching = [entry for entry in rows.values() if entry.input == source["map_label"]]
        need(len(matching) == 1, f"no unique input row for {name}")
        row, = matching
        map_symbol = [(label, addr) for label, addr, _ in row.symbols if label == name]
        need(row.input.endswith(":(" + code["section"] + ")") and row.output == ".text"
             and row.size == code["size"] and row.address == final["address"]
             and map_symbol == [(name, final["address"])], f"Map and ELF disagree: {name}")
        placements[name] = {"address": row.address, "map_row": row.row, "output_row": row.output_row}
    need(len({row["output_row"] for row in placements.values()}) == 1, "functions occupy distinct output descriptions")
    addresses = [placements[name]["address"] for name in order]
    need(all(x < y for x, y in zip(addresses, addresses[1:])), "requested order not placed")
    return {"scope": "ELF_MAP_PLACEMENT_ONLY", "placements": placements,
            "isd_membership": "REQUIRES_LINKER_SCRIPT_EVIDENCE",
            "kernel_release_admission": "NOT_ESTABLISHED"}


def admitted_profile(root, data, tool, temporary, target_build_id):
    from provenance import artifact, command, digest, need, read, sha
    from temporal import traces_from_show

    semantic_type = data["semantic_type"]
    need(semantic_type in STRATEGIES and data["build_id"] == target_build_id and target_build_id,
         "unsupported profile semantics or training Build ID mismatch")
    runs, boot_observations, observation_shas, profiles, traces = data["runs"], set(), set(), [], []
    need(bool(runs), "no independent captures")
    for run in runs:
        identity = (run["boot_id"], run["observation_id"])
        need(all(isinstance(v, str) and v for v in identity) and identity not in boot_observations,
             "duplicate or incomplete kernel observation")
        boot_observations.add(identity)
        capture, raw = (artifact(root, run[key]).resolve(strict=True) for key in ("capture", "raw"))
        capture_sha = sha(capture)
        need(not capture.samefile(raw) and not any(raw.samefile(path) for path in profiles)
             and capture_sha not in observation_shas, "duplicate raw artifact or capture receipt")
        observation_shas.add(capture_sha)
        profiles.append(raw)
        if semantic_type == "FTRACE_DERIVED_GOOGLE":
            need(type(run["lost"]) is int and type(run["unresolved"]) is int
                 and run["lost"] == run["unresolved"] == 0, "incomplete ftrace input")
            sequence = run["identities"]
            need(sequence and all(isinstance(name, str) and name for name in sequence)
                 and len(sequence) == len(set(sequence)), "expected unique first-observed identities")
            traces.append((1, sequence))
        else:
            need(raw.suffix == ".profraw", "Kernel Temporal requires raw LLVM profile")
            if not traces:
                need(isinstance(tool, Path) and tool.is_absolute() and tool.is_file(),
                     "kernel profile requires a pinned llvm-profdata path")
                version = command([tool, "--version"]).stdout
                need(re.search(r"\bLLVM version 22\.1\.8\b", version), "wrong llvm-profdata version")
            ids, observed = traces_from_show(command(
                [tool, "show", "--binary-ids", "--temporal-profile-traces", raw]).stdout)
            need(ids == [target_build_id] and len(observed) == 1, "invalid LLVM kernel trace")
            traces.extend(observed)
        weight, sequence = traces[-1]
        expected = {"schema": "kernel-observation-v1", "semantic_type": semantic_type,
                    "training_build_id": target_build_id, "boot_id": identity[0],
                    "observation_id": identity[1], "raw_sha256": run["raw"]["sha256"],
                    "trace_sequence_sha256": digest(sequence), "weight": weight}
        if semantic_type == "FTRACE_DERIVED_GOOGLE":
            expected.update(lost=run["lost"], unresolved=run["unresolved"])
        need(read(capture) == expected, "capture receipt does not bind the requested kernel trace")
    if semantic_type == "FTRACE_DERIVED_GOOGLE":
        return None, traces
    merged = temporary / "merged.profdata"
    command([tool, "merge", "--num-threads=1",
             f"--temporal-profile-trace-reservoir-size={len(traces)}",
             f"--temporal-profile-max-trace-length={max(len(names) for _, names in traces)}",
             *profiles, "-o", merged])
    need(traces_from_show(command([tool, "show", "--binary-ids", "--temporal-profile-traces", merged]).stdout)
         == ([target_build_id], traces), "merge changed observed kernel traces")
    return merged, traces


def diagnostic_order(root, profile, target_build_id, tool, output):
    from provenance import artifact, descriptor, need, sha, write
    from temporal import generate

    need(not output.exists() and not output.is_symlink(), "use a new diagnostic output directory")
    locked_files = {(i, key): artifact(root, run[key]) for i, run in enumerate(profile["runs"])
                    for key in ("raw", "capture")}
    tool_hash = sha(tool) if profile["semantic_type"] == "KERNEL_TEMPORAL" else None
    with TemporaryDirectory(prefix=".kernel-gen-", dir=output.parent) as folder:
        stage = Path(folder) / "stage"
        stage.mkdir()
        merged, traces = admitted_profile(root, profile, tool, stage, target_build_id)
        native = stage / "native.order"
        strategy = STRATEGIES[profile["semantic_type"]]
        ordered, info = generate(tool, merged, traces, strategy, native, seed=41)
        repeated, _ = generate(tool, merged, traces, strategy, stage / "repeat.order", seed=79)
        need(ordered == repeated and sha(native) == sha(stage / "repeat.order"), "unstable fixed-input order")
        inputs = [descriptor(artifact(root, profile["runs"][i][key])) for i, key in locked_files]
        need(tool_hash is None or sha(tool) == tool_hash, "llvm-profdata changed during generation")
        write(stage / "DIAGNOSTIC.json", {"scope": "GENERATOR_OUTPUT_ONLY", "strategy": info,
              "training_build_id": target_build_id, "inputs": inputs, "native_order_sha256": sha(native),
              "capture_provenance": "EXTERNAL_DECLARED", "kernel_release_admission": "NOT_ESTABLISHED"})
        # Rename to the new path only; a nonempty concurrent output is never replaced.
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--common", type=Path, required=True)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--debug", type=Path)
    parser.add_argument("--kind", required=True, choices=TARGET_TYPES)
    parser.add_argument("--build-id")
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()
    attach(args.common.resolve(strict=True))
    print(json.dumps(symbols(args.elf, args.kind, args.names, args.build_id, args.debug), indent=2))


if __name__ == "__main__":
    main()
