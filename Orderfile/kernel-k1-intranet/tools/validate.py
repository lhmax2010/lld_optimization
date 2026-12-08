"""Fail-closed structural checks for the K1 GBS evidence."""
from contextlib import contextmanager
from pathlib import Path
import re
import shlex
import sys
from types import ModuleType

from handoff import PACKAGE, admit_common, need, read, sha
from kernel_adapter import symbols, validate_placement

BCD = ("_bcd2bin", "_bin2bcd")
MOD = ("k1_left", "k1_right")
ORDER = {"AB": BCD, "BA": BCD[::-1]}
METADATA = {"version-timestamp.o", ".vmlinux.export.o"}
THUNK = re.compile(r"^__(?:ARM|Thumb|Thumb2|AArch64).*Thunk")
MISSING_SYMBOL = re.compile(r"(?:symbol ordering file.*(?:no such symbol|not found|missing)|"
                            r"(?:warning|error):[^\n]*(?:no such symbol|symbol.ordering|undefined symbol))", re.I)


def arm_elf(path, kind):
    from elf import ELF
    image = ELF(path)
    try:
        flags, = image.unpack("I", 36)
        need((image.machine, image.is_64, image.endian, image.type) == (40, False, "<", kind)
             and flags & 0xff000000 == 0x05000000 and not flags & 0x400, "ARM EABI or ELF type differs")
        return image
    except BaseException:
        image.data.close()
        raise


def prel31(raw, place):
    value = raw & 0x7fffffff
    return (place + value - (0x80000000 if value & 0x40000000 else 0)) & 0xffffffff


def ehabi(image, names):
    index = [s for s in image.sections if s.kind == 0x70000001 and s.size]
    need(len(index) == 1 and index[0].size % 8 == 0, "expected a nonempty ARM EHABI index")
    table, = index
    extab = [s for s in image.sections if s.name in (".ARM.unwind_tab", ".ARM.extab")]
    rows = []
    for delta in range(0, table.size, 8):
        address = table.address + delta
        start, word = image.unpack("II", table.offset + delta)
        function = prel31(start, address) & ~1
        if word == 1:
            kind = "CANTUNWIND"
        elif word & 0x80000000:
            kind = "COMPACT"
        else:
            target = prel31(word, address + 4)
            need(any(s.address <= target < s.address + s.size for s in extab), "EHABI pointer outside extab")
            kind = "EXTAB"
        rows.append((function, kind))
    need(all(left[0] < right[0] for left, right in zip(rows, rows[1:])), "EHABI ranges are not strictly ordered")
    result = {}
    for name, location in names.items():
        start = location["address"]
        matches = [(lo, hi, kind) for (lo, kind), (hi, _) in zip(rows, rows[1:])
                   if lo <= start and start + location["size"] <= hi]
        need(len(matches) == 1, "EHABI index does not cover exact BCD function range")
        result[name] = {"row_start": matches[0][0], "row_end": matches[0][1], "descriptor": matches[0][2]}
    return {"entries": len(rows), "bcd": result, "functional_unwind": "NOT_MEASURED"}


def system_map(file):
    rows = []
    for line in file.read_text().splitlines():
        address, kind, name = line.split(maxsplit=2)
        rows.append((int(address, 16), kind, name))
    need(rows and all(a[0] <= b[0] for a, b in zip(rows, rows[1:])), "System.map not address sorted")
    return rows


