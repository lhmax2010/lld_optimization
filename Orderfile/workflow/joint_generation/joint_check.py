#!/usr/bin/env python3
"""Compare completed Generator receipts against the common joint Release and matched factors."""
import argparse
import re
from pathlib import Path

from shared import DSOS, read_json, require


def check(receipts):
    partner = {"J1": "ENTRY_NON_AUTOFDO", "J2": "ENTRY_AUTOFDO", "J8": "AS_PREREGISTERED"}
    generation = {"J3": "ENTRY_NON_AUTOFDO", "J4": "ENTRY_AUTOFDO", "J5": "ENTRY_NON_AUTOFDO",
                  "J6": "ENTRY_AUTOFDO", "J7": "NATIVE_TEMPORAL"}
    arms, release, matched = set(), set(), {}
    for receipt in receipts:
        arm = receipt["arm"]
        require(arm in generation.keys() | partner.keys() and arm not in arms, "unexpected or repeated joint arm")
        arms.add(arm)
        family = receipt["training_family"]
        require(family == (generation | partner)[arm] or arm == "J8", "wrong collector family")
        digest = receipt["joint_closure_sha256"]
        require(re.fullmatch(r"[0-9a-f]{64}", digest), "unverified shared Release closure")
        release.add(digest)
        if arm == "J8":
            continue
        require(set(receipt["orders"]) == set(DSOS), "joint order receipt missing a DSO")
        keys = ("generator_input_sha256", "projection_policy_sha256")
        values = {dso: tuple(receipt["orders"][dso][key] for key in keys) for dso in DSOS}
        require(all(re.fullmatch(r"[0-9a-f]{64}", sha) for fields in values.values() for sha in fields),
                "missing verified trace or projection digest")
        require(family not in matched or matched[family] == values, "joint factor input or projection differs")
        matched[family] = values
    require(len(release) == 1, "joint arms differ in A-DEF Release closure")
    return sorted(arms)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipts", type=Path, nargs="+")
    args = p.parse_args()
    try:
        print("CONSISTENT:", ", ".join(check([read_json(path) for path in args.receipts])))
    except (ValueError, KeyError, OSError) as exc:
        raise SystemExit(f"BLOCKED: {exc}") from exc
