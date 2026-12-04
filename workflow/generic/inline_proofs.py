"""Positive DWARF/TU proofs for precise, per-identity projection decisions."""
from collections import defaultdict
import json
from pathlib import Path
import sys

from identity import functions, owned_functions, source_prefix_matches
from provenance import command, need, read, sha

HERE = Path(__file__).resolve().parent
MISSING = {"NO_TRAINING_OUTLINE", "NO_RELEASE_OUTLINE"}
EXCLUDED = "RELEASE_INLINE_ONLY_VERIFIED"
PROMOTED = "TRAINING_INLINE_TO_RELEASE_OUTLINE_VERIFIED"


def derived_root(image):
    roots = {source.parents[len(Path(tu[0]).parts)-1]
             for row in image["objects"].values() for _, source, tu in (row["tu"],)
             if source.as_posix().endswith("/"+tu[0]) and len(Path(tu[0]).parts) <= len(source.parents)}
    return next(iter(roots)) if len(roots) == 1 else None


def inlines(image, root, names, raw, wanted):
    """Resolve a DIE to its owning caller only after the ET_REL/Map/ELF span agrees."""
    callers = {item["caller"] for rows in raw.values() for item in rows}
    _, owned = owned_functions(image, callers)
    definitions = functions(image["elf"], names, include_unsized=True)
    result = defaultdict(list)
    for name, rows in raw.items():
        if definitions[name]:
            continue
        for item in rows:
            if (name, (root/item["tu"]).resolve()) not in wanted:
                continue
            caller_source = (root/item["caller_tu"]).resolve()
            candidates = [d for d in owned[item["caller"]] if d[1] == caller_source and all(
                d[5] <= lo < hi <= d[5]+d[6] and any(a <= lo < hi <= b for a, b in item["caller_ranges"])
                for lo, hi in item["ranges"])]
            if len(candidates) == 1:
                result[name].append({**item, "caller_map_section": candidates[0][7]})
    return result


def prove(data, rows):
    unresolved = [(full, name) for full, name, status, _ in rows if status in MISSING]
    if not unresolved:
        return {}
    if not data.proofs:
        # Without source/DWARF admission, a missing outline cannot be projected or excluded.
        return {}
    names = {name for _, name in unresolved}
    tr, rel = data.training, data.release
    roots = data.proofs["training_root"], data.proofs["release_root"]
    queries = {role: {"elf": str(image["elf"]), "names": sorted(names), "root": str(data.proofs.get(f"{role}_dwarf_root", root)),
                      "read": ["subprograms", "inline"]}
               for role, image, root in zip(("training", "release"), (tr, rel), roots, strict=True)}
    dw = json.loads(command([sys.executable, "-B", HERE/"dwarf_adapter.py"], input_text=json.dumps(queries)).stdout)
    t_final, t_owned = owned_functions(tr, names)
    r_final, r_owned = owned_functions(rel, names)
    t_by_source = defaultdict(set)
    for obj in tr["objects"].values():
        cwd, source, tu = obj["tu"]
        t_by_source[source].add((cwd, tu))
    selected = {}
    for full, name in unresolved:
        prefix, has_prefix, _ = full.rpartition(";")
        if not has_prefix:
            continue
        # A prefixed IRPGO identity must name the physical primary source in the observed training build.
        origins = [d for d in dw["training"]["subprograms"].get(name, [])
                   if any(source_prefix_matches(tr, cwd, (roots[0]/d["tu"]).resolve(), prefix) for cwd, _ in
                          t_by_source[(roots[0]/d["tu"]).resolve()])]
        origin_sites = {(d["tu"], tuple(d["origin_dies"])) for d in origins}
        if len(origin_sites) != 1:
            continue
        origin, _ = next(iter(origin_sites))
        source = (roots[0]/origin).resolve()
        tus = {value for _, value in t_by_source[source]}
        if len(tus) != 1:
            continue
        selected[full] = (name, source, next(iter(tus)), origins)

    t_wanted = {(name, source) for name, source, _, origins in selected.values()
                if not t_final[name] and r_owned[name] and not any(d["ranges"] for d in origins)}
    rel_sources = defaultdict(set)
    for obj in rel["objects"].values():
        _, source, tu = obj["tu"]
        rel_sources[tu].add(source)
    r_wanted = {(name, source) for name, _, tu, _ in selected.values() if not r_final[name]
                for source in rel_sources[tu] if len(rel_sources[tu]) == 1
                and not any(d["ranges"] and (roots[1]/d["tu"]).resolve() == source
                            for d in dw["release"]["subprograms"].get(name, []))}
    t_inlines = inlines(tr, roots[0], names, dw["training"]["inline"], t_wanted) if t_wanted else {}
    r_inlines = inlines(rel, roots[1], names, dw["release"]["inline"], r_wanted) if r_wanted else {}
    receipts = {}
    for full, (name, _, tu, training_dies) in selected.items():
        rel_candidates = r_owned[name]
        method, instances = None, []
        if (not t_final[name] and len(rel_candidates) == 1 and len(r_final[name]) == 1
                and next(iter(rel_candidates))[2] == tu):
            method, instances = PROMOTED, t_inlines.get(name, [])
        elif not r_final[name] and (not t_final[name] or len(t_owned[name]) == 1):
            method, instances = EXCLUDED, r_inlines.get(name, [])
        if instances:
            receipts[full] = {"verdict": method, "linkage_name": name, "logical_tu": tu[0],
                              "training_dies": training_dies, "instances": instances,
                              "training_build_id": tr["build_id"], "release_build_id": rel["build_id"],
                              "training_elf_sha256": sha(tr["elf"]), "release_elf_sha256": sha(rel["elf"]),
                              "training_map_sha256": sha(tr["map"]), "release_map_sha256": sha(rel["map"])}
    compare_reference(data, receipts)
    return receipts


def compare_reference(data, actual):
    reference = data.proofs.get("reference")
    if not reference:
        return
    old = read(reference)
    tr, rel = data.training, data.release
    need(old["training_elf_sha256"] == sha(tr["elf"]) and old["release_closure_sha256"] == sha(data.closure),
         "archived inline reference input differs")
    def coordinates(instances):
        return {(row["die"], tuple(row["origin_dies"]), row["tu"], row["caller"], row["caller_tu"],
                 tuple(map(tuple, row["ranges"]))) for row in instances}
    expected = {row["profile_identity"]: row["proof"] for row in old["exclusions"]}
    need(set(expected) == set(actual), "live identity proofs differ from the archived inline reference")
    for full, old_proof in expected.items():
        new = actual[full]
        need(new["verdict"] == EXCLUDED and old_proof["verdict"] == "VERIFIED_INLINE_ONLY"
             and old_proof["release_map_sha256"] == new["release_map_sha256"]
             and old_proof["release_elf_sha256"] == new["release_elf_sha256"]
             and coordinates(old_proof["instances"]) == coordinates(new["instances"]),
             "live inline instance differs from the archived reference")
