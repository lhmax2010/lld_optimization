"""Host-only tests for the precise guest exception and the mandatory worker recheck."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from guest_checks import DEFERRED, classify_verify, sdk_digest_rows, verify_sdk, verify_sources
from sdk_host_check import verify_sdk_on_host
from build import (artifacts_sdk, build, completion_receipt, confirm_completed, finish,
                   LEGACY_MANIFEST, main, RESUME_MANIFEST)
from evidence import summarize
from sdk_host_check import archive_buildconf
from support import sha, tree, write


SDK = "/usr/src/test-sdk"
BODIES = {SDK + "/" + name: ("test body for " + name).encode() for name in DEFERRED}
HEADER = ("arm-rpi4-linux-kernel-devel-6.12.80-0.armv7l\n8\n" +
          "".join(path + "\t" + hashlib.sha256(body).hexdigest() + "\n" for path, body in BODIES.items())).encode()
EXPECTED = sdk_digest_rows(HEADER, SDK)
DIAGNOSTICS = "".join("..?......    " + path + "\n" for path in BODIES)
SDK_HEADER = HEADER + "".join(f"{SDK}/{name}\t{'c'*64}\n" for name in
                              ("Makefile", "Module.symvers", "include/config/auto.conf")).encode()
SDK_NEVRA = SDK_HEADER.splitlines()[0].decode()


def receipt(stdout=DIAGNOSTICS, returncode=1, deferred=None, status="PENDING_HOST"):
    return {"stdout": stdout, "stderr": "", "returncode": returncode,
            "deferred": sorted(EXPECTED) if deferred is None else deferred, "status": status}


class VerifySyntaxTests(unittest.TestCase):
    def test_clean_and_three_exact_digest_read_failures(self):
        self.assertEqual(classify_verify(0, "", "", EXPECTED), [])
        self.assertEqual(classify_verify(1, DIAGNOSTICS, "", EXPECTED), sorted(EXPECTED))
        path = next(iter(BODIES))
        self.assertEqual(classify_verify(1, "..?......  c " + path + "\n", "", EXPECTED), [path])

    def test_wrong_digest_modes_unexpected_stderr_missing_unknown_and_duplicate_fail(self):
        bad = [DIAGNOSTICS.replace("..?......", mark, 1) for mark in
               ("..5......", ".M?......", "..?....T.", "..?.....?", "...?.....", "missing  ")]
        bad += [DIAGNOSTICS + DIAGNOSTICS, DIAGNOSTICS.replace(SDK, "/usr/src/other-sdk", 1),
                DIAGNOSTICS.replace(SDK + "/", "", 1), DIAGNOSTICS + "unexpected\n", DIAGNOSTICS.rstrip("\n")]
        for stdout in bad:
            with self.subTest(stdout=stdout), self.assertRaises(ValueError):
                classify_verify(1, stdout, "", EXPECTED)
        for code, stdout, stderr in ((1, "", ""), (2, DIAGNOSTICS, ""), (-9, DIAGNOSTICS, ""),
                                     (0, DIAGNOSTICS, ""), (1, DIAGNOSTICS, "rpmdb error")):
            with self.subTest(code=code, stderr=stderr), self.assertRaises(ValueError):
                classify_verify(code, stdout, stderr, EXPECTED)

    def test_no_missing_invalid_or_unsupported_digest_from_header(self):
        for bad in ({}, sdk_digest_rows(HEADER.replace(b"\n8\n", b"\n99\n"), SDK),
                    sdk_digest_rows(HEADER.replace(next(iter(EXPECTED.values()))["digest"].encode(), b"(none)"), SDK)):
            with self.assertRaises(ValueError):
                classify_verify(1, DIAGNOSTICS, "", bad)
        with self.assertRaises(ValueError):
            sdk_digest_rows(HEADER + HEADER.splitlines(keepends=True)[2], SDK)

    def test_guest_keeps_full_rpm_check_and_binds_header(self):
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / "sdk-query.txt").write_text("locked query format")
            (directory / "sdk-header.sha256").write_text(hashlib.sha256(HEADER).hexdigest() + "\n")
            results = [SimpleNamespace(stdout=HEADER, stderr=b""),
                       SimpleNamespace(returncode=1, stdout=DIAGNOSTICS.encode(), stderr=b"")]
            with patch("guest_checks.subprocess.run", side_effect=results) as rpm, patch("sys.stdout"):
                verify_sdk(directory, SDK, directory)
            self.assertEqual(rpm.call_args_list[1][0][0],
                             ["rpm", "-V", "--nodeps", "--noscripts", "arm-rpi4-linux-kernel-devel"])
            self.assertEqual(json.loads((directory / "sdk-rpm-verify.json").read_text()), receipt())
            with patch("guest_checks.subprocess.run", return_value=SimpleNamespace(stdout=HEADER+b"x", stderr=b"")) as rpm:
                with self.assertRaisesRegex(ValueError, "installed SDK header"):
                    verify_sdk(directory, SDK, directory)
                self.assertEqual(rpm.call_count, 1)


class HostDigestTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        self.worker = base / "local/BUILD-ROOTS/scratch.armv7l.0"
        self.evidence = base / "evidence"
        self.evidence.mkdir()
        self.guest = self.evidence / "sdk-rpm-verify.json"
        self.guest.write_text(json.dumps(receipt()))
        self.sdk = {"guest_sdk": SDK, "rpm_sha256": "a"*64, "header_sha256": "b"*64, "recheck_digests": EXPECTED}
        for path, body in BODIES.items():
            host = self.worker / path[1:]
            host.parent.mkdir(parents=True, exist_ok=True)
            host.write_bytes(body)

    def verify(self, **options):
        return verify_sdk_on_host(self.sdk, self.evidence, self.worker, **options)

    def test_all_three_actual_worker_files_are_read_and_matched(self):
        result = self.verify()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["method"], "HOST_READ_ONLY")
        self.assertEqual(set(result["host_checked"]), EXPECTED.keys())
        self.assertEqual(result["sdk_rpm_sha256"], self.sdk["rpm_sha256"])

    def test_present_same_size_wrong_bytes_then_missing_both_fail(self):
        path = self.worker / (SDK[1:] + "/.config.old")
        path.write_bytes(b"x" * path.stat().st_size)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.verify()
        path.unlink()
        with self.assertRaisesRegex(ValueError, "unable to read"):
            self.verify()

    def test_symlink_escape_file_and_parent_fail_even_with_matching_bytes(self):
        path = self.worker / (SDK[1:] + "/.config.old")
        actual = self.evidence / "outside"
        path.rename(actual)
        path.symlink_to(actual)
        with self.assertRaisesRegex(ValueError, "unable to read"):
            self.verify()
        path.unlink()
        actual.rename(path)
        directory = path.parent
        outside = self.evidence / "outside-dir"
        directory.rename(outside)
        directory.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "unable to read"):
            self.verify()

    def test_guest_clean_does_not_require_host_privileges(self):
        self.guest.write_text(json.dumps(receipt("", 0, [], "GUEST_COMPLETE")))
        with patch("sdk_host_check.subprocess.run") as child:
            self.assertEqual(self.verify(use_sudo=True)["method"], "GUEST_RPM_VERIFY")
            child.assert_not_called()

    def test_wrong_or_missing_receipt_fails_before_reading_worker(self):
        for changed in (receipt(deferred=[]), receipt(status="PASS"), receipt(returncode=0)):
            self.guest.write_text(json.dumps(changed))
            with patch("sdk_host_check.subprocess.run") as child, self.assertRaises(ValueError):
                self.verify()
            child.assert_not_called()
        self.guest.unlink()
        with self.assertRaises(FileNotFoundError):
            self.verify()

    def test_privileged_read_is_explicit_noninteractive_and_errors_fail_closed(self):
        with patch("sdk_host_check.subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "sudo denied")) as child:
            with self.assertRaisesRegex(ValueError, "unable to read"):
                self.verify(use_sudo=True)
        argv = child.call_args[0][0]
        self.assertEqual(argv[:7], ["/usr/bin/sudo", "-n", "--", "/usr/bin/python3", "-I", "-S", "-c"])
        self.assertTrue(Path(argv[-1]).is_relative_to(self.worker))

    def test_build_publication_requires_the_actual_host_hash_gate(self):
        # Fake only the external GBS worker and the unrelated module inspection.
        root = self.worker.parents[2]
        sdk_rpm = root / "locked-sdk.rpm"
        sdk_rpm.write_bytes(b"fixture")
        sdk = {**self.sdk, "nevra": "fixture", "rpm_sha256": sha(sdk_rpm)}
        stage_dir = root / "k1-probe/source"
        args = SimpleNamespace(mode="module", jobs=1, timeout=30, sdk_host_sudo=False, host_archive_sudo=False)
        (self.worker / "fixture.conf").write_text("fixture")
        nvr = "orderfile-k1-module-6.12.80-0"
        name = nvr + ".armv7l"
        candidate = root / "local/repos/fixture/armv7l/RPMS" / (name + ".rpm")
        candidate.parent.mkdir(parents=True)
        candidate.write_bytes(b"fixture")
        (self.evidence / "sdk-header.sha256").write_text(sdk["header_sha256"] + "\n")

        def stage_inputs(*unused):
            (stage_dir / "packaging").mkdir(parents=True)
            (stage_dir / "packaging/k1.spec").write_text("fixture")
            shutil.copytree(stage_dir / "packaging", root / "local/sources/fixture" / nvr)
            return stage_dir, nvr, [], tree(stage_dir / "packaging")

        def execute_worker(argv, cwd, log, timeout):
            log.write_text("synthetic worker")

        def configure(source, work):
            effective = work / "gbs.conf"
            shutil.copyfile(source, effective)
            return effective, "fixture"

        with (patch("build.config_profile", side_effect=configure),
              patch("build.stage", side_effect=stage_inputs),
              patch("build.run"), patch("build.out", return_value=name), patch("build.run_worker", side_effect=execute_worker) as run_gbs,
              patch("build.source_identity", return_value={}), patch("build.rpm_extract"),
              patch("build.untar", side_effect=lambda source, destination: shutil.copytree(self.evidence, destination)),
              patch("build.check_sources"), patch("build.inspect_module", return_value={}) as validate):
            bad = self.worker / (SDK[1:] + "/.config.old")
            bad.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                build(args, root, root, sdk_rpm, sdk_rpm, sdk, {}, sdk_rpm)
            self.assertFalse((root / "result").exists())
            validate.assert_not_called()
            bad.write_bytes(BODIES[SDK + "/.config.old"])
            self.assertEqual(finish(args, root, "fixture", sdk_rpm, sdk, {})["status"], "PASS")
            run_gbs.assert_called_once()
            self.assertEqual(json.loads((root / "result/VALIDATION.json").read_text())["sdk_integrity"]["status"], "PASS")


class ArchivePermissionTests(unittest.TestCase):
    def test_unreadable_buildconf_requires_authorized_read_and_preserves_bytes(self):
        with TemporaryDirectory() as folder:
            worker = Path(folder) / "BUILD-ROOTS/scratch.armv7l.0"
            worker.mkdir(parents=True)
            file = worker / "fixture.conf"
            content = b"Macro: fixture\n\xff\n"
            file.write_bytes(content)
            if os.geteuid() == 0:
                self.skipTest("the test requires an ordinary host user")
            file.chmod(0)
            with self.assertRaisesRegex(ValueError, "unable to read effective GBS buildconf"):
                archive_buildconf(worker, "fixture", Path(folder) / "denied")
            real_run = subprocess.run

            def simulate_authorized_read(argv, **options):
                if argv[0] != "/usr/bin/sudo":
                    return real_run(argv, **options)
                self.assertEqual(argv[:3], ["/usr/bin/sudo", "-n", "--"])
                self.assertEqual(argv[-2:], ["copy", str(file)])
                self.assertEqual(file.stat().st_mode & 0o777, 0)
                os.write(options["stdout"].fileno(), content)
                return subprocess.CompletedProcess(argv, 0, stderr=b"")

            target = Path(folder) / "build.conf"
            with patch("sdk_host_check.subprocess.run", side_effect=simulate_authorized_read) as calls:
                result = archive_buildconf(worker, "fixture", target, allow_sudo=True)
                self.assertEqual(calls.call_count, 2)
            self.assertEqual(result, {"method": "HOST_SUDO_READ_ONLY", "sha256": hashlib.sha256(content).hexdigest()})
            self.assertEqual(target.read_bytes(), content)

            def deny(argv, **options):
                if argv[0] == "/usr/bin/sudo":
                    return subprocess.CompletedProcess(argv, 1, stderr=b"sudo denied")
                return real_run(argv, **options)

            with patch("sdk_host_check.subprocess.run", side_effect=deny), self.assertRaisesRegex(ValueError, "unable to read"):
                archive_buildconf(worker, "fixture", Path(folder) / "sudo-denied", allow_sudo=True)

    def test_missing_and_symlink_buildconf_do_not_attempt_sudo(self):
        with TemporaryDirectory() as folder:
            worker = Path(folder) / "BUILD-ROOTS/scratch.armv7l.0"
            worker.mkdir(parents=True)
            file = worker / "fixture.conf"
            other = Path(folder) / "other"
            other.write_text("fixture")
            for probe in ("missing", "symlink"):
                if probe == "symlink":
                    file.symlink_to(other)
                with patch("sdk_host_check.subprocess.run", wraps=subprocess.run) as calls:
                    with self.assertRaisesRegex(ValueError, "unable to read"):
                        archive_buildconf(worker, "fixture", Path(folder) / probe, allow_sudo=True)
                    calls.assert_called_once()


class LegacyResumeTests(unittest.TestCase):
    def fixture(self, parent, mode):
        root = parent / "run"
        work = root / "k1-probe"
        dist = "tizen_unified_standard"
        nvr = f"orderfile-k1-{mode}-6.12.80-0"
        repo = root / "local/repos" / dist / "armv7l/RPMS"
        repo.mkdir(parents=True)
        rpm = repo / (nvr + ".armv7l.rpm")
        rpm.write_bytes(b"synthetic evidence RPM")
        # Retain the old partially archived files exactly as they were left after failing on build.conf.
        (work / "publish").mkdir(parents=True)
        shutil.copyfile(rpm, work / "publish" / rpm.name)
        (work / "rpm-payload").mkdir()
        worker = root / "local/BUILD-ROOTS/scratch.armv7l.0"
        worker.mkdir(parents=True)
        (worker / (dist + ".conf")).write_text("Macro: test\n")
        cfg = parent / "gbs-original.conf"
        cfg.write_text("[general]\nprofile=profile.tizen-unified-standard\n")
        shutil.copyfile(cfg, work / "gbs.conf")
        source = parent / "kernel"
        source.mkdir()
        package = work / "source/packaging"
        package.mkdir(parents=True)
        (package / "k1.spec").write_text("fixture")
        (package / "left.c").write_text("synthetic source")
        source_list = f"{sha(package / 'left.c')}  left.c\n"
        (package / "source-inputs.sha256").write_text(source_list)
        inventory = tree(package)
        shutil.copytree(package, root / "local/sources" / dist / nvr)
        evidence = parent / "evidence"
        evidence.mkdir()
        (evidence / "source-inputs.sha256").write_text(source_list)
        sdk_file = parent / "sdk.rpm"
        sdk_file.write_bytes(b"synthetic SDK")
        sdk = {"nevra": SDK_NEVRA, "release": "0", "guest_sdk": SDK, "rpm_sha256": sha(sdk_file),
               "header_sha256": hashlib.sha256(SDK_HEADER).hexdigest(), "recheck_digests": EXPECTED}
        (work / "sdk-repo").mkdir()
        shutil.copyfile(sdk_file, work / "sdk-repo" / (SDK_NEVRA + ".rpm"))
        (evidence / "sdk-header.sha256").write_text(sdk["header_sha256"] + "\n")
        (evidence / "sdk-rpm-verify.json").write_text(json.dumps(receipt("", 0, [], "GUEST_COMPLETE")))
        identity = {"git_head": "3"*40, "kernel_version": "6.12.80", "makefile_sha256": "4"*64}
        write(work / "INPUTS.json", {**identity, "sdk": sdk, "effective_gbs_config_sha256": sha(work / "gbs.conf"),
                                     "gbs_config_sha256": sha(cfg), "delivery_manifest_sha256": LEGACY_MANIFEST,
                                     "sources": inventory})
        write(root / "STATE.json", {"status": "FAILED", "mode": mode})
        (work / "gbs.log").write_text((f"info: finished building orderfile-k1-{mode}\n"
                                       "info: *** Build Status Summary ***\n"
                                       "=== Total succeeded built packages: (1) ===\n"
                                       "info: generated RPM packages can be found from local repo:\n"
                                       f"     {repo}\n").replace("info: ", "\x1b[32minfo: \x1b[0m"))
        for file in (work / "gbs.log", work / "INPUTS.json", package / "k1.spec"):
            shutil.copyfile(file, work / "publish" / file.name)
        argv = ["build.py", mode, "--kernel-src", str(source), "--gbs-config", str(cfg),
                "--sdk-rpm", str(sdk_file), "--sdk-sha256", sdk["rpm_sha256"], "--build-root", str(root), "--resume"]
        return root, rpm, work, sdk, identity, cfg, evidence, argv

    def test_resume_both_probes_through_public_cli_without_reinvoking_gbs(self):
        for mode in ("module", "temporal"):
            with self.subTest(mode=mode), TemporaryDirectory() as folder:
                root, rpm, work, sdk, identity, cfg, evidence, argv = self.fixture(Path(folder), mode)
                with (patch.object(sys, "argv", argv), patch("build.verify_tree"),
                      patch("build.sdk_identity", return_value=sdk), patch("build.source_identity", return_value=identity),
                      patch("build.out", return_value=rpm.name.removesuffix(".rpm")), patch("build.rpm_extract"),
                      patch("build.untar", side_effect=lambda archive, dst: shutil.copytree(evidence, dst)),
                      patch("build.inspect_module", return_value={}) as module,
                      patch("build.inspect_temporal", return_value={}) as temporal, patch("build.run_worker") as gbs,
                      patch("build.stage") as stage, patch("sys.stdout")):
                    main()
                gbs.assert_not_called()
                stage.assert_not_called()
                (module if mode == "module" else temporal).assert_called_once()
                result = json.loads((root / "result/VALIDATION.json").read_text())
                self.assertEqual(result["gbs_completion"]["source"], "FROZEN_INTEGRITY_GBS_SUCCESS_LOG")
                self.assertEqual(result["rpm_sha256"], sha(rpm))
                self.assertEqual(result["buildconf_sha256"], sha(root / "result/build.conf"))
                self.assertEqual((root / "result/gbs.log").read_bytes(), (work / "gbs.log").read_bytes())
                self.assertEqual(result["gbs_completion"]["gbs_log_sha256"], sha(work / "gbs.log"))
                self.assertTrue((work / "rpm-payload").is_dir())

    def test_ansi_only_normalizes_sgr_and_keeps_all_legacy_failure_gates(self):
        with TemporaryDirectory() as folder:
            root, rpm, work, *_ = self.fixture(Path(folder), "module")
            path = work / "gbs.log"
            original = path.read_text()
            self.assertEqual(confirm_completed(root, work, "module", rpm.parent, LEGACY_MANIFEST)["gbs_log_sha256"], sha(path))
            for bad in (original + "\x1b[31merror: \x1b[0m failed GBS\n",
                        original + "\x1b[31m=== Build failed packages: (1) ===\x1b[0m\n",
                        original.replace("\x1b[32m", "\x1b[2K", 1),
                        original + "\x1b[32minfo: \x1b[0m*** Build Status Summary ***\n",
                        original + "\x1b[1m=== Total succeeded built packages: (1) ===\x1b[m\n",
                        original.replace(str(rpm.parent), "/wrong/repo"),
                        original.replace("orderfile-k1-module", "orderfile-k1-temporal")):
                path.write_text(bad)
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    confirm_completed(root, work, "module", rpm.parent, LEGACY_MANIFEST)
                self.assertEqual(path.read_text(), bad)

    def test_artifacts_only_checks_both_modes_without_source_and_preserves_raw_identity(self):
        for mode, manifest in (("module", LEGACY_MANIFEST), ("temporal", RESUME_MANIFEST)):
            with self.subTest(mode=mode), TemporaryDirectory() as folder:
                root, rpm, work, sdk, identity, cfg, evidence, argv = self.fixture(Path(folder), mode)
                Path(argv[3]).rmdir()
                args = ["build.py", mode, "--build-root", str(root), "--resume-artifacts-only"]
                if manifest == RESUME_MANIFEST:
                    original = json.loads((work / "INPUTS.json").read_text())
                    write(work / "INPUTS.json", original | {"delivery_manifest_sha256": manifest})
                    shutil.copyfile(work / "INPUTS.json", work / "publish/INPUTS.json")
                    write(work / "GBS_COMPLETE.json", completion_receipt(work, mode))
                    args.extend(("--gbs-config", str(cfg)))
                paths = [work / "INPUTS.json", work / "gbs.log", rpm]
                hashes = [sha(path) for path in paths]
                public = ({"scope": "MODULE_LD_R", "same_binary": True, "arms": 3} if mode == "module" else
                          {"scope": "KERNEL_TEMPORAL_COMPILE_ABI", "runtime": "NOT_LINKED", "profraw": "NOT_COLLECTED"})
                with (patch.object(sys, "argv", args), patch("build.verify_tree"),
                      patch("build.run", return_value=SimpleNamespace(stdout=SDK_HEADER)),
                      patch("build.source_identity") as source, patch("build.run_worker") as gbs,
                      patch("build.out", return_value=rpm.name.removesuffix(".rpm")), patch("build.rpm_extract"),
                      patch("build.untar", side_effect=lambda archive, dst: shutil.copytree(evidence, dst)),
                      patch("build.inspect_module", return_value={"public": public}),
                      patch("build.inspect_temporal", return_value={"public": public}), patch("sys.stdout")):
                    main()
                source.assert_not_called()
                gbs.assert_not_called()
                result = json.loads((root / "result/VALIDATION.json").read_text())
                state = json.loads((root / "STATE.json").read_text())
                self.assertEqual(result["status"], state["status"])
                self.assertEqual(result["status"], "PASS_ARTIFACT_CHECKS")
                self.assertEqual(result["provenance"]["recorded_kernel_identity"], identity)
                self.assertEqual(result["provenance"]["source_reverification"], "UNAVAILABLE")
                self.assertEqual(result["provenance"]["original_gbs_config"],
                                 "VERIFIED" if manifest == RESUME_MANIFEST else "NOT_REVERIFIED")
                self.assertEqual(result["sdk_integrity"]["sdk_rpm_sha256"], sdk["rpm_sha256"])
                self.assertEqual(result["gbs_completion"]["source"],
                                 "OBSERVED_GBS_EXIT" if manifest == RESUME_MANIFEST else "FROZEN_INTEGRITY_GBS_SUCCESS_LOG")
                if manifest == LEGACY_MANIFEST:
                    self.assertNotIn("exit_code", result["gbs_completion"])
                    self.assertFalse((work / "GBS_COMPLETE.json").exists())
                self.assertEqual(hashes, [sha(path) for path in paths])
                self.assertEqual(hashes[:2], [sha(root / "result" / path.name) for path in paths[:2]])
                self.assertNotIn(identity["git_head"], json.dumps(summarize(result)))
                self.assertEqual(summarize(result)["provenance"], "INCOMPLETE")
                self.assertEqual(summarize(result)["status"], "PASS_ARTIFACT_CHECKS")
                with self.assertRaisesRegex(ValueError, "incomplete provenance"):
                    summarize(dict(result, status="PASS"))

    def test_strict_resume_still_rejects_missing_source(self):
        with TemporaryDirectory() as folder:
            root, _, _, _, _, _, _, argv = self.fixture(Path(folder), "module")
            Path(argv[3]).rmdir()
            with (patch.object(sys, "argv", argv), patch("build.verify_tree"), patch("build.run_worker") as gbs,
                  self.assertRaises(FileNotFoundError)):
                main()
            gbs.assert_not_called()
            self.assertFalse((root / "result").exists())

    def test_wrong_sdk_is_rejected_before_artifact_publication(self):
        with TemporaryDirectory() as folder:
            root, _, work, sdk, *_ = self.fixture(Path(folder), "module")
            retained = work / "sdk-repo" / (SDK_NEVRA + ".rpm")
            other = root / "other.rpm"
            other.write_bytes(b"wrong SDK")
            with patch("build.run", return_value=SimpleNamespace(stdout=SDK_HEADER)):
                with self.assertRaisesRegex(ValueError, "SHA256 differs"):
                    artifacts_sdk(work, None, "0"*64)
                with self.assertRaisesRegex(ValueError, "SDK RPM SHA256 mismatch"):
                    artifacts_sdk(work, other, None)
                self.assertEqual(artifacts_sdk(work, None, None), sdk)
                retained.write_bytes(b"changed original RPM")
                with self.assertRaisesRegex(ValueError, "SDK RPM SHA256 mismatch"):
                    artifacts_sdk(work, None, None)
            self.assertFalse((root / "result").exists())

    def test_no_input_launcher_selects_only_one_retained_k1b_archive(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            launcher = Path(__file__).resolve().parents[1] / "resume-k1b.sh"
            shutil.copyfile(launcher, parent / launcher.name)
            stub = parent / "build-module.sh"
            stub.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
            stub.chmod(0o700)
            base = parent / "builds"
            command = ["bash", str(parent / launcher.name)]
            env = dict(os.environ, K1_PROBE_BASE=str(base))
            empty = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertNotEqual(empty.returncode, 0)
            self.assertIn("found 0", empty.stderr)
            root, *_ = self.fixture(base / "attempt", "module")
            self.fixture(base / "temporal-attempt", "temporal")
            success = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
            self.assertEqual(success.stdout.splitlines(), ["--build-root", str(root), "--resume-artifacts-only",
                                                          "--sdk-host-sudo", "--host-archive-sudo"])
            self.fixture(base / "second-attempt", "module")
            ambiguous = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertNotEqual(ambiguous.returncode, 0)
            self.assertIn("found 2", ambiguous.stderr)

    def test_failed_gbs_or_changed_rpm_source_and_receipts_leave_no_publication(self):
        for defect in ("failed-log", "wrong-mode", "rpm", "source", "completion", "guest-source", "validator",
                       "changed-success-log", "changed-original-inputs", "changed-config"):
            with self.subTest(defect=defect), TemporaryDirectory() as folder:
                root, rpm, work, sdk, identity, cfg, evidence, _ = self.fixture(Path(folder), "module")
                if defect == "failed-log":
                    (work / "gbs.log").write_text((work / "gbs.log").read_text() + "error: build failed\n")
                if defect == "wrong-mode":
                    (work / "gbs.log").write_text((work / "gbs.log").read_text().replace("k1-module", "k1-temporal"))
                if defect == "rpm":
                    rpm.write_bytes(b"different RPM")
                if defect == "source":
                    (work / "source/packaging/left.c").write_text("drift")
                if defect == "completion":
                    write(work / "GBS_COMPLETE.json", {"exit_code": 1})
                if defect == "guest-source":
                    (evidence / "source-inputs.sha256").write_text("wrong")
                if defect == "changed-success-log":
                    (work / "gbs.log").write_text((work / "gbs.log").read_text() + "extra diagnostic\n")
                if defect == "changed-original-inputs":
                    (work / "INPUTS.json").write_text((work / "INPUTS.json").read_text() + "\n")
                if defect == "changed-config":
                    (work / "gbs.conf").write_text((work / "gbs.conf").read_text() + "\n")
                args = SimpleNamespace(mode="module", host_archive_sudo=False, sdk_host_sudo=False)
                failure = ValueError("ELF validator refused the fixture") if defect == "validator" else None
                with (patch("build.out", return_value=rpm.name.removesuffix(".rpm")), patch("build.rpm_extract"),
                      patch("build.untar", side_effect=lambda archive, dst: shutil.copytree(evidence, dst)),
                      patch("build.inspect_module", side_effect=failure), self.assertRaises(ValueError)):
                    finish(args, root, "tizen-unified-standard", cfg, sdk, identity)
                self.assertFalse((root / "result").exists())


class SourceManifestTests(unittest.TestCase):
    def test_manifest_parsing_hashes_duplicates_unsafe_paths_and_symlink(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            source, manifest = folder / "source.c", folder / "source-inputs.sha256"
            source.write_bytes(b"fixture\n")
            line = hashlib.sha256(source.read_bytes()).hexdigest() + "  source.c\n"
            manifest.write_text(line)
            verify_sources(folder, manifest.name)
            for bad in (line + line, line.rstrip(), line.replace("source.c", "../source.c"),
                        line.replace("source.c", manifest.name), line.replace("  ", " ")):
                manifest.write_text(bad)
                with self.assertRaises(ValueError):
                    verify_sources(folder, manifest.name)
            manifest.write_text(line)
            source.write_bytes(b"corrupt\n")
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                verify_sources(folder, manifest.name)
            genuine = folder / "original"
            genuine.write_bytes(b"fixture\n")
            source.unlink()
            source.symlink_to(genuine)
            with self.assertRaisesRegex(ValueError, "non-regular"):
                verify_sources(folder, manifest.name)


if __name__ == "__main__":
    unittest.main()
