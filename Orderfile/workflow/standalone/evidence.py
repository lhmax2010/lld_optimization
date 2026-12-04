"""Read profiles, object ownership and final placement without any archived experiment data."""
from collections import defaultdict
from hashlib import file_digest
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"research/phase2/validator"))
from elf import ELF
from layout import parse_map

TRACE_HEADER = re.compile(r"^Temporal Profile Traces \(samples=(\d+) seen=(\d+)\):$", re.M)
TRACE_RECORD = re.compile(r"^  Temporal Profile Trace (\d+) \(weight=(\d+) count=(\d+)\):\n((?:    [^\n]+\n)+)", re.M)
ABI_SYMBOL = re.compile(r"^\s*\d+:\s+[0-9a-f]+\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*)$", re.M)
ABI_DYNAMIC = {"NEEDED", "SONAME", "RPATH", "RUNPATH", "FLAGS", "FLAGS_1"}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def file_sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, sort_keys=True, indent=2)+"\n")
    temp.replace(path)


def elf_summary(path):
    elf = ELF(path)
    try:
        need(elf.machine == 62 and elf.is_64 and elf.type == 3, "expected native x86_64 ELF DSO")
        sizes = {sec.name: sec.size for sec in elf.sections if sec.name in (".text", ".eh_frame", ".eh_frame_hdr")}
        return {"text_address": next(sec.address for sec in elf.sections if sec.name == ".text"),
                "build_id": elf.build_id, "sha256": file_sha(path), "elf_bytes": path.stat().st_size,
                "section_bytes": sizes}
    finally:
        elf.data.close()


def native_traces(text):
    header = TRACE_HEADER.search(text)
    need(header and int(header[1]) == int(header[2]) > 0, "Temporal traces are absent or reservoir was truncated")
    binary = re.search(r"^Binary IDs:[ \t]*\n((?:[0-9a-f]+\n)+)", text, re.M)
    ids = binary[1].splitlines() if binary else []
    body = text[header.end():].lstrip("\n")
    traces, offset = [], 0
    for block in TRACE_RECORD.finditer(body):
        index, weight, count = map(int, block.groups()[:3])
        names = [line.strip() for line in block[4].splitlines()]
        need(index == len(traces) and block.start() == offset and weight > 0
             and count == len(names) == len(set(names)), "truncated or duplicate Temporal event")
        traces.append((weight, names))
        offset = block.end()
    need(len(traces) == int(header[1]) and not body[offset:].strip(), "incomplete Temporal trace stream")
    return ids, traces


def order_names(text):
    lines = text.splitlines()
    header = re.fullmatch(r"# Ordered (\d+) functions", lines[0]) if lines else None
    need(header, "unrecognized llvm-profdata order header")
    source, output = None, []
    for line in lines[1:]:
        if not line or line.startswith("# Warning:"):
            continue
        if line.startswith("# "):
            need(not source, "ambiguous LLVM order source prefix")
            source = line[2:]
        else:
            need(not line.startswith("#") and not any(c.isspace() for c in line), "unusable symbol in compiler order")
            output.append(f"{source};{line}" if source else line)
            source = None
    need(source is None and len(output) == int(header[1]), "incomplete compiler order")
    return output


def functions(path, names):
    elf = ELF(path)
    try:
        values = defaultdict(set)
        for symbol in elf.symbols(wanted=names) or []:
            if symbol.type == 2 and symbol.size and 0 < symbol.section < len(elf.sections):
                sec = elf.sections[symbol.section]
                if sec.flags & 4:
                    values[symbol.name].add((sec.name, elf.code_address(symbol), symbol.size))
        return values
    finally:
        elf.data.close()


def codec_map(link_map):
    return [row for row in parse_map(link_map.read_text()).values()
            if row.output == ".text" and row.size]


def object_tu(src, work, obj):
    dependency = obj.with_suffix(".d")
    if not dependency.is_file():
        return None
    main = dependency.read_text().replace("\\\n", " ").split(":", 1)[-1]
    fields = shlex.split(main)
    if not fields:
        return None
    source = (work/fields[0]).resolve()
    return source.relative_to(src).as_posix() if source.is_file() and source.is_relative_to(src) else None


def rank_locations(src, work, binary, link_map, names, *, replay_root=None):
    final = functions(binary, names)
    candidates = defaultdict(set)
    sections = defaultdict(list)
    for row in codec_map(link_map):
        label, sec = row.input.rsplit(":(", 1)
        obj = (work/label).resolve()
        if replay_root and not obj.is_relative_to(work/"libavcodec"):
            obj = (Path("/")/label).resolve()
        if obj.is_relative_to(work/"libavcodec") and obj.suffix == ".o":
            sections[obj, replay_root/label if replay_root else obj].append((sec[:-1], row))
    need(sections, f"no libavcodec input sections in {link_map}")
    for (obj, input_object), rows in sections.items():
        tu = object_tu(src, work, obj)
        if tu is None:
            continue
        for name, definitions in functions(input_object, names).items():
            for section, offset, size in definitions:
                for sec, row in rows:
                    start = row.address + offset
                    if section == sec and offset+size <= row.size and (row.output, start, size) in final[name]:
                        candidates[name].add((tu, start, size))
    return final, candidates