def inspect_links(directory, arm):
    order = directory / "requested.order"
    expected = ORDER.get(arm)
    if expected:
        pinned = PACKAGE / "fixtures" / ("K-" + arm + ".order")
        need(sha(order) == sha(pinned) and tuple(order.read_text().splitlines()) == expected, "wrong requested order")
    else:
        need(not order.exists(), "baseline carries an Orderfile")
    links = {}
    final = directory / "links"
    need(not MISSING_SYMBOL.search((directory / "kbuild.log").read_text()), "missing or unresolved linker symbol")
    for path in sorted(final.glob("link-*.json")):
        row = read(path)
        metadata = final / "generated" / path.name.removeprefix("link-").removesuffix(".json")
        for name, digest in row["generated"].items():
            captured = (metadata / name).resolve(strict=True)
            need(captured.is_relative_to(metadata.resolve()) and sha(captured) == digest,
                 "address-dependent input digest differs")
        argv = row["argv"]
        key = argv[argv.index("-o") + 1]
        need(path.name == "link-" + key + ".json", "mismatched ld evidence")
        need((final / (key + ".map")).is_file(), "missing Map for normal Kbuild link")
        ordering = [arg for arg in argv if arg.startswith("--symbol-ordering-file")]
        need(len(ordering) == int(bool(expected)), "Orderfile not present in expected link stage")
        if ordering:
            need(ordering[0].startswith("--symbol-ordering-file=") and ordering[0].endswith(
                 "/" + arm + "/requested.order") and row["order_sha256"] == sha(order),
                 "wrong Orderfile argv or digest")
        else:
            need(row["order_sha256"] is None, "baseline reports Orderfile digest")
        need("--gc-sections" not in argv and not any(x.startswith("--icf=all") or x.startswith("--icf=safe")
             for x in argv), "unexpected GC/ICF")
        need(any(k.endswith("version-timestamp.o") for k in row["generated"]), "missing address-sensitive metadata")
        need(any(Path(k).name.startswith(".tmp_") and "kallsyms" in k for k in row["generated"]),
             "missing actual kallsyms input")
        links[key] = row
    need({".tmp_vmlinux1", ".tmp_vmlinux2", "vmlinux"} <= links.keys() <=
         {".tmp_vmlinux1", ".tmp_vmlinux2", ".tmp_vmlinux3", "vmlinux"}, "unexpected/missing Kbuild passes")
    need(len({r["script_sha256"] for r in links.values()}) == 1 and
         links["vmlinux"]["script_sha256"] == sha(directory / "vmlinux.lds"),
         "actual link scripts differ")
    return links


