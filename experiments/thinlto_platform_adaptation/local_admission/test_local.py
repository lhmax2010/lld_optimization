#!/usr/bin/env python3
"""Regression gates for the bounded local ThinLTO admission evidence."""
import csv
import json
from pathlib import Path
import unittest
import tempfile

from audit_qb_thinlto import audit_case, trace_commands
from scan_archive import inspect
from stage_optout import stage

HERE = Path(__file__).resolve().parent


class AdmissionTests(unittest.TestCase):
    def test_meson_backend_and_optout(self):
        d = json.loads((HERE / "meson-libdrm/summary.json").read_text())
        enabled, disabled = d["enabled"], d["optout"]
        self.assertEqual((enabled["setup_exit"], enabled["build_exit"]), (0, 0))
        self.assertEqual((disabled["setup_exit"], disabled["build_exit"]), (0, 0))
        self.assertEqual(len(enabled["bitcode_objects"]), 5)
        self.assertEqual(len(enabled["backend_objects"]), 5)
        self.assertEqual(len(disabled["native_objects"]), 5)
        self.assertEqual(disabled["bitcode_objects"], [])
        for variant in ("enabled", "optout"):
            commands = trace_commands(HERE / f"meson-libdrm/{variant}/build.execve.log")
            self.assertTrue(any(p.endswith("ld.lld") for p, _ in commands))

    def test_archive_member_formats(self):
        fixtures = HERE / "archive-audit/fixtures"
        for name, expected in (("native.a", "NATIVE_ELF"), ("bitcode.a", "BITCODE"),
                               ("mixed.a", "MIXED")):
            self.assertEqual(inspect(fixtures / name)["status"], expected)
        self.assertEqual(inspect(fixtures / "native.o")["status"], "NATIVE_ELF")
        self.assertEqual(inspect(fixtures / "bitcode.o")["status"], "BITCODE")
        sample = inspect(HERE / "archive-audit/package-sample/usr/lib/libupb.a")
        self.assertEqual(sample["status"], "NATIVE_ELF")
        self.assertEqual(len(sample["members"]), 61)

    def test_current_unified_inventory_and_optouts(self):
        summary = json.loads((HERE / "archive-audit/summary.json").read_text())
        self.assertEqual(summary["delivered_file_entries"], 2770)
        self.assertEqual(summary["source_packages"], 80)
        with (HERE / "archive-audit/source-packages.csv").open(newline="") as f:
            unified = [x for x in csv.DictReader(f) if x["repo"] == "unified"]
        self.assertEqual(len(unified), 46)
        with (HERE / "OPT_OUT_CONFIG.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 56)
        self.assertEqual(sum(x["patch_status"].startswith("PATCH_READY:") for x in rows), 3)

    def test_spec_optout_one_line_and_macro_effect(self):
        for name in ("lightweight-web-engine", "libphonenumber", "tpk-backend"):
            old = (HERE / "optout_specs/original" / f"{name}.spec").read_text()
            new = (HERE / "optout_specs/candidate" / f"{name}.spec").read_text()
            self.assertEqual(new.replace("%global _lto_disable 1\n", "", 1), old)
            self.assertEqual(new.count("%global _lto_disable 1"), 1)
        enabled = (HERE / "optout_specs/spec-enabled-parse.log").read_text()
        disabled = (HERE / "optout_specs/spec-optout-parse.log").read_text()
        self.assertIn("-flto=thin", enabled)
        self.assertNotIn("-flto=thin", disabled)

    def test_vcs_pinned_optout_patch_generator(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            for name, srpm in (("lightweight-web-engine", "lightweight-web-engine-1.6.0-1.src.rpm"),
                               ("libphonenumber", "libphonenumber-7.0.6-1.src.rpm"),
                               ("tpk-backend", "tpk-backend-1.11.6-1.src.rpm")):
                target = Path(tmp) / f"{name}.patch"
                stage(srpm, HERE / "optout_specs/original" / f"{name}.spec", target)
                reference = HERE / "optout_specs/patches" / f"{name}-thinlto-optout.patch"
                self.assertEqual(target.read_bytes(), reference.read_bytes())
            bad = Path(tmp) / "bad.spec"
            bad.write_text((HERE / "optout_specs/original/libphonenumber.spec").read_text().replace(
                "platform/upstream/libphonenumber#", "platform/upstream/libphonenumber#bad"))
            with self.assertRaises(ValueError):
                stage("libphonenumber-7.0.6-1.src.rpm", bad, Path(tmp) / "bad.patch")

    def test_qb_classifier_and_fail_closed_missing_trace(self):
        result = json.loads((HERE / "qb-audit/selftest-result.json").read_text())
        cases = {x["name"]: x for x in result["cases"]}
        self.assertEqual(cases["libdrm_meson_enabled"]["status"], "THIN_BACKEND_CONFIRMED")
        self.assertEqual(cases["libdrm_meson_optout"]["status"], "NATIVE_ONLY")
        self.assertEqual(cases["existing_explicit_fno_lto"]["status"], "EXPLICIT_OPTOUT")
        self.assertEqual(cases["existing_pipewire_log_only"]["status"], "UNKNOWN")
        self.assertEqual(cases["unchanged_rpm"]["status"], "NOT_REBUILT")
        self.assertEqual(cases["synthetic_failure"]["failure"]["class"], "LINKER")
        self.assertEqual(cases["synthetic_archive_violation"]["promotion_gate"], "BLOCKED")
        manifest = json.loads((HERE / "qb-audit/selftest-manifest.json").read_text())
        case = dict(manifest["cases"][0])
        case["traces"] = ["absent.execve.log"]
        degraded = audit_case(HERE / "qb-audit", case)
        self.assertNotEqual(degraded["status"], "THIN_BACKEND_CONFIRMED")
        self.assertEqual(len(degraded["missing_traces"]), 1)
        wrong_linker = dict(manifest["cases"][0], expected_lld_execve_paths=["/wrong/ld.lld"])
        self.assertNotEqual(audit_case(HERE / "qb-audit", wrong_linker)["status"], "THIN_BACKEND_CONFIRMED")
        missing_log = dict(manifest["cases"][0], build_logs=["absent.buildlog"])
        self.assertEqual(len(audit_case(HERE / "qb-audit", missing_log)["missing_build_logs"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
