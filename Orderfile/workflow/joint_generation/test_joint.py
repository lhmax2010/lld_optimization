"""SYNTHETIC_TEST_FIXTURE. Hand-written offline ARM ELF, Map, trace and profile data."""
import json
import os
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory
import unittest

from identity import event_identity
from profile import Profdata, guid, parse_show, read_native_order, synthetic_bp
from run import chromium, run
from shared import DSOS, FIXTURE, M6_COMMIT, file_sha

ORDERFILE = Path(__file__).resolve().parents[2]


def fixture_elf(path, names, image_id=None):
    """Assemble just the reader-visible headers and symbols without invoking compiler or linker."""
    linked = image_id is not None
    base = 0x1000 if linked else 0
    text = bytes(32)
    strtab = b"\0" + b"".join(name.encode()+b"\0" for name in names)
    syms = bytes(16)
    cursor = 1
    for i, name in enumerate(names):
        syms += struct.pack("<IIIBBH", cursor, (base + i*8) | 1, 8, 0x12, 0, 1)
        cursor += len(name) + 1
    labels = [b"", b".text", b".symtab", b".strtab", b".shstrtab", b".note.gnu.build-id"]
    shstr = b"".join(name+b"\0" for name in labels)
    offsets = [shstr.index(name+b"\0") for name in labels]
    note = struct.pack("<III", 4, 20, 3) + b"GNU\0" + bytes.fromhex(image_id) if linked else b""
    data = bytearray(0x100)
    sections = [bytes(40)]
    for i, (contents, kind, flags, address, link, info, align, entsize) in enumerate((
        (text, 1, 6, base, 0, 0, 4, 0), (syms, 2, 0, 0, 3, 1, 4, 16),
        (strtab, 3, 0, 0, 0, 0, 1, 0), (shstr, 3, 0, 0, 0, 0, 1, 0),
        (note, 7, 0, 0, 0, 0, 4, 0),
    ), 1):
        if i == 5 and not linked:
            break
        data.extend(bytes((-len(data)) % align))
        at = len(data)
        data.extend(contents)
        sections.append(struct.pack("<10I", offsets[i], kind, flags, address, at, len(contents), link, info, align, entsize))
    data.extend(bytes((-len(data)) % 4))
    shoff = len(data)
    data.extend(b"".join(sections))
    hdr = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack("<HHIIIIIHHHHHH", 3 if linked else 1, 40, 1, 0,
           52 if linked else 0, shoff, 0x05000000, 52, 32 if linked else 0, int(linked), 40, len(sections), 4)
    data[:len(hdr)] = hdr
    if linked:
        data[52:84] = struct.pack("<8I", 1, 0x100, base, base, len(text), len(text), 5, 4)
    path.write_bytes(data)


def desc(path):
    return {"path": str(path), "sha256": file_sha(path)}


class UnitTests(unittest.TestCase):
    def test_google_keeps_three_distinct_process_lists(self):
        order, note = chromium([(1, ["fixture_a", "fixture_b"]), (1, ["fixture_c", "fixture_a"]),
                                (1, ["fixture_b", "fixture_c"])])
        self.assertEqual({"fixture_a", "fixture_b", "fixture_c"}, set(order))
        self.assertIsNone(note["size_map"])
        with self.assertRaisesRegex(ValueError, "unit-weight"):
            chromium([(2, ["fixture_a", "fixture_b"])])

    def test_native_namespace_and_truncation(self):
        self.assertEqual(read_native_order("# Ordered 2 functions\n# src/a.c\nfixture_local\nfixture_global\n"),
                         ["src/a.c;fixture_local", "fixture_global"])
        with self.assertRaisesRegex(ValueError, "truncated"):
            parse_show("Temporal Profile Traces (samples=1 seen=2):\n")
        self.assertNotEqual(guid("src/a.c;fixture_local"), guid("src/b.c;fixture_local"))

    def test_no_guess_when_release_aliases_split(self):
        event = {"candidates": [{"entry_va": 32, "size": 8, "aliases": ["fixture_a", "fixture_alias"]}],
                 "address_status": "EXACT_EXTENT"}
        one = {"address": 32, "size": 8, "section": "fixture.o:(.text)", "section_offset": 0, "tu": "fixture.c"}
        train = {k: [{**one, "name": k}] for k in ("fixture_a", "fixture_alias")}
        same = {k: [{**one, "name": k}] for k in train}
        self.assertEqual(event_identity(event, train, same, {}, {})["status"], "ALIAS_EXTENT_PROVEN")
        same["fixture_alias"][0]["section_offset"] = 8
        result = event_identity(event, train, same, {}, {})
        self.assertIsNone(result["selected"])
        self.assertEqual(result["status"], "AMBIGUOUS_IDENTITY")
        event["candidates"][0]["aliases"].append("llvm.fixture")
        self.assertEqual(event_identity(event, train, same, {}, {})["status"], "LLVM_ENDPOINT_DIAGNOSTIC")

    def test_native_inline_proof_preserves_known_identity(self):
        event = {"profile_identity": "src/fixture.c;fixture_inlined"}
        receipt = {"profile_identity": event["profile_identity"], "proof_sha256": "a"*64}
        self.assertEqual(event_identity(event, {}, {}, {"src/fixture.c": "fixture.c"}, {})["status"],
                         "UNKNOWN_TRAINING_DEFINITION")
        self.assertEqual(event_identity(event, {}, {}, {"src/fixture.c": "fixture.c"},
                                        {("fixture_inlined", "fixture.c"): receipt})["status"], "VERIFIED_INLINE_ONLY")