def inspect_kernel(root, arm):
    from layout import parse_map
    directory = root / arm
    links = inspect_links(directory, arm)
    final = directory / "vmlinux"
    image = arm_elf(final, 2)
    try:
        coords = symbols(final, "vmlinux", BCD, image.build_id)
        reloc = symbols(directory / "bcd.o", "object", BCD, None)
        objects = links["vmlinux"]["compiled"]
        entries = [entry for row in objects.values() for entry in row.get("members", [])
                   if entry["member"] == "lib/bcd.o"]
        need(len(entries) == 1 and entries[0]["sha256"] == sha(directory / "bcd.o") and
             entries[0]["cmd_sha256"] == sha(directory / ".bcd.o.cmd"), "final closure does not bind BCD ET_REL")
        source = (directory / ".bcd.o.cmd").read_text()
        need(bool(re.search(r"^source_lib/bcd\.o := \S*lib/bcd\.c$", source, re.M)) and
             ("-ffunction-sections" in source) == (arm != "A0"), "BCD TU/compile flags mismatch")
        mapping = (directory / "links/vmlinux.map").read_text()
        rows = parse_map(mapping)
        lds = (directory / "vmlinux.lds").read_text()
        paired_selector = r"\*\s*\(\s*\.text\._bcd2bin\s+\.text\._bin2bcd\s*\)"
        need(len(re.findall(paired_selector, lds)) == int(arm != "A0"), "generated linker script ISD differs")
        placements = {}
        for name in BCD:
            final_symbol, obj = coords["symbols"][name], reloc["symbols"][name]
            section = ".text" if arm == "A0" else ".text." + name
            need(obj["section"] == section, "unexpected BCD input section")
            matches = [row for row in rows.values() if row.input.endswith(
                ("lib/bcd.o):(" + section + ")", "lib/bcd.o:(" + section + ")"))]
            need(len(matches) == 1, "BCD Map input is absent or ambiguous")
            row, = matches
            need(row.output == ".text" and row.address + obj["offset"] == final_symbol["address"] and
                 obj["size"] == final_symbol["size"] and obj["arm_state"] == final_symbol["arm_state"] and
                 [(n, x) for n, x, _ in row.symbols if n == name] == [(name, final_symbol["address"])],
                 "ELF, Map and actual BCD ET_REL differ")
            placements[name] = {"location": obj, "map_label": row.input}
        ordered = sorted(BCD, key=lambda n: coords["symbols"][n]["address"])
        if arm != "A0":
            check = validate_placement(coords, placements, mapping, ORDER.get(arm, ordered))
            check["isd_membership"] = "VERIFIED_EXPLICIT_PAIRED_INPUT_DESCRIPTION"
        else:
            check = {"scope": "SAME_COMPILED_TEXT_INPUT", "isd_membership": "NOT_APPLICABLE"}
        sysmap = system_map(directory / "System.map")
        targets = {name: [addr for addr, _, n in sysmap if n == name] for name in BCD}
        need(all(targets[n] == [coords["symbols"][n]["address"]] for n in BCD), "System.map/ELF differ")
        anchors = {"_text", "_stext", "_etext", "__init_begin", "__init_end",
                   "__initcall_start", "__initcall_end", "__start_unwind_idx", "__stop_unwind_idx",
                   "kallsyms_addresses", "kallsyms_offsets", "kallsyms_num_syms", "kallsyms_names"}
        anchor_rows = [(n, addr) for addr, _, n in sysmap if n in anchors]
        need(set(n for n, _ in anchor_rows) >= anchors - {"kallsyms_addresses", "kallsyms_offsets"} and
             any(n in ("kallsyms_addresses", "kallsyms_offsets") for n, _ in anchor_rows), "missing special symbol")
        init = [n for _, _, n in sysmap if n.startswith("__initcall") and n not in ("__initcall_start", "__initcall_end")]
        need(init, "no initcall identities")
        protected = {s.name: {"kind": s.kind, "flags": s.flags, "address": s.address, "bytes": s.size}
                     for s in image.sections if s.name.startswith((".head", ".init", ".exit", ".vector",
                                                                  ".stubs", ".ARM", "__ex_table"))}
        need({".head.text", ".init.text", "__ex_table", ".vectors", ".ARM.unwind_idx"} <= protected.keys(),
             "protected section missing")
        thunks = [{"name": f.name, "address": image.code_address(f), "size": f.size}
                  for f in image.symbols() if f.type == 2 and THUNK.match(f.name)]
        details = {"order": ordered, "adapter": check, "links": links, "symbols": coords["symbols"],
                   "sysmap_special_symbols": anchor_rows, "initcalls": init,
                   "protected": protected, "ehabi": ehabi(image, coords["symbols"]), "thunks": thunks,
                   "bytes": {name: (directory / name).stat().st_size for name in ("vmlinux", "Image", "zImage")}}
        return details
    finally:
        image.data.close()


def normal_link(argv):
    return [value for value in argv if not value.startswith("--symbol-ordering-file=")]


def compare_matrix(data):
    first = data["A1"]
    canonical = first["links"]["vmlinux"]
    for arm in ("AB", "BA"):
        current = data[arm]
        latest = current["links"]["vmlinux"]
        need(latest["cwd"] == canonical["cwd"] and latest["compiled"] == canonical["compiled"] and
             latest["script_sha256"] == canonical["script_sha256"], "A1/AB/BA compiled closure or ISD changed")
        for key in first["links"].keys() & current["links"].keys():
            reference, trial = first["links"][key], current["links"][key]
            # Paths of generated kallsyms objects can differ when Kbuild needs an extra pass.
            def stable(row):
                return [arg for arg in normal_link(row["argv"]) if
                        not (Path(arg).name.startswith(".tmp_") and "kallsyms" in arg)]
            need(stable(reference) == stable(trial), f"non-layout linker argument changed in {key}")
        need(first["initcalls"] == current["initcalls"], "initcall order changed")
        need({k: (v["kind"], v["flags"]) for k, v in first["protected"].items()} ==
             {k: (v["kind"], v["flags"]) for k, v in current["protected"].items()}, "special section type/flags changed")