def bind_order(order, source, training, release, training_elf, training_map, release_elf, release_map, *, replay_root):
    names = {full.rsplit(";", 1)[-1] for full in order}
    train, proved_train = rank_locations(source, training, training_elf, training_map, names)
    base, proved_base = rank_locations(source, release, release_elf, release_map, names, replay_root=replay_root)
    output, rows = [], []
    for full in order:
        prefix, _, name = full.rpartition(";")
        status, tu = "INCLUDED", None
        t = proved_train[name]
        r = proved_base[name]
        if len(train[name]) > 1 or len(base[name]) > 1 or len(t) > 1 or len(r) > 1:
            status = "AMBIGUOUS_EXACT_SYMBOL"
        elif not train[name]:
            status = "NO_TRAINING_OUTLINE"
        elif not base[name]:
            status = "NO_RELEASE_OUTLINE"
        elif not t or not r:
            status = "NO_OBJECT_MAP_TU_PROOF"
        else:
            tu = next(iter(t))[0]
            src_prefix = (training/prefix).resolve() if prefix else None
            if prefix and src_prefix != source/tu:
                status = "IRPGO_NAMESPACE_MISMATCH"
            elif tu != next(iter(r))[0]:
                status = "RELEASE_TU_MISMATCH"
            elif name.startswith("#") or any(c.isspace() for c in name):
                status = "UNREPRESENTABLE_LLD_NAME"
            elif name in output:
                status = "DUPLICATE_RELEASE_RANK"
        if status == "INCLUDED":
            output.append(name)
        rows.append((full, name, status, tu or "UNKNOWN"))
    return output, rows


def abi_signature(path):
    # Use versioned symbol names from readelf and ignore address and defined section index.
    text = subprocess.check_output(["readelf", "--wide", "--dyn-syms", "--dynamic", path], text=True)
    signatures = sorted((size, kind, binding, vis, "UND" if index == "UND" else "DEF", name)
                        for size, kind, binding, vis, index, name in ABI_SYMBOL.findall(text) if name)
    dynamic = re.findall(r"\((\w+)\)\s+([^\n]+)", text)
    need(signatures and any(k == "SONAME" for k, _ in dynamic), "dynamic ELF ABI evidence is missing")
    return signatures, sorted((k, v.strip()) for k, v in dynamic if k in ABI_DYNAMIC)


def ranked_ranges(folder, codec, order):
    funcs = functions(folder/codec, set(order))
    map_names = defaultdict(set)
    for row in codec_map(folder/"link.map"):
        for name, addr, _ in row.symbols:
            map_names[name].add(addr)
    result = []
    for name in order:
        spans = {(addr, size) for sec, addr, size in funcs[name] if sec == ".text"}
        need(len(spans) == 1 and next(iter(spans))[0] in map_names[name],
             f"Map/ELF placement not uniquely evidenced for {name}")
        result.append(next(iter(spans)))
    return result


def page_count(spans, page, shift=0):
    return len({number for addr, size in spans
                for number in range((addr+shift)//page, (addr+shift+size-1)//page+1)})


def page_sensitivity(spans):
    union = []
    for lo, hi in sorted((addr, addr+size) for addr, size in spans):
        if union and lo <= union[-1][1]:
            union[-1][1] = max(hi, union[-1][1])
        else:
            union.append([lo, hi])
    size = sum(hi-lo for lo, hi in union)
    result = {"ranked_code_union_bytes": size, "step_bytes": 16, "pages": {}}
    for page in (4096, 65536):
        distribution = defaultdict(int)
        for shift in range(0, page, 16):
            distribution[page_count(spans, page, shift)] += 1
        result["pages"][str(page)] = {"original_link_pages": page_count(spans, page),
                                       "lower_bound_pages": (size+page-1)//page,
                                       "shift_min_pages": min(distribution), "shift_max_pages": max(distribution),
                                       "shift_distribution": dict(sorted(distribution.items()))}
    return result


def layout_report(order, baseline, candidate, codec):
    lo, hi = ranked_ranges(baseline, codec, order), ranked_ranges(candidate, codec, order)
    before, after = [a for a, _ in lo], [a for a, _ in hi]
    need(after == sorted(set(after)), "candidate linked order differs from the requested LLD ranks")

    return {"requested_functions": len(order), "candidate_ordered_functions": len(after),
            "functions_with_changed_address": sum(a != b for a, b in zip(before, after, strict=True)),
            "baseline_already_matches": before == sorted(set(before)),
            "ranked_function_virtual_pages": {
                "baseline": {str(p): page_count(lo, p) for p in (4096, 65536)},
                "orderfile": {str(p): page_count(hi, p) for p in (4096, 65536)}},
            "baseline": elf_summary(baseline/codec), "orderfile": elf_summary(candidate/codec),
            "dynamic_abi_equal": True}
