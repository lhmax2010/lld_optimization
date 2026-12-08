"""Offline handoff tests. Never compiles or links any ARM code or runs a GBS build."""
from copy import deepcopy
from pathlib import Path
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "guest")]

import handoff
import record
import validate


class Handoff(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory(prefix="k1-offline-")
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)

    def test_wrappers_from_a_relocated_checkout(self):
        relocated = self.root / "relocated kit"
        shutil.copytree(ROOT, relocated)
        commands = ("preflight", "build-kernel", "build-module", "build-temporal-probe", "validate", "collect-results")
        for name in commands:
            file = relocated / (name + ".sh")
            subprocess.run(["bash", "-n", file], check=True)
            result = subprocess.run([file, "--help"], cwd=self.root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--config", result.stdout)
        for path in (relocated / "guest").glob("*.sh"):
            subprocess.run(["bash", "-n", path], check=True)

    def test_rpm_cache_manifest_detects_change_and_extras(self):
        cache = self.root / "approved"
        cache.mkdir()
        file = cache / "fake.rpm"
        file.write_text("SYNTHETIC_TEST_FIXTURE")
        manifest = self.root / "input.sha256"
        manifest.write_text(handoff.sums(handoff.tree(cache)))
        handoff.verify_tree(cache, manifest)
        unexpected = cache / "extra"
        unexpected.write_text("fixture")
        with self.assertRaisesRegex(ValueError, "inventory mismatch"):
            handoff.verify_tree(cache, manifest)
        unexpected.unlink()
        file.write_text("altered")
        with self.assertRaisesRegex(ValueError, "inventory mismatch"):
            handoff.verify_tree(cache, manifest)
        file.unlink()
        file.symlink_to(manifest)
        with self.assertRaisesRegex(ValueError, "symlink"):
            handoff.verify_tree(cache, manifest)

    def test_approved_gbs_flags_and_paths(self):
        paths = {"gbs": Path("/usr/bin/gbs"), "offline_repo": self.root / "offline",
                 "buildconf": self.root / "tizen-build.conf"}
        conf = self.root / "base.conf"
        conf.write_text("[general]\nprofile = profile.locked\n[profile.locked]\nbuildroot = /stale\n")
        actual, profile = handoff.config_profile(conf, self.root)
        self.assertEqual(profile, "locked")
        self.assertNotIn("/stale", actual.read_text())
        argv = handoff.argv_for(paths, actual, profile, self.root / "fresh", ["--define", "_toolchain_override clang"])
        for flag, expected in (("-A", "armv7l"), ("-P", "locked"), ("--threads", "1"),
                               ("--style", "tar"), ("-B", str(self.root / "fresh"))):
            self.assertEqual(argv[argv.index(flag) + 1], expected)
        self.assertIn("--skip-conf-repos", argv)
        self.assertIn(str(paths["offline_repo"]), argv)

    def test_shared_lock_rejects_contention(self):
        first = self.root / "one"
        second = self.root / "two"
        first.touch()
        second.touch()
        with handoff.locks_in_order([first, second]):
            with self.assertRaisesRegex(ValueError, "lock busy"):
                with handoff.locks_in_order([first, second]):
                    self.fail("held lock was acquired twice")
        with handoff.locks_in_order([first, second]):
            pass

    def test_tar_does_not_extract_traversal_or_links(self):
        for idx, entry in enumerate(("../pirate", "./softlink")):
            source = self.root / ("evidence" + str(idx) + ".tar")
            with tarfile.open(source, "w") as archive:
                item = tarfile.TarInfo(entry)
                if idx:
                    item.type = tarfile.SYMTYPE
                    item.linkname = "/etc/passwd"
                archive.addfile(item, io.BytesIO())
            with self.assertRaisesRegex(ValueError, "unsafe"):
                handoff.untar(source, self.root / ("extract" + str(idx)))

    def test_module_patch_applies_with_same_local_names(self):
        p = self.root / "fixture"
        shutil.copytree(ROOT / "fixtures/module", p)
        subprocess.run(["patch", "--quiet", "--batch", "--fuzz=0", "-p1", "-i",
                        ROOT / "fixtures/module-unique.patch"], cwd=p, check=True)
        self.assertIn("k1_left", (p / "left.c").read_text())
        for name in ("left", "right"):
            self.assertIn("static noinline unsigned int k1_local", (p / (name + ".c")).read_text())

    def test_record_actual_link_argv_object_and_generated_hashes(self):
        (self.root / "x.o").write_bytes(b"SYNTHETIC_TEST_FIXTURE: MAIN INPUT")
        (self.root / ".tmp_kallsyms.o").write_bytes(b"SYNTHETIC_TEST_FIXTURE: META")
        (self.root / "script.lds").write_text("SYNTHETIC_TEST_FIXTURE")
        (self.root / "actual.order").write_text("first\nsecond\n")
        (self.root / ".x.o.cmd").write_text("locked")
        dest = self.root / "links"
        dest.mkdir()
        ar = shutil.which("ar")
        ld = Path(shutil.which("true"))
        subprocess.run([ar, "crT", "vmlinux.a", "x.o"], cwd=self.root, check=True)
        argv = [str(ld), "--script=script.lds", "--symbol-ordering-file=actual.order",
                "-o", "vmlinux", "vmlinux.a", ".tmp_kallsyms.o"]
        old = Path.cwd()
        try:
            os.chdir(self.root)
            with patch.dict(os.environ, {"K1_AR": ar, "K1_LD_SHA": handoff.sha(ld)}):
                record.record(dest, argv)
        finally:
            os.chdir(old)
        result = handoff.read(dest / "link-vmlinux.json")
        self.assertEqual(result["compiled"]["vmlinux.a"]["members"], [{"member": "x.o",
                         "sha256": handoff.sha(self.root / "x.o"), "cmd_sha256": handoff.sha(self.root / ".x.o.cmd")}])
        self.assertEqual(result["generated"][".tmp_kallsyms.o"], handoff.sha(self.root / ".tmp_kallsyms.o"))
        self.assertEqual(result["order_sha256"], handoff.sha(self.root / "actual.order"))

    def test_normal_link_hook_rejects_wrong_context(self):
        p = self.root / "script.sh"
        p.write_text('#!/bin/sh\nvmlinux_link()\n{\n\t${ld} ${ldflags} -o ${output}\n}\n')
        record.insert(p)
        subprocess.run(["sh", "-n", p], check=True)
        self.assertIn('k1_record_ld ${ld} ${ldflags}', p.read_text())
        with self.assertRaisesRegex(ValueError, "unexpected"):
            record.insert(p)

    def test_closure_changes_fail_but_address_metadata_can_change(self):
        base = {"cwd": "/fixture", "compiled": {"lib/a.o": {"sha256": "test"}},
                "script_sha256": "test", "argv": ["ld", "-o", "vmlinux", ".tmp_vmlinux1.kallsyms.o"],
                "generated": {".tmp_vmlinux1.kallsyms.o": "test"}}
        a1 = {"links": {"vmlinux": base}, "initcalls": ["test"], "protected": {".init.text": {"kind": 1, "flags": 6}}}
        matrix = {name: deepcopy(a1) for name in ("A1", "AB", "BA")}
        matrix["AB"]["links"]["vmlinux"]["argv"].extend(["--symbol-ordering-file=/fixture/order"])
        matrix["AB"]["links"]["vmlinux"]["argv"][3] = ".tmp_vmlinux2.kallsyms.o"
        validate.compare_matrix(matrix)
        matrix["BA"]["links"]["vmlinux"]["compiled"]["lib/a.o"]["sha256"] = "different"
        with self.assertRaisesRegex(ValueError, "closure"):
            validate.compare_matrix(matrix)
        matrix["BA"] = deepcopy(a1)
        matrix["BA"]["links"]["vmlinux"]["argv"].append("--different")
        with self.assertRaisesRegex(ValueError, "argument changed"):
            validate.compare_matrix(matrix)

    def test_link_gate_requires_all_passes_and_the_exact_order_hash(self):
        arm = self.root / "AB"
        links = arm / "links"
        links.mkdir(parents=True)
        (arm / "requested.order").write_bytes((ROOT / "fixtures/K-AB.order").read_bytes())
        (arm / "vmlinux.lds").write_text("SYNTHETIC_TEST_FIXTURE")
        (arm / "kbuild.log").write_text("fixture log")
        meta = ("init/version-timestamp.o", ".tmp_vmlinux0.kallsyms.o")
        for pass_name in (".tmp_vmlinux1", ".tmp_vmlinux2", "vmlinux"):
            stage = links / "generated" / pass_name
            (stage / "init").mkdir(parents=True)
            hashes = {}
            for path in meta:
                (stage / path).write_text("fixture")
                hashes[path] = handoff.sha(stage / path)
            (links / (pass_name + ".map")).touch()
            handoff.put(links / ("link-" + pass_name + ".json"), {
                "argv": ["ld.lld", "--symbol-ordering-file=" + str(arm / "requested.order"), "-o", pass_name],
                "generated": hashes, "script_sha256": handoff.sha(arm / "vmlinux.lds"),
                "order_sha256": handoff.sha(arm / "requested.order")})
        self.assertEqual(len(validate.inspect_links(arm, "AB")), 3)
        record_path = links / "link-.tmp_vmlinux2.json"
        data = handoff.read(record_path)
        data["order_sha256"] = "wrong"
        handoff.put(record_path, data)
        with self.assertRaisesRegex(ValueError, "Orderfile argv or digest"):
            validate.inspect_links(arm, "AB")
        record_path.unlink()
        with self.assertRaisesRegex(ValueError, "missing Kbuild passes"):
            validate.inspect_links(arm, "AB")

    def test_prel31_wrap_sign_and_positive(self):
        self.assertEqual(validate.prel31(0x7ffffffe, 0x8000), 0x7ffe)
        self.assertEqual(validate.prel31(0x80000010, 0x8000), 0x8010)
        self.assertEqual(validate.prel31(0x7fffffff, 0), 0xffffffff)

    def test_redaction_removes_all_internal_fields(self):
        output = self.root / "results"
        output.mkdir()
        lane = output / "case-module"
        lane.mkdir()
        (lane / "gbs.log").write_text("/private/internal ADDRESS_FIXTURE")
        handoff.put(lane / "VALIDATION.json", {"private": "/nonpublic/path", "public": {
                    "same_binary": True, "unreviewed": "INTERNAL_FIXTURE_DATA"}})
        (lane / "SHA256SUMS").write_text(handoff.sums(handoff.tree(lane)))
        archive = self.root / "export"
        handoff.collect(output, "case", archive)
        redacted = (archive / "KERNEL_K1_REDACTED_SUMMARY.json").read_text()
        self.assertNotIn("internal", redacted.lower())
        self.assertNotIn("nonpublic", redacted)
        self.assertEqual(json.loads(redacted)["lanes"]["module"]["same_binary"], True)
        self.assertEqual(json.loads(redacted)["lanes"]["A0"]["status"], "NOT_EXECUTED")
        with tarfile.open(archive / "KERNEL_K1_INTERNAL_EVIDENCE.tar") as evidence:
            self.assertIn("module/gbs.log", evidence.getnames())


if __name__ == "__main__":
    unittest.main(verbosity=2)