def actual_tu(root, name):
    file = root / ("." + name + ".o.cmd")
    meta = [part.split(" := ", 1) for part in file.read_text().splitlines() if " := " in part]
    cmd = [(key, shlex.split(value)) for key, value in meta if key.startswith("savedcmd_") and key.endswith("/" + name + ".o")]
    src = [value for key, value in meta if key.startswith("source_") and key.endswith("/" + name + ".o")]
    need(len(cmd) == len(src) == 1 and src[0].endswith("/" + name + ".c"), "missing precise module TU")
    need(src[0] in cmd[0][1] and "-c" in cmd[0][1] and "-o" in cmd[0][1] and
         cmd[0][1][cmd[0][1].index("-o") + 1] == cmd[0][0].removeprefix("savedcmd_"), "compile argv/TU mismatch")
    return cmd[0][1]


def inspect_module(root):
    results, closures, commands = {}, {}, {}
    for mode in ("unordered", "AB", "BA"):
        lane = root / mode
        for unit in ("left", "right"):
            actual_tu(lane, unit)
            proof = symbols(lane / (unit + ".o"), "object", ("k1_local", "k1_" + unit), None)
            need(proof["symbols"]["k1_local"]["binding"] == 0, "duplicate module-local identity not bound to its TU")
        closure = ("left.o", "right.o", "orderfile_k1.o", "orderfile_k1.mod.o")
        if (lane / ".module-common.o").is_file():
            closure += (".module-common.o",)
        closures[mode] = {name: sha(lane / name) for name in closure}
        text = (lane / ".orderfile_k1.ko.cmd").read_text().strip()
        params = shlex.split(text.split(" := ", 1)[1])
        inputs = {Path(value).name for value in params[params.index("-o") + 2:]}
        need(inputs == set(closure) - {"left.o", "right.o"}, "module final ld inputs do not match archived closure")
        need("-r" in params and Path(params[0]).name == "ld.lld" and
             any(t.startswith("-Map=") and t.endswith("/" + mode + "/module.map") for t in params), "missing ld -r Map argv")
        selected = [p for p in params if p.startswith("--symbol-ordering-file=")]
        need(len(selected) == int(mode != "unordered"), "wrong module orderfile switch")
        if selected:
            need(sha(lane / "requested.order") == sha(PACKAGE / "fixtures" / ("module-" + mode + ".order"))
                 and selected[0].endswith("/" + mode + "/requested.order"), "wrong module orderfile")
        need(not MISSING_SYMBOL.search((lane / "kbuild.log").read_text()), "module unresolved linker symbol")
        partial = shlex.split((lane / ".orderfile_k1.o.cmd").read_text().split(" := ", 1)[1])
        need("-r" in partial and not any("symbol-ordering-file" in arg for arg in partial),
             "module intermediate link was not held constant")
        commands[mode] = [s for s in normal_link(params) if not s.startswith("-Map=")]
        from layout import parse_map
        rows = parse_map((lane / "module.map").read_text())
        path = lane / "orderfile_k1.ko"
        proof = symbols(path, "object", MOD, None)
        image = arm_elf(path, 1)
        try:
            need(all(any(r.output == loc["section"] and
                         [(n, x) for n, x, _ in r.symbols if n == name] == [(name, loc["offset"])]
                         for r in rows.values()) for name, loc in proof["symbols"].items()),
                 "module Map and final ET_REL symbol differ")
            exidx = [s.name for s in image.sections if s.kind == 0x70000001 and s.size]
            need(exidx, "no module EHABI table")
            results[mode] = {"symbols": proof["symbols"], "exidx": exidx, "elf_sha256": sha(path),
                             "build_id": image.build_id, "link_argv": params, "inputs": closures[mode]}
        finally:
            image.data.close()
    need(closures["unordered"] == closures["AB"] == closures["BA"] and
         commands["unordered"] == commands["AB"] == commands["BA"], "module controls changed non-order inputs")
    need(len({r["elf_sha256"] for r in results.values()}) == 1, "LLD -r produced different final ELF bytes")
    return {"details": results, "public": {"scope": "MODULE_LD_R", "same_binary": True,
                                           "runtime_validation": "NOT_EXECUTED", "arms": 3}}


