"""Build and exercise the real Temporal Training-inline review sample."""
import argparse
from pathlib import Path
import struct
import subprocess
import sys

from elftools.elf.elffile import ELFFile

from capture import observe_profile
from examples.run_demo import SCENARIOS, build_demo
from identity import functions
from inline_proofs import PROMOTED
from provenance import descriptor, need, read, write

HERE = Path(__file__).resolve().parent


def review_negatives(manifest, sample, proof, out):
    out.mkdir()
    checks = {}

    def reject(label, job, category):
        config = out/f"{label}.json"
        write(config, job)
        work = out/label
        result = subprocess.run([sys.executable, "-B", HERE/"core.py", "generate", "--manifest", config, "--out", work],
                                text=True, capture_output=True)
        need(result.returncode == 1 and category in result.stderr and not (work/"generation").exists(),
             f"{label} did not block: {result.stdout}{result.stderr}")
        checks[label] = {"exit": result.returncode, "category": category}

    wrong_tu = read(manifest)
    row = next(row for row in wrong_tu["release"]["objects"] if row["tu"]["id"] == proof["logical_tu"])
    row["tu"]["id"] = "incorrect.c"
    reject("wrong_release_tu", wrong_tu, "NO_TRAINING_OUTLINE")

    # Perturb copies of real DWARF to ensure each malformed proof is rejected.
    training = Path(sample["training"]["elf"]["path"])
    with training.open("rb") as stream:
        elf = ELFFile(stream)
        dwarf = elf.get_dwarf_info()
        die = dwarf.get_DIE_from_refaddr(proof["instances"][0]["die"])
        caller = die.get_parent()
        origin, high = (die.attributes[key] for key in ("DW_AT_abstract_origin", "DW_AT_high_pc"))
        parent_high = caller.attributes["DW_AT_high_pc"]
        need(caller.tag == "DW_TAG_subprogram" and origin.form == "DW_FORM_ref4"
             and high.form == parent_high.form == "DW_FORM_data4", "unexpected fixture DWARF forms")
        info_at = elf.get_section_by_name(".debug_info")["sh_offset"]
    for label, attr, changed in (
        ("wrong_inline_origin", origin, caller.offset-caller.cu.cu_offset),
        ("wrong_inline_extent", high, parent_high.value+1),
        ("wrong_caller_extent", parent_high, 1),
    ):
        data = bytearray(training.read_bytes())
        struct.pack_into("<I", data, info_at+attr.offset, changed)
        variant = out/f"{label}.so"
        variant.write_bytes(data)
        job = read(manifest)
        job["training"]["elf"] = descriptor(variant)
        reject(label, job, "NO_TRAINING_OUTLINE")

    # Give a second, existing Release function the exact local name in a test copy.
    release = Path(sample["release"]["elf"]["path"])
    name = proof["linkage_name"]
    with release.open("rb") as stream:
        elf = ELFFile(stream)
        symtab = elf.get_section_by_name(".symtab")
        strings = elf.get_section(symtab["sh_link"])
        first = next(row for row in symtab.iter_symbols() if row.name == name)
        second = next(row for row in symtab.iter_symbols() if row.name.startswith("_ZL9transformi.") and row.name != name)
        need(first["st_size"] and second["st_size"] and first["st_value"] != second["st_value"],
             "fixture needs two distinct Release definitions")
        start = strings["sh_offset"] + first["st_name"]
        data = bytearray(release.read_bytes())
        # Reuse the same string-table offset through the ELF64 symbol's st_name field.
        index = next(i for i, row in enumerate(symtab.iter_symbols()) if row.name == second.name)
        need(data[start:start+len(name)] == name.encode(), "invalid fixture string table")
        struct.pack_into("<I", data, symtab["sh_offset"]+index*symtab["sh_entsize"], first["st_name"])
    variant = out/"ambiguous-release.so"
    variant.write_bytes(data)
    job = read(manifest)
    job["release"]["elf"] = descriptor(variant)
    reject("ambiguous_release_outline", job, "AMBIGUOUS_EXACT_SYMBOL")
    return checks


def check(llvm, out):
    build_demo(out, llvm, "libreview-inline.so", ("src", "training", "release"), training_inline=True)
    manifest = out/"llvm-bp.json"
    sample = read(manifest)
    demo = read(out/"receipt.json")
    by_strategy = {}
    proofs = read(out/"llvm-bp/generation/identity-proofs.json")
    need(len(proofs) == 1, "fixture requires one proven Training-inline identity")
    (identity, proof), = proofs.items()
    symbol = proof["linkage_name"]
    collection = read(Path(sample["profile"]["collection"]["path"]))
    traces = [observe_profile(llvm/"bin/llvm-profdata", Path(row["raw"]["path"]), sample["training"]["build_id"])
              for row in collection["records"]]
    need(len(traces) == 2 and sum(identity in trace for _, trace in traces) == 1,
         "positive identity must appear in one real training trace")
    need(not functions(Path(sample["training"]["elf"]["path"]), {symbol}, include_unsized=True)[symbol]
         and len(functions(Path(sample["release"]["elf"]["path"]), {symbol})[symbol]) == 1,
         "fixture must have no Training outline and one Release outline")
    for strategy, result in demo["strategies"].items():
        work = out/strategy
        need(read(work/"generation/identity-proofs.json") == proofs and proof["verdict"] == PROMOTED,
             "strategies disagree on the genuine inline proof")
        coverage = result["coverage"]
        need(coverage["categories"] == {"INCLUDED": 5, PROMOTED: 1} and coverage["selected_identities"] == 6
             and coverage["observed_identities"] == 6 and coverage["original_outline_match_count"] == 5,
             "unexpected positive-branch coverage")
        need(result["layout"]["placed_ranks"] == 6 and symbol in (work/"generation/release.order").read_text().splitlines(),
             "proven Release symbol did not survive LLD positioning checks")
        expected = {scenario: value for scenario, _, _, value in SCENARIOS}
        need(result["oracle"] == {side: expected for side in ("baseline", "ordered")}, "unexpected I/O oracle")
        link = read(work/"replay/link.json")
        by_strategy[strategy] = {"coverage": coverage, "placed_ranks": result["layout"]["placed_ranks"],
                                 "oracle": result["oracle"], "profile_sha256": result["profile_sha256"],
                                 "trace_sequence_sha256": result["trace_sequence_sha256"],
                                 "native_order_sha256": result["outputs"]["native.order"],
                                 "release_order_sha256": result["outputs"]["release.order"],
                                 "candidate_elf_sha256": link["ordered"]["elf_sha256"],
                                 "candidate_map_sha256": link["ordered"]["map_sha256"]}
    checks = review_negatives(manifest, sample, proof, out/"negative")
    # The receipt exposes verified coordinates and logical TU names, with no local paths or PIDs.
    proof["instances"] = [{key: value for key, value in row.items() if key != "caller_map_section"}
                          for row in proof["instances"]]
    write(out/"training-inline-tests.json", {"status": "PASS", "input_kind": "REAL_TEMPORAL",
                                            "raw_profile_sha256": demo["raw_sha256"], "proof": proof,
                                            "strategies": by_strategy, "negative_checks": checks})
    print(f"PASS: two 6/6 real Training-inline links, three oracles per variant, {len(checks)} negative checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llvm-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    check(args.llvm_dir.resolve(), args.out.resolve())
