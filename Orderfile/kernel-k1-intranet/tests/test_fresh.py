"""Offline tests for fresh input preparation. No GBS invocation or target compilation."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import fresh
import handoff


SPEC = """Name: rpi4-linux-kernel
Version: 6.12.80
Release: 0
Summary: Synthetic fresh packaging fixture
License: GPL-2.0-only
Source0: linux-kernel-%{version}.tar.xz
Source1001: linux-rpi.manifest
""" + "".join(f"BuildRequires: fixture-{index}\n" for index in range(14)) + """
%description
Fixture.

%prep
%setup -q
cp %{SOURCE1001} .

%build
:
"""
CFG = """CONFIG_ARM=y
CONFIG_CC_IS_CLANG=y
CONFIG_LD_IS_LLD=y
CONFIG_CLANG_VERSION=220108
CONFIG_LLD_VERSION=220108
CONFIG_CC_VERSION_TEXT="clang version 22.1.8"
# CONFIG_LTO_CLANG is not set
# CONFIG_LD_DEAD_CODE_DATA_ELIMINATION is not set
"""


class FreshTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="k1-fresh-test-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.reference = self.root / "reference.config"
        self.reference.write_text(CFG)
        self.spec = self.root / "linux-rpi.spec"
        self.spec.write_text(SPEC)
        self.raw = {"guest_llvm": "1", "guest_sdk": "/boot/fixture", "jobs": 4}
        self.seal = {"srpm_payload": {"linux-rpi.spec": handoff.sha(self.spec)}}

    def test_source_spec_uses_fresh_sha_and_preserves_release_recipe(self):
        content = handoff.spec_text("A0", self.spec, ["environment.sh"], self.raw, fresh=self.seal)
        self.assertIn("Source0: linux-kernel-%{version}.tar.xz", content)
        self.assertIn("%setup -q -n rpi4-linux-kernel-6.12.80", content)
        self.assertIn("cp %{SOURCE1001} .", content)
        self.assertEqual(self.spec.read_text(), SPEC)
        with self.assertRaisesRegex(ValueError, "locked spec digest"):
            handoff.spec_text("A0", self.spec, [], self.raw)

    def test_fresh_spec_census_observes_tools_without_building_target_code(self):
        text = handoff.spec_text("A0", self.spec, ["environment.sh"], self.raw, fresh=self.seal, census=True)
        self.assertIn("observe_tools", text)
        self.assertNotIn("linux-kernel-%{version}.tar.xz", text)
        self.assertNotIn("kernel.sh", text)
        self.assertEqual(text.count("BuildRequires:"), 14)
        module = handoff.spec_text("module", None, ["environment.sh"], self.raw, census=True)
        for required in handoff.MODULE_DEPS:
            self.assertIn(required, module)

    def test_git_source_export_uses_exact_pinned_commit(self):
        repo = self.root / "git"
        repo.mkdir()
        handoff.run(["git", "init", "--quiet", repo])
        for name in ("linux-rpi.spec", "linux-rpi.manifest", "baselibs.conf"):
            path = repo / "packaging" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(SPEC if name.endswith(".spec") else name)
        (repo / "test.c").write_text("fixture original\n")
        handoff.run(["git", "-C", repo, "add", "."])
        handoff.run(["git", "-C", repo, "-c", "user.name=K1 Test", "-c", "user.email=k1@localhost",
                     "-c", "commit.gpgsign=false", "commit", "-qm", "fixture"])
        pins = {**handoff.PINS, "kernel_commit": handoff.out(["git", "-C", repo, "rev-parse", "HEAD"])}
        (repo / "test.c").write_text("uncommitted change\n")
        with patch.object(fresh, "PINS", pins):
            packaging = fresh.prepare_native_source(repo, self.root / "out")
        self.assertEqual((packaging / "linux-rpi.spec").read_text(), SPEC)
        with tarfile.open(packaging / fresh.SOURCE_NAME) as archive:
            file = archive.extractfile("rpi4-linux-kernel-6.12.80/test.c")
            self.assertEqual(file.read(), b"fixture original\n")

    def test_src_rpm_uses_source_header_instead_of_arch_tag(self):
        rpm = self.root / "rpi4-linux-kernel-6.12.80-0.src.rpm"
        rpm.touch()
        with patch.object(fresh, "out", return_value="rpi4-linux-kernel-6.12.80-0 1") as query:
            self.assertEqual(fresh.pick_package(self.root, rpm.stem), rpm)
            self.assertIn("%{SOURCEPACKAGE}", query.call_args.args[0][-2])
        with patch.object(fresh, "out", return_value="rpi4-linux-kernel-6.12.80-0 0"):
            with self.assertRaisesRegex(ValueError, "source RPM header"):
                fresh.pick_package(self.root, rpm.stem)

    def test_generated_sdk_config_allows_version_text_only(self):
        actual = self.root / "native.config"
        actual.write_text(CFG.replace('"clang version 22.1.8"', '"vendor clang version 22.1.8"'))
        fresh.require_same_config(self.reference, actual)
        actual.write_text(CFG + "CONFIG_PREEMPT=y\n")
        with self.assertRaisesRegex(ValueError, "CONFIG_PREEMPT"):
            fresh.require_same_config(self.reference, actual)

    def test_actual_cached_rpm_bytes_forge_a_new_snapshot_and_add_sdk(self):
        cache = self.root / "active"
        cache.mkdir()
        dependency = cache / "download.rpm"
        dependency.write_bytes(b"installed fixture bytes")
        sdk = self.root / "derived-sdk.rpm"
        sdk.write_bytes(b"new SDK bytes")
        with patch.object(fresh, "package_id", side_effect=lambda p: {
                dependency: "dep-1-0.armv7l", sdk: "sdk-1-0.armv7l"}[p]), patch.object(fresh, "run") as run:
            output = self.root / "repo"
            fresh.snapshot_rpms([cache], {"dep-1-0.armv7l"}, sdk, output)
            self.assertEqual((output / "dep-1-0.armv7l.rpm").read_bytes(), dependency.read_bytes())
            self.assertEqual((output / "sdk-1-0.armv7l.rpm").read_bytes(), sdk.read_bytes())
            run.assert_called_once_with(["createrepo_c", "--quiet", output])

    def test_missing_or_ambiguous_active_rpm_is_blocked(self):
        cache = self.root / "active"
        cache.mkdir()
        with patch.object(fresh, "package_id", return_value="dep-1-0.armv7l"):
            with self.assertRaisesRegex(ValueError, "cache lacks installed RPM"):
                fresh.snapshot_rpms([cache], {"dep-1-0.armv7l"}, None, self.root / "missing")
            (cache / "one.rpm").write_bytes(b"first")
            (cache / "two.rpm").write_bytes(b"second")
            with self.assertRaisesRegex(ValueError, "ambiguous cached RPM"):
                fresh.snapshot_rpms([cache], {"dep-1-0.armv7l"}, None, self.root / "ambiguous")

    def test_formal_guest_census_rejects_unsealed_provider(self):
        tools = self.root / "tools"
        tools.mkdir()
        offline = self.root / "repo"
        offline.mkdir()
        (tools / "tools.sha256").write_text("".join(f"{'1' * 64}  /fixture/{k}\n" for k in fresh.PROBE_TOOLS))
        (tools / "installed-rpms.txt").write_text("dep-1-0.armv7l\n")
        with self.assertRaisesRegex(ValueError, "outside the sealed repository"):
            fresh.observed_lock(tools, offline)
        (offline / "dep-1-0.armv7l.rpm").touch()
        self.assertEqual(fresh.observed_lock(tools, offline)["installed_rpms"], ["dep-1-0.armv7l"])

    def test_unsealed_or_changed_fresh_inputs_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "prepare-fresh"):
            handoff.fresh_inputs(self.root, {})
        fields = {key: {"path": key, "sha256": "0" * 64} for key in handoff.LOCKED_KEYS}
        seal = {"status": "SEALED", "kernel_commit": handoff.PINS["kernel_commit"], "inputs": fields,
                "guest_locks": {}, "offline_repo": "/fixture/repo", **self.raw}
        path = self.root / "seal.json"
        handoff.put(path, seal)
        config = fresh.seal_config({"build_mode": handoff.FRESH, **self.raw}, seal, path)
        self.assertEqual(handoff.fresh_inputs(self.root, config), seal)
        modified = deepcopy(config)
        modified["source_rpm"]["sha256"] = "1" * 64
        with self.assertRaisesRegex(ValueError, "differs from the sealed inputs"):
            handoff.fresh_inputs(self.root, modified)

    def test_native_and_bootstrap_gbs_commands_use_expected_repo_modes(self):
        cfg = self.root / "gbs.conf"
        cfg.write_text("[general]\nprofile = profile.locked-intranet\n[profile.locked-intranet]\n")
        paths = {"gbs": "/usr/bin/gbs", "offline_repo": self.root / "repo", "buildconf": self.root / "build.conf"}
        commands = []
        for name, offline in (("bootstrap", False), ("native", True)):
            lane = self.root / name
            (lane / "stage/packaging").mkdir(parents=True)
            root = self.root / (name + "-root")
            with patch.object(fresh, "init_package"), patch.object(fresh, "window", return_value=600), \
                 patch.object(fresh, "worker") as worker:
                fresh.run_gbs(lane, root, lane / "stage", cfg, {**self.raw, "gbs_timeout_seconds": 300},
                              paths, fresh.NATIVE, offline=offline, debuginfo=True)
            self.assertTrue((root / "local/sources/locked_intranet/rpi4-linux-kernel-6.12.80-0").is_dir())
            commands.append(worker.call_args.args[0])
        self.assertNotIn("--skip-conf-repos", commands[0])
        self.assertIn("--skip-conf-repos", commands[1])
        self.assertIn(str(paths["buildconf"]), commands[1])
        self.assertNotIn("--disable-debuginfo", commands[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