class ToolTests(unittest.TestCase):
    def setUp(self):
        setting = os.environ.get("JOINT_TEST_M6_REPO")
        prog = os.environ.get("JOINT_TEST_LLVM_PROFDATA")
        if not setting or not prog:
            self.skipTest("set JOINT_TEST_M6_REPO and JOINT_TEST_LLVM_PROFDATA for pinned ELF/profile integration")
        self.repo = Path(setting)
        self.tmp = TemporaryDirectory(dir=ORDERFILE, prefix="joint-synthetic-test.")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.profdata = {"tool": desc(Path(prog))}
        if os.environ.get("JOINT_TEST_SYSROOT"):
            self.profdata["launcher"] = {"tool": desc(Path(shutil.which("qemu-arm-static"))),
                                         "cpu": "cortex-a15", "sysroot": os.environ["JOINT_TEST_SYSROOT"]}

    def make_providers(self, series):
        result = {}
        for i, dso in enumerate(DSOS):
            names = [f"fixture_{dso}_{k}" for k in ("alpha", "beta")]
            root = self.root/f"{series}-{dso}"
            root.mkdir()
            imageid = f"{series}{i}"*20
            fixture_elf(root/"fixture.so", names, imageid)
            fixture_elf(root/"fixture.o", names)
            (root/"fixture.map").write_text("VMA LMA Size Align Out In Symbol\n"
                                           "1000 1000 20 4 .text\n"
                                           "1000 1000 20 4         fixture.o:(.text)\n")
            result[dso] = {"build_id": imageid, "elf": desc(root/"fixture.so"), "map": desc(root/"fixture.map"),
                           "objects": [{**desc(root/"fixture.o"), "map_object": "fixture.o", "tu": f"{dso}/fixture.c"}]}
        return result

    def config(self, arm):
        from shared import ARMS
        build = {"source_commit": "c"*40, "target": "armv7l", "abi": "softfp",
                 "build_recipe_sha256": "d"*64, "toolchain_sha256": "e"*64, "compile_profile_sha256": "f"*64}
        train = self.make_providers(1)
        family = ARMS[arm][0]
        return {"schema": "joint-manifest-v1", "classification": FIXTURE, "arm": arm, "m6_commit": M6_COMMIT,
                "training": {**build, "configuration_id": "fixture-training", "family": family, "providers": train,
                             "compile_profile_sha256": "f"*64 if family == "ENTRY_AUTOFDO" else "NOT_APPLICABLE"},
                "release": {**build, "configuration_id": "fixture-release", "providers": self.make_providers(2)},
                "profdata": self.profdata}

    def entry_files(self, train):
        runs = []
        for i, order in enumerate(((0x1005, 0x100d), (0x100d, 0x1005))):
            p = self.root/f"fixture-{i}.entry"
            records = [(train[dso]["build_id"], address) for address in order for dso in DSOS]
            p.write_text("M6-entry-v2\t6\t0\n" + "".join(f"{j}\t{bid}\t{pc:x}\t10000\n"
                                                       for j, (bid, pc) in enumerate(records)) + "END\t0\t2\n")
            runs.append({"id": f"fixture-run-{i}", "scenario": "fixture-scenario", "run": str(i), "process": "fixture-proc",
                         "classification": FIXTURE, "format": "M6_ENTRY_TSV", "weight": 1,
                         "weight_provenance": "FIXTURE_DECLARED", "input": desc(p)})
        return runs

    def test_j3_through_j6_and_jsonl_import(self):
        config = self.config("J3")
        config["runs"] = self.entry_files(config["training"]["providers"])
        path = self.root/"manifest.json"
        source_traces = {}
        for arm, family in (("J3", "ENTRY_NON_AUTOFDO"), ("J4", "ENTRY_AUTOFDO"),
                            ("J5", "ENTRY_NON_AUTOFDO"), ("J6", "ENTRY_AUTOFDO")):
            config["arm"], config["training"]["family"] = arm, family
            config["training"]["compile_profile_sha256"] = "f"*64 if family == "ENTRY_AUTOFDO" else "NOT_APPLICABLE"
            path.write_text(json.dumps(config))
            dest = self.root/arm
            self.assertTrue(run(path, self.repo, dest, True))
            gen = json.loads((dest/"generation.json").read_text())
            self.assertEqual(len(gen["orders"]), 3)
            self.assertEqual(gen["status"], "FIXTURE_PASS")
            if family in source_traces:
                self.assertEqual(gen["normalized_trace_sha256"], source_traces[family])
            source_traces[family] = gen["normalized_trace_sha256"]
            self.assertFalse(list(dest.glob("*.order")))
            self.assertFalse(list(dest.rglob("*.profdata")))
            if arm == "J3":
                traces = [json.loads(line) for line in (dest/"traces.jsonl").read_text().splitlines()]
                alternate = []
                for i, spec in enumerate(config["runs"]):
                    f = self.root/f"fixture-reimport-{i}.jsonl"
                    f.write_text("".join(json.dumps(row)+"\n" for row in traces[i*3:(i+1)*3]))
                    alternate.append({**spec, "format": "JOINT_TRACE_JSONL", "input": desc(f)})
                path.write_text(json.dumps({**config, "runs": alternate}))
                self.assertTrue(run(path, self.repo, self.root/"J3-again", True))
                for dso in DSOS:
                    name = dso + ".fixture-order.txt"
                    self.assertEqual((dest/name).read_bytes(), (self.root/"J3-again"/name).read_bytes())
                first = traces[0]["events"][0]
                self.assertEqual((first["return_pc_elf"], first["callsite_probe_va"], first["file_offset"]),
                                 (0x1005, 0x1003, 0x103))
                self.assertEqual(first["candidates"][0]["entry_va"], 0x1000)

    def test_fixture_j7_and_production_origin_rejection(self):
        config = self.config("J7")
        llvm = Profdata(self.root, self.profdata)
        specs = {}
        for dso in DSOS:
            names = [f"fixture_{dso}_{k}" for k in ("alpha", "beta")]
            spans = [(2, names), (1, list(reversed(names)))]
            work = self.root/dso
            work.mkdir()
            synthetic_bp(llvm, spans, work)
            specs[dso] = [{"classification": FIXTURE, "origin": FIXTURE, "synthetic_profile": True,
                           "format": "PROFDATA", "input": desc(work/"trace-only.profdata"),
                           "trace_origins": [{"id": f"fixture-{i}", "run": str(i)} for i in range(2)]}]
        config["native_inputs"] = specs
        path = self.root/"native-fixture.json"
        path.write_text(json.dumps(config))
        out = self.root/"J7"
        self.assertTrue(run(path, self.repo, out, True))
        self.assertEqual(len(list(out.glob("*.fixture-order.txt"))), 3)
        self.assertFalse(list(out.glob("*.order")))
        with self.assertRaisesRegex(ValueError, "fixture mode"):
            run(path, self.repo, self.root/"production", False)

    def test_unresolved_offset_writes_diagnostics_without_orderfiles(self):
        config = self.config("J3")
        config["runs"] = self.entry_files(config["training"]["providers"])
        desc1 = config["runs"][0]["input"]
        bad = Path(desc1["path"])
        bad.write_text(bad.read_text().replace("\t1005\t", "\t11ff\t"))
        config["runs"][0]["input"] = desc(bad)
        manifest = self.root/"unresolved-fixture.json"
        manifest.write_text(json.dumps(config))
        out = self.root/"blocked"
        self.assertFalse(run(manifest, self.repo, out, True))
        self.assertIn("UNMAPPED_FILE_OFFSET", (out/"Unmatched_And_Ambiguous.tsv").read_text())
        self.assertFalse(list(out.glob("*.order")))
        self.assertFalse(list(out.glob("*.fixture-order.txt")))


if __name__ == "__main__":
    unittest.main()
