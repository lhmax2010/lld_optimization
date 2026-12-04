#!/usr/bin/env python3
"""Audit the frozen seven exclusions against Release DWARF and owned Map ranges."""
import argparse
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from evidence import codec_map, file_sha, need, object_tu, write_json
from workflow import CODEC, HERE, extract, read


def prove(original, out):
    sys.path.insert(0, str(HERE.parent/"joint_generation"))
    from dwarf_identity import inline_proof, profile_namespaces

    expected = read(HERE/"evidence/RUN_RECEIPT.json")
    rel, training = (original/"build"/kind for kind in ("release", "training"))
    train_elf = training/"libavcodec"/CODEC
    baseline = original/"results/baseline"
    release_elf, release_map = baseline/CODEC, baseline/"link.map"
    closure = rel/"codec-repro.tar"
    need(file_sha(train_elf) == expected["builds"]["training"]["codec_sha256"] and
         file_sha(release_elf) == expected["baseline_link"]["elf_sha256"] and
         file_sha(release_map) == expected["baseline_link"]["map_sha256"] and
         file_sha(closure) == expected["builds"]["release"]["link_evidence_sha256"],
         "original inline proof inputs differ from the archive")
    with (HERE/"evidence/llvm-bp/identity.tsv").open() as f:
        rejected = [row for row in csv.DictReader(f, delimiter="\t") if row["status"] != "INCLUDED"]
    need(len(rejected) == 7, "unexpected archived exclusions")
    t = {"elf": train_elf, "symbols": train_elf, "source_roots": [str(training)],
         "build_id": expected["builds"]["training"]["codec"]["build_id"]}
    identities = {row["profile_identity"] for row in rejected}
    sources = profile_namespaces(t, identities)
    wanted = {(full.rsplit(";", 1)[1], tu) for full, tu in sources.items()}
    holder = {"elf": release_elf, "symbols": release_elf, "map": release_map,
              "build_id": expected["baseline_link"]["elf"]["build_id"], "source_roots": [str(rel)], "verify_tu": True}
    with TemporaryDirectory(dir=out.parent) as temporary:
        dest = Path(temporary)
        extract(closure, dest)
        response, = dest.rglob("response.txt")
        replay = response.parent
        owner = {}
        for row in codec_map(release_map):
            name = row.input.rsplit(":(", 1)[0]
            if name in owner:
                continue
            obj = (Path("/")/name).resolve()
            if not obj.is_relative_to(rel/"libavcodec") or obj.suffix != ".o":
                continue
            tu = object_tu(original/"source/ffmpeg-8.0.1", rel, obj)
            if tu:
                artifact = replay/name
                owner[name] = (artifact, file_sha(artifact), "src/"+tu)
        receipt = inline_proof("libavcodec", t, {**holder, "objects": owner}, wanted)
    results = []
    for row in rejected:
        full, name = row["profile_identity"], row["exact_symbol"]
        proof = receipt.get((name, sources.get(full)))
        if proof:
            # Map member labels must be exact in the actual checks. Publish root-independent labels.
            for item in proof["instances"]:
                item["caller_map_section"] = "libavcodec/"+item["caller_map_section"].split("/libavcodec/", 1)[1]
        results.append({"profile_identity": full, "historical_classification": row["status"],
                        "status": "RELEASE_INLINE_ONLY_VERIFIED" if proof else "UNKNOWN", "proof": proof})
    proven = sum(row["proof"] is not None for row in results)
    write_json(out, {"source": "FROZEN_ELF_DWARF_AND_RELEASE_ET_REL_MAP",
                     "training_elf_sha256": file_sha(train_elf), "release_closure_sha256": file_sha(closure),
                     "historical_match": "205/212", "release_inline_only_proven": proven,
                     "sortable_identity_coverage": "205/205" if proven == len(results) else "UNKNOWN",
                     "exclusions": results})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--original-work", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    prove(args.original_work.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
