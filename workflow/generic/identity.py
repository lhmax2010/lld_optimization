"""Exact ARM ELF32/ET_REL/LLD Map identity and checked translation units."""
from collections import Counter, defaultdict
from pathlib import Path
import posixpath
import shlex
import sys

from provenance import artifact, need

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"vendor/validator"))
from elf import ELF
from layout import combine_ranges, parse_map


def image(path, kind):
    elf = ELF(path)
    try:
        need(elf.machine == 40 and not elf.is_64 and elf.endian == "<" and elf.type == kind,
             f"expected little-endian ARM ELF32 type {kind}: {path.name}")
        flags, = elf.unpack("I", 36)
        need(flags & 0xff000000 == 0x05000000 and not flags & 0x400,
             f"expected ARM EABI5 without hard-float ABI: {path.name}")
        need(kind != 3 or not any(section.name == ".interp" for section in elf.sections), "ELF DSO must have no program interpreter")
        return elf.build_id, {s.name: (s.address, s.size) for s in elf.sections if s.flags & 4 and s.size}
    finally:
        elf.data.close()


def functions(path, names, *, include_unsized=False):
    elf = ELF(path)
    try:
        values = defaultdict(set)
        for symbol in elf.symbols(wanted=names) or []:
            if ((symbol.type == 2 or include_unsized and symbol.type == 0)
                    and (symbol.size or include_unsized) and 0 < symbol.section < len(elf.sections)
                    and elf.sections[symbol.section].flags & 4):
                sec = elf.sections[symbol.section]
                start = elf.code_address(symbol)
                if sec.address <= start < sec.address + sec.size and start + symbol.size <= sec.address + sec.size:
                    values[symbol.name].add((sec.name, start, symbol.size))
        return values
    finally:
        elf.data.close()


def checked_tu(root, obj, data):
    cwd = (root/data["cwd"]).resolve(strict=True)
    src = artifact(root, data["source"]).resolve()
    dep = artifact(root, data["depfile"])
    # The first Make rule is the compiler's own object-to-main-source prerequisite.
    rule = dep.read_text().replace("\\\n", " ").splitlines()[0]
    targets, sep, prerequisites = rule.partition(":")
    lhs, rhs = shlex.split(targets), shlex.split(prerequisites)
    need(sep and len(lhs) == 1 and rhs and cwd.is_dir() and
         (cwd/lhs[0]).resolve() == obj.resolve() and (cwd/rhs[0]).resolve() == src,
         f"TU dependency evidence differs for {obj.name}")
    need(isinstance(data["id"], str) and data["id"] and not Path(data["id"]).is_absolute(),
         "missing or absolute logical TU ID")
    return cwd, src, (data["id"], data["source"]["sha256"])


def source_prefix_matches(image_data, cwd, source, prefix):
    if not Path(prefix).is_absolute():
        return (cwd/prefix).resolve() == source
    guest = image_data.get("build_roots", {}).get(cwd)
    if guest is None:
        return Path(prefix).resolve() == source
    virtual = Path(posixpath.normpath(prefix))
    return virtual.is_relative_to(guest) and (cwd/virtual.relative_to(guest)).resolve() == source


def build(root, data):
    elf, link_map = (artifact(root, data[key]) for key in ("elf", "map"))
    bid, sections = image(elf, 3)
    need(bid and bid == data["build_id"], "ELF Build ID differs from manifest")
    objects, files, build_roots = {}, {"elf": elf, "map": link_map}, {}
    for row in data["objects"]:
        label, path = row["map_label"], artifact(root, row["object"])
        image(path, 1)
        need(label and label not in objects, "duplicate or missing Map object label")
        i = len(objects)
        files.update({f"object:{i}": path, f"source:{i}": artifact(root, row["tu"]["source"]),
                      f"depfile:{i}": artifact(root, row["tu"]["depfile"])})
        tu = checked_tu(root, path, row["tu"])
        declared = row["tu"]
        if "original_depfile" in declared:
            original = artifact(root, declared["original_depfile"])
            files[f"original_depfile:{i}"] = original
            guest = Path(declared["build_cwd"])
            need(guest.is_absolute() and ".." not in guest.parts, "invalid recorded build cwd")
            cwd, src, _ = tu
            need(build_roots.setdefault(cwd, guest) == guest, "ambiguous guest build cwd")
            initial = original.read_text().replace("\\\n", " ").splitlines()[0]
            lhs, split, rhs = initial.partition(":")
            target, = shlex.split(lhs)
            primary, *_ = shlex.split(rhs)
            for value, local in ((target, path), (primary, src)):
                recorded = Path(posixpath.normpath(guest/value))
                need(split and recorded.is_relative_to(guest)
                     and (cwd/recorded.relative_to(guest)).resolve() == local.resolve(),
                     "original GBS depfile differs from its projected source/object bindings")
        objects[label] = {"path": path, "sha256": row["object"]["sha256"], "tu": tu}
    need(objects, "no ET_REL input objects")
    return {"elf": elf, "map": link_map, "build_id": bid, "sections": sections, "objects": objects, "files": files, "build_roots": build_roots}


