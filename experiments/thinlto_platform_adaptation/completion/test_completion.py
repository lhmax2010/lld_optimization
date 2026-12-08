#!/usr/bin/env python3
"""Bounded regression of the three remaining local ThinLTO admissions."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import unittest

HERE = Path(__file__).resolve().parent


class CompletionTests(unittest.TestCase):
    def test_qb_config_identity_and_parser_probe(self):
        identity = json.loads((HERE / "qb-config-identity.json").read_text())
        self.assertEqual(identity["current_master"], "43b4d165fc0cbe62eeaee0a424cfe8ca7369506e")
        self.assertEqual(len(identity["project_configs"]), 2)
        self.assertTrue(all(x["unchanged"] for x in identity["project_configs"]))
        probe = json.loads((HERE / "project-config-probe.json").read_text())
        self.assertFalse(probe["project_config_conditional_lto_disable_emitted"])
        self.assertTrue(probe["defined_zero_still_suppresses_thinlto"])

    def test_current_angle_source_and_links(self):
        d = json.loads((HERE / "angle-link-summary.json").read_text())
        self.assertTrue(d["official_source_primary_match"])
        self.assertEqual(hashlib.sha256((HERE / "raw/angle.spec").read_bytes()).hexdigest(), d["spec_sha256"])
        with gzip.open(HERE / "angle.buildlog.txt.gz", "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), d["log_sha256"])
        self.assertEqual(len(d["final_shared_links"]), 4)
        self.assertTrue(all(x["link_selector"] == "-fuse-ld=gold" for x in d["final_shared_links"]))
        self.assertEqual(d["actual_gold_binary_sha256"], "UNKNOWN_NO_EXECVE_TRACE")

    def test_archive_policy_rejects_arm(self):
        d = json.loads((HERE / "native-archive-policy.json").read_text())
        self.assertEqual(d["certified_optimization"], {"x86_64": "-O3"})
        self.assertEqual(d["arch_rejection"]["exception"], "ValueError")
        self.assertEqual(d["actual_arm_conversion"], "NOT_RUN_UNCERTIFIED")

    def test_four_patches_and_remaining_scope(self):
        with (HERE / "OPT_OUT_CONFIG.reviewed.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 56)
        self.assertEqual(sum(x["patch_status"].startswith("PATCH_READY:") for x in rows), 4)
        self.assertEqual(sum(x["patch_status"] == "SOURCE_SPEC_NOT_STAGED" for x in rows), 52)
        for patch in sorted((HERE / "patches").glob("*.patch")):
            r = subprocess.run(["git", "apply", "--check", str(patch.resolve())],
                               cwd=HERE / "spec_inputs", capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (patch.name, r.stderr))


if __name__ == "__main__":
    unittest.main(verbosity=2)
