#!/usr/bin/env python3
"""Measure real Training DWARF evidence while Release deployment admission is pending."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit import DSOS, entry_sources, get_images, load_assets, rd, temporal_sources, tsv
from dwarf_identity import checked_symbols, dwarf_index, profile_namespaces, training_catalog
from layout import combine_ranges
from real_inputs import entry_specs, native_specs, source_roots
from shared import m6_parser, protected_output, require, write_json
from run import REAL, canonical_sha



def bsize(ranges):
    return sum(hi-lo for lo, hi in combine_ranges(ranges))


def main(repo, out):
    files = load_assets(repo)
    parser = m6_parser(repo)
    images = get_images(repo, parser, files)
    roots = source_roots({dso: rd(files, f"objects/A-DEF/{dso}.json") for dso in DSOS})
    providers = {role: {dso: {**image, "source_roots": roots} for dso, (image, _) in data.items()}
                 for role, data in images.items()}
    out.mkdir(mode=0o700)
    with TemporaryDirectory(dir=out) as scratch:
        root = Path(scratch)
        locked = root/"locked"
        locked.mkdir()
        for role in ("C_E", "C_A"):
            entry_specs(files, locked, role, providers[role], REAL)
        native_specs(files, locked, {"lib"+dso: image for dso, image in providers["C_U"].items()}, REAL)
        entry, entry_proof = entry_sources(repo, parser, files, root, images)
        temporal, temporal_proof = temporal_sources(repo, files, root, images)

    coverage, identities = [], []
    inline = {}
    for dso in DSOS:
        release = providers["A-DEF"][dso]
        queue = defaultdict(list)
        for role in ("C_A", "C_E"):
            events = [event for run in entry[role] for target, event, _ in run if target == dso]
            group = {(event["address_status"], ext["entry_va"], ext["size"], tuple(ext["aliases"]))
                     for event in events for ext in event["candidates"]}
            require(all(event["candidates"] for event in events), "unresolved Entry record in actual diagnostic")
            names = {n for _, _, _, aliases in group for n in aliases}
            catalog = training_catalog(providers[role][dso], names)
            target_symbols = checked_symbols(release, names)
            spans, verified = set(), set()
            status_counts = Counter()
            for status, start, size, aliases in sorted(group):
                rows = {name: [row for row in catalog[name] if row["address"] == start and row["size"] == size]
                        for name in aliases}
                span = (start, start+size)
                spans.add(span)
                tus = {row["tu"] for matches in rows.values() for row in matches}
                verdict = "VERIFIED_DEBUG_ELF_DWARF_TU" if (status == "EXACT_EXTENT" and len(tus) == 1
                                                           and all(len(matches) == 1 for matches in rows.values())) else "UNKNOWN"
                if verdict != "UNKNOWN":
                    verified.add(span)
                status_counts[verdict] += 1
                identities.append((role, dso, canonical_sha([role, dso, start, size, aliases]), verdict, size))
                for name in aliases:
                    if not target_symbols[name]:
                        queue[role].append((name, next(iter(tus)) if verdict != "UNKNOWN" else None))
            coverage.append((role, dso, len(group), status_counts["VERIFIED_DEBUG_ELF_DWARF_TU"],
                             status_counts["UNKNOWN"], bsize(spans), bsize(verified),
                             f"{100*bsize(verified)/bsize(spans):.4f}", "NOT_APPLICABLE"))
        cu = providers["C_U"][dso]
        names = {full for _, frame in temporal[dso] for full in frame}
        tus = profile_namespaces(cu, names)
        target_symbols = checked_symbols(release, {name.rsplit(";", 1)[-1] for name in names})
        for full in sorted(names):
            name = full.rsplit(";", 1)[-1]
            status = ("VERIFIED_PROFILE_TU" if full in tus else "UNKNOWN_PROFILE_TU" if ";" in full else "GLOBAL_NO_PREFIX")
            identities.append(("C_U", dso, canonical_sha(["C_U", dso, full]), status, "UNKNOWN"))
            if not target_symbols[name]:
                queue["C_U"].append((name, tus.get(full)))
        coverage.append(("C_U", dso, len(names), "BLOCKED_NO_C_U_MAP", "UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                         f"{len(tus)}/{sum(';' in full for full in names)}"))

        dw = dwarf_index(release["symbols"], {name for cohort in queue.values() for name, _ in cohort},
                         release["source_roots"], inline=True)
        inline[dso] = {}
        for role, cohort in queue.items():
            items = set(cohort)
            inline[dso][role] = {"missing_release_outline": len(items),
                                 "has_exact_name_inline_candidate": sum(bool(dw[name]) for name, _ in items),
                                 "has_same_tu_inline_candidate": sum(tu is not None and any(
                                     row["tu"] == tu for row in dw[name]) for name, tu in items),
                                 "no_verified_training_tu": sum(tu is None for _, tu in items),
                                 "validator_inline_only_receipts": 0, "status": "BLOCKED_RELEASE_MAP"}
    tsv(out/"TRAINING_IDENTITY_MAPPING.tsv", ("training", "dso", "identity_sha256", "status", "known_bytes"), identities)
    tsv(out/"TRAINING_IDENTITY_COVERAGE.tsv", ("training", "dso", "identities", "verified_training_outlines", "unknown_identities",
        "known_training_bytes", "verified_training_bytes", "training_byte_coverage_pct", "native_prefixed_tu"), coverage)
    write_json(out/"REAL_REMEDIATION.json", {"entry": entry_proof, "temporal": temporal_proof,
                                           "inline": inline, "release": "BLOCKED", "orderfiles_generated": 0})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--autofdo-repo", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    main(args.autofdo_repo.resolve(), protected_output(args.out))