def owned_rows(record):
    found, rows = set(), defaultdict(list)
    for row in parse_map(record["map"].read_text()).values():
        label, name = row.input.rsplit(":(", 1)
        if label not in record["objects"]:
            continue
        found.add(label)
        if row.output in record["sections"] and row.size:
            addr, size = record["sections"][row.output]
            need(addr <= row.address < row.address + row.size <= addr + size, "Map code range exceeds the ELF section")
            rows[label].append((name[:-1], row))
    need(found == record["objects"].keys() and rows, "Map does not contain the registered object labels")
    return rows


def owned_functions(record, names):
    final, verified = functions(record["elf"], names), defaultdict(set)
    for label, rows in owned_rows(record).items():
        obj = record["objects"][label]
        for name, symbols in functions(obj["path"], names).items():
            for section, offset, size in symbols:
                for sec, row in rows:
                    end = row.address + offset
                    if section == sec and offset + size <= row.size and (row.output, end, size) in final[name]:
                        cwd, source, tu = obj["tu"]
                        verified[name].add((cwd, source, tu, label, row.output, end, size, row.input))
    return final, verified


def project(order, training, release, proofs=None):
    """Project only after the generator has ranked the complete training identities."""
    plain = {full.rsplit(";", 1)[-1] for full in order}
    training_elf, train = owned_functions(training, plain)
    release_elf, base = owned_functions(release, plain)
    proofs = proofs or {}
    output, rows, counts = [], [], Counter()
    known, selected = set(), set()
    assigned, sites = set(), set()
    for full in order:
        prefix, _, name = full.rpartition(";")
        t, r = train[name], base[name]
        status, tu = "INCLUDED", "UNKNOWN"
        if len(training_elf[name]) > 1 or len(release_elf[name]) > 1 or len(t) > 1 or len(r) > 1:
            status = "AMBIGUOUS_EXACT_SYMBOL"
        elif t and prefix:
            cwd, source, _, *_ = next(iter(t))
            if not source_prefix_matches(training, cwd, source, prefix):
                status = "IRPGO_NAMESPACE_MISMATCH"
        if status == "INCLUDED":
            if not training_elf[name]:
                status = "NO_TRAINING_OUTLINE"
            elif not release_elf[name]:
                status = "NO_RELEASE_OUTLINE"
            elif not t or not r:
                status = "NO_OBJECT_MAP_TU_PROOF"
            else:
                actual_tu, release_tu = next(iter(t))[2], next(iter(r))[2]
                tu = actual_tu[0]
                if actual_tu != release_tu:
                    status = "RELEASE_TU_MISMATCH"
                elif name.startswith("#") or any(char.isspace() for char in name):
                    status = "UNREPRESENTABLE_LLD_NAME"
                elif name in assigned:
                    status = "DUPLICATE_RELEASE_RANK"
                elif next(iter(r))[4:6] in sites:
                    status = "ALIAS_OR_SHARED_ADDRESS"
        proof = proofs.get(full)
        if proof and status in ("NO_TRAINING_OUTLINE", "NO_RELEASE_OUTLINE"):
            status, tu = proof["verdict"], proof["logical_tu"]
            if status == "TRAINING_INLINE_TO_RELEASE_OUTLINE_VERIFIED":
                if name in assigned or next(iter(r))[4:6] in sites:
                    status = "ALIAS_OR_SHARED_ADDRESS"
        included = status in ("INCLUDED", "TRAINING_INLINE_TO_RELEASE_OUTLINE_VERIFIED")
        if len(training_elf[name]) == 1:
            _, start, size = next(iter(training_elf[name]))
            span = (start, start+size)
            known.add(span)
            if included:
                selected.add(span)
        if included:
            output.append(name)
            assigned.add(name)
            sites.add(next(iter(r))[4:6])
        rows.append((full, name, status, tu))
        counts[status] += 1
    known_bytes = sum(b-a for a, b in combine_ranges(known))
    selected_bytes = sum(b-a for a, b in combine_ranges(selected))
    excluded = counts.get("RELEASE_INLINE_ONLY_VERIFIED", 0)
    sortable = len(order)-excluded
    coverage = {"verified_inline_exclusions": excluded, "sortable_identity_count": sortable,
                "sortable_identity_coverage_pct": 100*len(output)/sortable if sortable else None,
                "observed_identities": len(order), "selected_identities": len(output),
                "identity_match_pct": 100*len(output)/len(order),
                "known_training_union_bytes": known_bytes, "selected_training_union_bytes": selected_bytes,
                "known_training_byte_coverage_pct": 100*selected_bytes/known_bytes if known_bytes else None,
                "categories": dict(counts)}
    return output, rows, coverage
