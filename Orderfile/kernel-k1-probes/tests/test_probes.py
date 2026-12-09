"""Synthetic test data and host-only RPM export/prep. No GBS or target compilation."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from struct import pack
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import check_sources, sdk_identity, stage
from evidence import compare_ehabi, summarize, validate_matrix
from layout import parse_map

HEADER = "     VMA      LMA     Size Align Out     In      Symbol"
BCD = ("_bcd2bin", "_bin2bcd")
SYNTHETIC = 0x80B0B0B0
ANCHORS = ("_text", "_stext", "_etext", "__init_begin", "__init_end", "__initcall_start",
           "__initcall_end", "__start_unwind_idx", "__stop_unwind_idx", "kallsyms_offsets",
           "kallsyms_num_syms", "kallsyms_names", "__initcall_fixture")


def fixture_elf(path, order, *, linked=False, split=False, merged=False):
    """Just ELF structure and dummy bytes. These fixtures must never be executed."""
    contents = bytearray(52)
    rows = [bytes(40)]
    section_names = bytearray(b"\0")

    def section(name, data, *, typ=1, flags=0, addr=0, link=0, entry=0):
        string = len(section_names)
        section_names.extend(name.encode() + b"\0")
        offset = len(contents)
        contents.extend(data)
        rows.append(pack("<10I", string, typ, flags, addr, offset, len(data), link, 0, 4, entry))
        return len(rows) - 1

    symbols = [bytes(16)]
    strings = bytearray(b"\0")
    text = None if split else section(".text", bytes(8), flags=6, addr=0x1000 if linked else 0)
    for i, name in enumerate(order):
        index = section(".text." + name, bytes(4), flags=6) if split else text
        val = 0x1000 + i * 4 if linked else (0 if split else i * 4)
        symbols.append(pack("<IIIBBH", len(strings), val, 4, 0x12, 0, index))
        strings.extend(name.encode() + b"\0")
    if linked:
        for name in (".head.text", ".init.text", "__ex_table", ".vectors"):
            section(name, bytes(4), flags=2)
        section(".note.gnu.build-id", pack("<III4s4s", 4, 4, 3, b"GNU\0", b"k1id"), typ=7)
        entries = [(0x1000, SYNTHETIC), (0x1004, SYNTHETIC)]
        if merged:
            entries.pop()
        entries.append((0x1008, 1))
        index = b"".join(pack("<II", (address - 0x2000 - 8 * idx) & 0x7fffffff, word)
                         for idx, (address, word) in enumerate(entries))
        section(".ARM.unwind_idx", index, typ=0x70000001, flags=2, addr=0x2000)
    symstr = section(".strtab", strings, typ=3)
    section(".symtab", b"".join(symbols), typ=2, entry=16, link=symstr)
    namesec = section(".shstrtab", section_names + b".shstrtab\0", typ=3)
    rows[-1] = pack("<10I", len(section_names) - len(b".shstrtab\0"), 3, 0, 0,
                    len(contents) - len(section_names), len(section_names), 0, 0, 4, 0)
    header = b"\x7fELF\x01\x01\x01" + bytes(9)
    contents[:52] = header + pack("<HHIIIIIHHHHHH", 2 if linked else 1, 40, 1, 0, 0, len(contents),
                                   0x05000200, 52, 0, 0, 40, len(rows), namesec)
    path.write_bytes(contents + b"".join(rows))


def fixture_arm(directory, arm):
    directory.mkdir()
    order = BCD[::-1] if arm == "BA" else BCD
    fixture_elf(directory/"vmlinux", order, linked=True, merged=arm != "A0")
    fixture_elf(directory/"bcd.o", BCD, split=arm != "A0")
    lines = [HEADER, "1000 1000 8 4 .text", "ffff0140 c0100060        0     1 "]
    if arm == "A0":
        lines.append("1000 1000 8 4         lib/bcd.o:(.text)")
    for i, name in enumerate(order):
        address = f"{0x1000+i*4:x}"
        if arm != "A0":
            lines.append(f"{address} {address} 4 4         lib/bcd.o:(.text.{name})")
        lines.append(f"{address} {address} 0 1                 {name}")
    (directory/"vmlinux.map").write_text("\n".join(lines) + "\n")
    (directory/"System.map").write_text("".join(f"{0x1000+i*4:x} T {name}\n" for i, name in enumerate(order)) +
                                        "".join(f"3000 T {name}\n" for name in ANCHORS))


class ReadOnlyTests(unittest.TestCase):
    def test_real_format_map_rejects_wrong_size_and_stops_symbol_ownership(self):
        data = "\n".join((HEADER, "1000 1000 8 4 .text", "1000 1000 4 4         fixture.o:(.text)",
                          "1000 1000 0 1                 before", "c1000100 c1000100        0     1 ",
                          "1000 1000 0 1                 orphan", "1004 1004 4 4         next.o:(.text)",
                          "1004 1004 0 1                 next"))
        parsed = parse_map(data)
        self.assertEqual({i: [s[0] for s in row.symbols] for i, row in parsed.items()}, {3: ["before"], 7: ["next"]})
        for invalid in ("ffff0140 c0100060 1 1 ", "ffff0140 c0100060 0 2 ", "bad"):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "row 5"):
                parse_map(data.replace("c1000100 c1000100        0     1 ", invalid))

    def test_manual_matrix_and_ehabi_paths_consume_only_existing_artifacts(self):
        with TemporaryDirectory(prefix="k1-synthetic-") as folder:
            dirs = {arm: Path(folder)/arm for arm in ("A0", "A1", "AB", "BA")}
            for arm, directory in dirs.items():
                fixture_arm(directory, arm)
            receipt = validate_matrix(dirs, False)
            self.assertEqual(receipt["public"]["closure"], "NOT_REVERIFIED")
            self.assertEqual(receipt["public"]["fixed_inputs"], {"bcd": "MATCH", "script": "NOT_PROVIDED", "config": "NOT_PROVIDED"})
            self.assertEqual(receipt["public"]["arms"]["BA"]["order"], list(BCD[::-1]))
            self.assertEqual(receipt["public"]["arms"]["A0"]["ehabi"], 3)
            self.assertEqual(receipt["public"]["arms"]["A1"]["ehabi"], 2)
            result = compare_ehabi(dirs["A0"], dirs["A1"])
            self.assertEqual(result["public"]["entry_delta"], -1)
            self.assertEqual(result["public"]["merge_like_count"], 1)
            self.assertEqual(result["public"]["cause"], "UNKNOWN")
            self.assertNotIn("details", summarize(result))
            with self.assertRaisesRegex((ValueError, OSError), "requested.order|kbuild.log"):
                validate_matrix(dirs, True)
            (dirs["BA"]/"bcd.o").write_bytes((dirs["A0"]/"bcd.o").read_bytes())
            with self.assertRaisesRegex(ValueError, "unexpected BCD input section"):
                validate_matrix(dirs, False)

    def test_summary_never_emits_untrusted_strings_from_receipts(self):
        receipt = {"status": "PASS", "public": {"scope": "MODULE_LD_R", "same_binary": True, "arms": 3,
                                                 "path": "/private/test-data"}, "details": {"path": "/private/data"}}
        self.assertNotIn("/private", json.dumps(summarize(receipt)))
        receipt["public"]["arms"] = "/private/test-data"
        with self.assertRaisesRegex(ValueError, "invalid module"):
            summarize(receipt)

    def test_sdk_sha_and_payload_header_binding(self):
        with TemporaryDirectory(prefix="k1-sdk-fixture-") as folder:
            rpm = Path(folder)/"fixture.rpm"
            rpm.write_bytes(b"synthetic input")
            sha = sha256(rpm.read_bytes()).hexdigest()
            header = (b"arm-rpi4-linux-kernel-devel-6.12.80-7.armv7l\n8\n"
                      b"/fixture/sdk/Module.symvers\t1\n/fixture/sdk/Makefile\t2\n"
                      b"/fixture/sdk/include/config/auto.conf\t3\n")
            with patch("build.run", return_value=SimpleNamespace(stdout=header)) as query:
                with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                    sdk_identity(rpm, "0"*64)
                query.assert_not_called()
                self.assertEqual(sdk_identity(rpm, sha)["guest_sdk"], "/fixture/sdk")
            with patch("build.run", return_value=SimpleNamespace(stdout=header.replace(b"armv7l", b"aarch64"))):
                with self.assertRaisesRegex(ValueError, "expected the matching"):
                    sdk_identity(rpm, sha)


@unittest.skipUnless(shutil.which("rpmbuild") and shutil.which("rpmspec"), "host RPM tools required")
class SourceTests(unittest.TestCase):
    def prep(self, work, source, spec, *, legacy_coreutils=False):
        top = work/"rpmbuild"
        rpm_sources = top/"SOURCES"
        shutil.copytree(source, rpm_sources, ignore=shutil.ignore_patterns("k1.spec"))
        env = None
        if legacy_coreutils:
            binary = work / "legacy-tools"
            binary.mkdir()
            shim = binary / "sha256sum"
            shim.write_text('#!/bin/sh\nfor flag do\n  [ "$flag" != --strict ] || exit 64\ndone\nexec /usr/bin/sha256sum "$@"\n')
            shim.chmod(0o755)
            env = dict(os.environ, PATH=f"{binary}:{os.environ['PATH']}")
        result = subprocess.run(["rpmbuild", "-bp", "--nodeps", "--target", "armv7l", "--define", f"_topdir {top}",
                                 "--define", f"_sourcedir {rpm_sources}", spec], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, env=env)
        return result, list((top/"BUILD").rglob("k1-input"))

    def stage(self, base, mode):
        return stage(base, base/"gbs", "fixture", mode, {"release": "0", "guest_sdk": "/fixture/sdk",
                                                        "header_sha256": "1"*64}, 1)

    def test_both_specs_prep_and_bind_every_source(self):
        with TemporaryDirectory(prefix="k1-rpm-prep-") as temporary:
            for mode in ("module", "temporal"):
                work = Path(temporary)/mode
                _, nvr, _, inventory = self.stage(work, mode)
                source = work/"gbs/local/sources/fixture"/nvr
                result, prepared = self.prep(work, source, source/"k1.spec", legacy_coreutils=True)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertNotIn("sha256sum --strict", (source/"k1.spec").read_text())
                self.assertIn("source-inputs.sha256", inventory)
                check_sources(inventory, prepared[0])

    def test_missing_and_mutated_rpm_source_are_rejected(self):
        with TemporaryDirectory(prefix="k1-rpm-prep-") as temporary:
            for missing in (True, False):
                work = Path(temporary)/str(missing)
                _, nvr, _, _ = self.stage(work, "module")
                source = work/"gbs/local/sources/fixture"/nvr
                right = source/"right.c"
                if missing:
                    right.unlink()
                else:
                    right.write_text("synthetic invalid file\n")
                result, _ = self.prep(work, source, source/"k1.spec")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("right.c", result.stdout)

    @unittest.skipUnless(os.environ.get("K1_TEST_GBP_PYTHON"), "optional installed GBP exporter probe")
    def test_actual_gbp_export_supplies_rpm_prep_for_both_specs(self):
        with TemporaryDirectory(prefix="k1-gbp-prep-") as temporary:
            for mode in ("module", "temporal"):
                work = Path(temporary)/mode
                staging, _, _, inventory = self.stage(work, mode)
                export, transient = work/"exported", work/"gbp-tmp"
                transient.mkdir()
                subprocess.run([os.environ["K1_TEST_GBP_PYTHON"], "-B", "-c",
                                "import sys; from gbp.scripts.buildpackage_rpm import main; sys.exit(main(sys.argv[1:]))",
                                "gbp", "--git-native=on", "--git-force-create", "--git-ignore-new", "--git-no-build",
                                "--git-export=WC.UNTRACKED", "--git-builder=osc", "--git-packaging-dir=packaging",
                                "--git-spec-file=packaging/k1.spec", f"--git-tmp-dir={transient}",
                                f"--git-export-dir={export}"], cwd=staging, check=True)
                self.assertEqual({file.name for file in export.iterdir()}, set(inventory))
                result, prepared = self.prep(work, export, export/"k1.spec")
                self.assertEqual(result.returncode, 0, result.stdout)
                check_sources(inventory, prepared[0])


if __name__ == "__main__":
    unittest.main()
