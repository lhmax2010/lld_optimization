#!/usr/bin/env python3
"""Generate current-snapshot spec opt-outs and the exact QB handoff list."""
import csv
import difflib
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "archive-audit/source-packages.csv"
OUT = HERE / "optout_specs"
KNOWN = {
    "lightweight-web-engine": ("lightweight-web-engine.spec", "lightweight-web-engine-1.6.0-1.src.rpm", "ABI_WEAK_EXPORT_AND_EXISTING_FNO_LTO"),
    "libphonenumber": ("libphonenumber.spec", "libphonenumber-7.0.6-1.src.rpm", "ABI_WEAK_EXPORT"),
    "tpk-backend": ("tpk-backend.spec", "tpk-backend-1.11.6-1.src.rpm", "EXISTING_FULL_LTO_PRESERVE"),
}


def insert_optout(text, expected_name, expected_vcs=None):
    name = re.search(r"^Name:\s*(\S+)\s*$", text, re.M)
    vcs = re.search(r"^VCS:\s*(\S+)\s*$", text, re.M)
    assert name and name.group(1) == expected_name, (expected_name, name.group(1) if name else None)
    assert vcs and (expected_vcs is None or vcs.group(1) == expected_vcs), (expected_name, vcs)
    assert "_lto_disable" not in text
    anchor = vcs.group(0) + "\n"
    assert text.count(anchor) == 1
    result = text.replace(anchor, anchor + "%global _lto_disable 1\n", 1)
    assert result.replace("%global _lto_disable 1\n", "", 1) == text
    return result, vcs.group(1)


def main():
    (OUT / "candidate").mkdir(parents=True, exist_ok=True)
    (OUT / "patches").mkdir(parents=True, exist_ok=True)
    identities = {}
    for name, (specname, srpm, reason) in KNOWN.items():
        path = OUT / "original" / specname
        original = path.read_text()
        candidate, vcs = insert_optout(original, name)
        (OUT / "candidate" / specname).write_text(candidate)
        patch = "".join(difflib.unified_diff(
            original.splitlines(keepends=True), candidate.splitlines(keepends=True),
            fromfile="a/" + specname, tofile="b/" + specname))
        (OUT / "patches" / (name + "-thinlto-optout.patch")).write_text(patch)
        identities[name] = {"vcs": vcs, "reason": reason,
                            "original_sha256": hashlib.sha256(original.encode()).hexdigest(),
                            "candidate_sha256": hashlib.sha256(candidate.encode()).hexdigest()}
    (OUT / "identities.json").write_text(json.dumps(identities, indent=2) + "\n")
    rows = []
    with SOURCES.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["repo"] != "unified":
                continue  # Base project switch remains off.
            name = r["source_rpm"].rsplit(".src.rpm", 1)[0]
            rows.append({"scope": "Unified ARMv7l", "source_rpm": r["source_rpm"],
                         "vcs": r["vcs"], "delivery_rpms": r["rpm_names"],
                         "reason": "DELIVERS_STATIC_ARCHIVE_OR_OBJECT",
                         "implementation": "source spec: %global _lto_disable 1",
                         "patch_status": "SOURCE_SPEC_NOT_STAGED",
                         "restore_when": "native archive delivery or compatible archive consumer contract proven"})
    for name, (specname, srpm, reason) in KNOWN.items():
        rows.append({"scope": "Unified ARMv7l", "source_rpm": srpm,
                     "vcs": identities[name]["vcs"], "delivery_rpms": name,
                     "reason": reason, "implementation": "source spec: %global _lto_disable 1",
                     "patch_status": "PATCH_READY:" + str((OUT / "patches" / (name + "-thinlto-optout.patch")).relative_to(HERE)),
                     "restore_when": ("original Full LTO contract and CMake build variants reviewed" if name == "tpk-backend"
                                      else "owner ABI contract and matched consumer/functional checks pass")})
    by_source = {r["source_rpm"]: r for r in rows}
    with (OUT / "legacy-flags.csv").open(newline="") as f:
        for legacy in csv.DictReader(f):
            srpm = legacy["current_1247737_source_rpm"]
            if srpm == "NOT_IN_CURRENT_UNIFIED_ARMV7L":
                continue
            reason = "HISTORICAL_EXPLICIT_FNO_LTO" if legacy["flag"] == "-fno-lto" else "HISTORICAL_FULL_LTO"
            if srpm in by_source:
                by_source[srpm]["reason"] += ";" + reason
                continue
            row = {"scope": "Unified ARMv7l", "source_rpm": srpm,
                   "vcs": legacy["current_1247737_vcs"], "delivery_rpms": legacy["package"],
                   "reason": reason, "implementation": "source spec: %global _lto_disable 1",
                   "patch_status": "SOURCE_SPEC_NOT_STAGED",
                   "restore_when": "current source flag order and owner intent reviewed"}
            rows.append(row); by_source[srpm] = row
    # QB 1246357 angle link commands used g++ with -fuse-ld=gold. The current
    # source is still in Unified; the future link path must be rechecked.
    rows.append({"scope": "Unified ARMv7l", "source_rpm": "angle-2.1-1.src.rpm",
                 "vcs": "platform/upstream/angle#f2bdc8655536088e3003ac1537b3bed3fcdbd23f",
                 "delivery_rpms": "angle", "reason": "HISTORICAL_GCC_GOLD_LINK_PATH",
                 "implementation": "existing Clang/GCC isolation; spec opt-out if Clang bitcode enters gold link",
                 "patch_status": "CURRENT_FINAL_LINK_UNVERIFIED",
                 "restore_when": "prove all final links use compatible LLD or remain native GCC"})
    rows.sort(key=lambda r: (r["reason"], r["source_rpm"]))
    with (HERE / "OPT_OUT_CONFIG.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    print(json.dumps({"optout_rows": len(rows), "patch_ready": len(KNOWN),
                      "source_specs_pending_or_link_unverified": len(rows) - len(KNOWN)}))


if __name__ == "__main__":
    main()
