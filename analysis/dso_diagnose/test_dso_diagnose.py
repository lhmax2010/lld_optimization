"""Regression fixtures for captured arguments and ELF metadata, without linking."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
from subprocess import CompletedProcess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "dso_diagnose", Path(__file__).with_name("dso-diagnose.py")
)
diagnose = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = diagnose
spec.loader.exec_module(diagnose)

HEADER = """\
  Class:                             ELF32
  Data:                              2's complement, little endian
  Machine:                           ARM
"""


class LinkArguments(unittest.TestCase):
    def test_nested_response_and_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "link.json").write_text('["/usr/bin/arm-linux-ld.lld-22", "@outer"]')
            (cwd / "outer").write_text(
                '-lbefore --push-state --as-needed -Bstatic -lstatic @inner '
                '--pop-state --library after --gc-sections --no-gc-sections -z relro'
            )
            (cwd / "inner").write_text('-Bdynamic -l:exact.a --library=inside "lib with space.so"')
            args = list(diagnose.expand_response(diagnose.link_argv(cwd / "link.json"), cwd))
        model = diagnose.linker_model(args, None, ["--as-needed", "--gc-sections", "-z,relro"])
        libs = [(x["input"], x["kind"], x["static"], x["as_needed"])
                for x in model["library_inputs"]]
        self.assertEqual(libs, [
            ("before", "search", False, None),
            ("static", "search", True, True),
            (":exact.a", "archive", False, True),
            ("inside", "search", False, True),
            ("lib with space.so", "shared-path", False, True),
            ("after", "search", False, None),
        ])
        flags = model["expected_flags"]
        self.assertEqual(flags[0]["dso_input_states"], {"on": 2, "off": 0, "unknown": 2})
        self.assertEqual([x["status"] for x in flags], ["per-input-review", "overridden", "present"])

    def test_linker_capture_must_be_unambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "trace"
            log.write_text('["/usr/bin/clang++", "-Wl,--as-needed"]')
            with self.assertRaisesRegex(ValueError, "actual linker"):
                diagnose.link_argv(log)
            log.write_text(' "/usr/bin/clang" "-cc1"\n "/bin/ld" "-o" "libx.so"\n')
            self.assertEqual(diagnose.link_argv(log), ["/bin/ld", "-o", "libx.so"])
            with log.open("a") as out:
                out.write(' "/bin/ld.lld" "-o" "liby.so"\n')
            with self.assertRaisesRegex(ValueError, "exactly one"):
                diagnose.link_argv(log)

    def test_invalid_response_and_flag_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / "loop").write_text("@loop")
            with self.assertRaisesRegex(ValueError, "cyclic"):
                list(diagnose.expand_response(["@loop"], cwd))
        for argv, message in [
            (["ld", "--pop-state"], "unbalanced --pop-state"),
            (["ld", "--push-state"], "unbalanced --push-state"),
            (["ld", "-z"], "missing argument for -z"),
        ]:
            with self.subTest(argv=argv), self.assertRaisesRegex(ValueError, message):
                diagnose.linker_model(argv, False, [])


class ElfComparison(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fs = Path(tmp.name)
        (self.fs / "lib").mkdir()
        (self.fs / "bin").mkdir()
        self.readelf_data = {}
        self.elf("/bin/curl", needed=["libpsl.so.5", "libhooks.so.1"])
        self.elf("/bin/idle")
        self.elf("/lib/libpsl.so.5.3.2", needed=["libicu.so.78"], versions=["libicu.so.78"])
        (self.fs / "lib/libpsl.so.5").symlink_to("/lib/libpsl.so.5.3.2")
        self.elf("/lib/libicu.so.78", needed=["libprovider.so.1"], extra=" 0x0 (INIT_ARRAY)")
        self.elf("/lib/libprovider.so.1", extra="   1: 0 0 FUNC WEAK DEFAULT 1 callback@@V1")
        self.elf("/lib/libhooks.so.1", extra="   1: 0 0 FUNC WEAK DEFAULT UND callback@V1 (2)")

    def elf(self, name, needed=(), versions=(), extra=""):
        file = self.fs / name.lstrip("/")
        file.write_bytes(b"\x7fELF")
        self.readelf_data[str(file)] = "\n".join([
            HEADER, *(f" 0x0 (NEEDED) Shared library: [{dso}]" for dso in needed),
            *(f" Version: 1 File: {dso} Cnt: 1" for dso in versions), extra,
        ])

    def report(self, *args, entry="/bin/curl"):
        argv = ["dso-diagnose", "--root", str(self.fs), "--no-cache", "--elf",
                "/lib/libpsl.so.5", "--entry", entry, *args]

        def readelf(arguments, **kwargs):
            self.assertEqual(arguments[0], "readelf")
            self.assertTrue(kwargs["check"])
            return CompletedProcess(arguments, 0, stdout=self.readelf_data[arguments[-1]])

        with patch.object(sys, "argv", argv), patch.object(diagnose.subprocess, "run", readelf):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                diagnose.main()
        return json.loads(out.getvalue())

    def test_simulated_edge_marks_versions_and_versioned_weak_provider(self):
        report = self.report("--drop-needed", "libicu.so.78")
        meta = report["elf"]
        self.assertEqual(meta["path"], "/lib/libpsl.so.5.3.2")
        self.assertEqual(meta["comparison"], "simulated-edge")
        self.assertEqual(meta["candidate_needed"], [])
        diff = report["closures"][0]
        self.assertTrue(diff["owner_in_baseline"])
        self.assertEqual(diff["removed_paths"], ["/lib/libicu.so.78", "/lib/libprovider.so.1"])
        self.assertEqual(diff["removed_initializers"], ["/lib/libicu.so.78"])
        self.assertEqual(diff["dropped_version_anchors"], [["/lib/libpsl.so.5.3.2", "libicu.so.78"]])
        self.assertEqual(diff["weak_provider_changes"], [{
            "importer": "/lib/libhooks.so.1", "symbol": "callback", "version": "V1",
            "before": "/lib/libprovider.so.1", "after": None,
        }])

    def test_alternate_path_preserves_weak_binding(self):
        self.elf("/lib/libhooks.so.1", needed=["libprovider.so.1"],
                 extra="   1: 0 0 FUNC WEAK DEFAULT UND callback@V1 (2)")
        result = self.report("--drop-needed", "libicu.so.78")["closures"][0]
        self.assertEqual(result["removed_paths"], ["/lib/libicu.so.78"])
        self.assertEqual(result["weak_provider_changes"], [])

    def test_candidate_version_anchors_and_unrelated_root(self):
        self.elf("/replacement.so", versions=["libicu.so.78"])
        args = ("--candidate", str(self.fs / "replacement.so"))
        report = self.report(*args)
        self.assertEqual(report["elf"]["comparison"], "actual-elf")
        self.assertEqual(report["closures"][0]["dropped_version_anchors"],
                         [["/lib/libpsl.so.5.3.2", "libicu.so.78"]])
        unrelated = self.report(*args, entry="/bin/idle")["closures"][0]
        self.assertFalse(unrelated["owner_in_baseline"])
        self.assertFalse(unrelated["owner_in_candidate"])
        self.assertEqual(unrelated["removed_paths"], [])

    def test_candidate_can_remove_version_requirement(self):
        self.elf("/replacement.so")
        report = self.report("--candidate", str(self.fs / "replacement.so"))
        self.assertEqual(report["elf"]["candidate_version_files"], [])
        self.assertEqual(report["closures"][0]["dropped_version_anchors"], [])


if __name__ == "__main__":
    unittest.main()