def inspect_temporal(root):
    results = {}
    for mode in ("control", "temporal"):
        lane = root / mode
        flags = actual_tu(lane, "right")
        instrumented = mode == "temporal"
        need(all((flag in flags) == instrumented for flag in ("-fprofile-generate", "-ftemporal-profile")),
             "Kbuild compiling options do not match temporal probe")
        image = arm_elf(lane / "right.o", 1)
        try:
            profiles = {s.name: s.size for s in image.sections if s.name.startswith("__llvm_prf")}
            undefined = sorted({s.name for s in image.symbols() if s.section == 0 and s.name})
            need(bool(profiles) == instrumented and (not instrumented or all(
                any(name.startswith(key) for name in profiles) for key in ("__llvm_prf_data", "__llvm_prf_cnts"))),
                "unexpected actual Temporal profile sections")
            ir = (lane / "right.ll").read_text()
            asm = (lane / "right.s").read_text()
            need(bool(re.search(r"__llvm_profile_set_timestamp|llvm\.instrprof\.timestamp", ir)) == instrumented and
                 ("__llvm_profile_set_timestamp" in asm) == instrumented and
                 ("__llvm_profile_set_timestamp" in undefined) == instrumented,
                 "timestamp ABI evidence missing in IR, assembly or ET_REL")
            relocs = [line.strip() for line in (lane / "readelf.txt").read_text().splitlines()
                      if "R_ARM_" in line and "__llvm_profile_set_timestamp" in line]
            need(bool(relocs) == instrumented, "missing ET_REL timestamp relocations")
            results[mode] = {"profile_sections": profiles, "undefined_symbols": undefined,
                             "timestamp_relocations": relocs,
                             "atomic_ir_count": len(re.findall(r"\batomicrmw\b|\bcmpxchg\b", ir)),
                             "counter_ir": [line.strip() for line in ir.splitlines()
                                            if re.search(r"__profc|llvm\.instrprof", line)],
                             "compile_argv": flags, "elf_sha256": sha(lane / "right.o")}
        finally:
            image.data.close()
    return {"details": results, "public": {"scope": "KERNEL_TEMPORAL_COMPILE_ABI",
                                            "runtime": "NOT_LINKED", "profraw": "NOT_COLLECTED"}}


@contextmanager
def common_modules(dependency):
    # Execute exactly the admitted source bytes. Imports from an adjacent directory
    # or stale bytecode cannot replace the three locked Common modules.
    modules = {Path(name).stem: (name, source) for name, source in dependency.sources.items()}
    previous = {name: sys.modules.get(name) for name in modules}
    try:
        for name, (relative, source) in modules.items():
            module = ModuleType(name)
            module.__file__ = str(dependency.source_root / relative)
            sys.modules[name] = module
            exec(compile(source, module.__file__, "exec"), module.__dict__)
        yield
    finally:
        for name, original in previous.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


def validate(mode, root: Path, common):
    checked = admit_common(common.checkout, common.mode)
    with common_modules(checked):
        result = inspect(mode, root)
    return {**result, "common_dependency": checked.receipt}


def inspect(mode, root: Path):
    if mode == "module":
        return inspect_module(root)
    if mode == "temporal":
        return inspect_temporal(root)
    data = {arm: inspect_kernel(root, arm) for arm in (("A0",) if mode == "A0" else ("A1", "AB", "BA"))}
    if mode == "matrix":
        compare_matrix(data)
    return {"details": data, "public": {"scope": "KERNEL_STATIC", "profile": "NOT_COLLECTED",
            "closure_identical": mode == "matrix",
            "arms": {name: {"order": row["order"], "bytes": row["bytes"],
                            "ehabi_count": row["ehabi"]["entries"], "thunk_count": len(row["thunks"]),
                            "thunk_symbol_bytes": sum(item["size"] for item in row["thunks"])}
                     for name, row in data.items()}}}
