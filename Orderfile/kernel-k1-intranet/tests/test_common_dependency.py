"""Offline regression tests for v2 Common verification and setup."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import handoff
import setup
import validate


SOURCES = {
    "workflow/generic/provenance.py": b"def need(*args): pass\n",
    "workflow/vendor/validator/elf.py": b"class ELF: pass\n",
    "workflow/vendor/validator/layout.py": b"def parse_map(*args): pass\n",
}


class CommonDependencyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="k1-common-test-")
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.original = self.base / "original"
        self.published = self.base / "published"
        self.prefix = "Orderfile/kernel-k1-common"
        self.make_repo(self.original, "")
        self.make_repo(self.published, self.prefix)
        self.pins = deepcopy(handoff.PINS)
        self.pins["common_commit"] = self.git(self.original, "rev-parse", "HEAD")
        self.pins["common_delivery"].update(commit=self.git(self.published, "rev-parse", "HEAD"),
                                            repository=str(self.published))
        self.pins["common_files"] = {name: hashlib.sha256(data).hexdigest() for name, data in SOURCES.items()}
        for target in (handoff, setup):
            active = patch.object(target, "PINS", self.pins)
            active.start()
            self.addCleanup(active.stop)

    @staticmethod
    def git(path, *argv):
        return subprocess.check_output(["git", "-C", str(path), *argv], text=True).strip()

    def make_repo(self, path, prefix):
        path.mkdir()
        self.git(path, "init", "--quiet", "--initial-branch=delivery/kernel-k1-common")
        for name, data in SOURCES.items():
            file = path / prefix / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        self.git(path, "add", ".")
        self.commit(path, "synthetic test fixture")

    def commit(self, path, message):
        self.git(path, "-c", "user.name=K1 Test", "-c", "user.email=k1@localhost",
                 "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", message)

    def test_content_receipt_does_not_claim_original_commit_verified(self):
        dependency = handoff.admit_common(self.published, handoff.CONTENT_COMMON)
        self.assertEqual(dependency.sources, SOURCES)
        self.assertEqual(dependency.receipt["verified_checkout_commit"], self.pins["common_delivery"]["commit"])
        self.assertEqual(dependency.receipt["source_commit_record"], self.pins["common_commit"])
        self.assertIs(dependency.receipt["original_git_identity_verified"], False)

    def test_strict_original_commit_and_default_mode(self):
        dependency = handoff.admit_common(self.original)
        self.assertEqual(dependency.sources, SOURCES)
        self.assertIs(dependency.receipt["original_git_identity_verified"], True)
        self.assertEqual(dependency.receipt["verified_checkout_commit"], self.pins["common_commit"])

    def test_modes_cannot_substitute_for_one_another(self):
        with self.assertRaisesRegex(ValueError, "wrong Common checkout HEAD"):
            handoff.admit_common(self.published, handoff.STRICT_COMMON)
        with self.assertRaisesRegex(ValueError, "wrong Common checkout HEAD"):
            handoff.admit_common(self.original, handoff.CONTENT_COMMON)

    def test_same_bytes_at_another_commit_are_rejected(self):
        self.commit(self.published, "different HEAD with identical source")
        with self.assertRaisesRegex(ValueError, "wrong Common checkout HEAD"):
            handoff.admit_common(self.published, handoff.CONTENT_COMMON)

    def test_wrong_pinned_digest_is_rejected(self):
        self.pins["common_files"]["workflow/generic/provenance.py"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Common content mismatch"):
            handoff.admit_common(self.published, handoff.CONTENT_COMMON)

    def test_missing_and_symlinked_sources_are_rejected(self):
        name = "workflow/generic/provenance.py"
        file = self.published / self.prefix / name
        file.unlink()
        with self.assertRaisesRegex(ValueError, "missing or symlinked"):
            handoff.admit_common(self.published, handoff.CONTENT_COMMON)
        file.symlink_to(self.original / name)
        with self.assertRaisesRegex(ValueError, "missing or symlinked"):
            handoff.admit_common(self.published, handoff.CONTENT_COMMON)

    def test_validate_rechecks_bytes_before_use(self):
        admitted = handoff.admit_common(self.published, handoff.CONTENT_COMMON)
        (self.published / self.prefix / "workflow/vendor/validator/elf.py").write_text("# modified\n")
        with patch.object(validate, "inspect") as inspect:
            with self.assertRaisesRegex(ValueError, "Common content mismatch"):
                validate.validate("A0", self.base, admitted)
            inspect.assert_not_called()

    def test_validator_loads_verified_code_and_restores_previous_imports(self):
        dependency = handoff.admit_common(self.published, handoff.CONTENT_COMMON)
        previous = ModuleType("elf")

        def inspect(_mode, _root):
            from elf import ELF
            self.assertTrue(callable(ELF))
            self.assertIsNot(sys.modules["elf"], previous)
            return {"public": {}}

        with patch.dict(sys.modules, {"elf": previous}), patch.object(validate, "inspect", inspect):
            result = validate.validate("A0", self.base, dependency)
            self.assertEqual(result["common_dependency"], dependency.receipt)
            self.assertIs(sys.modules["elf"], previous)

    def test_legacy_and_new_results_cannot_claim_the_wrong_mode(self):
        content = handoff.admit_common(self.published, handoff.CONTENT_COMMON)
        strict = handoff.admit_common(self.original)
        old_pins = {key: value for key, value in self.pins.items() if key != "common_delivery"}
        handoff.require_common_receipt({"common_dependency": content.receipt}, content)
        handoff.require_common_receipt({"pinned_baselines": old_pins}, strict)
        for inputs, admission in (
            ({"common_dependency": content.receipt}, strict),
            ({"pinned_baselines": old_pins}, content),
            ({"pinned_baselines": self.pins}, strict),
        ):
            with self.assertRaisesRegex(ValueError, "result Common dependency differs|legacy result requires"):
                handoff.require_common_receipt(inputs, admission)

    def test_fresh_setup_clones_content_and_initializes_configuration(self):
        work = self.base / "work"
        config, dependency = setup.setup(work, "handoff.json", None, None, None)
        self.assertEqual(dependency.checkout, work / "common-delivery")
        self.assertEqual(self.git(dependency.checkout, "remote", "get-url", "--push", "origin"), "/dev/null")
        self.assertEqual(handoff.read(config)["common_dependency_mode"], handoff.CONTENT_COMMON)
        self.assertEqual(handoff.read(config)["common_checkout"], "common-delivery")
        raw = handoff.read(config)
        raw["jobs"] = 7
        config.write_text(json.dumps(raw))
        before = config.read_bytes()
        setup.setup(work, "handoff.json", None, None, None)
        self.assertEqual(config.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, "cannot be changed"):
            setup.setup(work, "handoff.json", None, handoff.STRICT_COMMON, None)

    def test_failed_clone_admission_does_not_publish_checkout_or_config(self):
        self.commit(self.published, "unexpected Common delivery tip")
        work = self.base / "work"
        with self.assertRaisesRegex(ValueError, "wrong Common checkout HEAD"):
            setup.setup(work, "handoff.json", None, None, None)
        self.assertFalse((work / "handoff.json").exists())
        self.assertFalse((work / "common-delivery").exists())

    def test_upgrade_keeps_old_config_and_changes_only_common_settings(self):
        work = self.base / "work"
        work.mkdir()
        old = work / "handoff.json"
        old.write_text('{"jobs":7,"common_checkout":"inputs/common-git"}\n')
        before = old.read_bytes()
        new, _ = setup.setup(work, "handoff-v2.json", "handoff.json", None, None)
        self.assertEqual(handoff.read(new), {"jobs": 7, "common_checkout": "common-delivery",
                                             "common_dependency_mode": handoff.CONTENT_COMMON, "build_mode": handoff.FRESH})
        self.assertEqual(old.read_bytes(), before)

    def test_strict_setup_with_an_existing_original_checkout(self):
        work = self.base / "work"
        config, dep = setup.setup(work, "handoff.json", None, handoff.STRICT_COMMON, str(self.original))
        self.assertEqual(handoff.read(config)["common_dependency_mode"], handoff.STRICT_COMMON)
        self.assertIs(dep.receipt["original_git_identity_verified"], True)

    def test_handoff_validate_uses_the_selected_mode(self):
        work = self.base / "work"
        work.mkdir()
        output = work / "results"
        output.mkdir()
        config = work / "handoff.json"
        data = {"output": str(output), "common_checkout": str(self.published),
                "common_dependency_mode": handoff.CONTENT_COMMON}
        config.write_text(json.dumps(data))
        dependency = handoff.admit_common(self.published, handoff.CONTENT_COMMON)
        lane = output / "k1-A0"
        lane.mkdir()
        handoff.put(lane / "INPUTS.json", {
            "gbs_version": "fixture", "immutable_inputs": {}, "guest_locks": {},
            "handoff_sha256": "fixture", "pinned_baselines": self.pins, "common_dependency": dependency.receipt,
        })
        (lane / "SHA256SUMS").write_text(handoff.sums(handoff.tree(lane)))
        with patch.object(sys, "argv", ["handoff.py", "validate", "--config", str(config)]), \
             patch.object(validate, "inspect", return_value={"public": {"scope": "fixture"}}) as inspect, \
             redirect_stdout(io.StringIO()):
            handoff.main()
            inspect.assert_called_once()
        data["common_dependency_mode"] = handoff.STRICT_COMMON
        config.write_text(json.dumps(data))
        with patch.object(sys, "argv", ["handoff.py", "validate", "--config", str(config)]):
            with self.assertRaisesRegex(ValueError, "wrong Common checkout HEAD"):
                handoff.main()


if __name__ == "__main__":
    unittest.main(verbosity=2)
