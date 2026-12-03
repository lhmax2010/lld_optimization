"""Exercise the public adapters and official cluster wrapper without linking."""
import os
from pathlib import Path
import tempfile
import unittest

from workflow import (ELFNames, ROOT, describe_phases, event, generate, load,
                      offsets, ranked_order, sha, strategy, temporal)

TRACE = """Binary IDs:
0123456789abcdef0123456789abcdef01234567
Temporal Profile Traces (samples=1 seen=1):
  Temporal Profile Trace 0 (weight=1 count=6):
    av_poc_phase_open
    src/foo.c;_ZL3foov.__uniq.125
    av_poc_phase_first_frame
    external_func
    av_poc_phase_flush
    av_poc_phase_end
"""


class WorkflowTests(unittest.TestCase):
    def test_temporal_retains_source_and_exact_name(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "llvm.trace"
            path.write_text(TRACE)
            result = temporal(path, ["AUD"])
        case = result["captures"][0]
        self.assertEqual(case["scene"], "AUD")
        self.assertEqual(case["events"][1]["source"], "src/foo.c")
        self.assertEqual(case["events"][1]["symbol"], "_ZL3foov.__uniq.125")
        self.assertEqual(case["events"][1]["business_phase"], 0)
        self.assertEqual(case["events"][3]["business_phase"], 1)

    def test_missing_markers_never_invent_phase(self):
        entries = [event("a")]
        self.assertFalse(describe_phases(entries))
        self.assertEqual(entries[0]["business_phase"], "UNKNOWN")
        with self.assertRaises(ValueError):
            describe_phases([event("av_poc_phase_open")])

    def test_rank_list_never_claims_trace(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "ordered"
            file.write_text("# emitted by an orderfile generator\nfoo\nbar\n")
            data = ranked_order(file)
            self.assertEqual(data["ranked_symbols"], ["foo", "bar"])
            self.assertEqual(data["phase"], "UNKNOWN")

    def test_real_arm_elf_decimal_offset_adapter(self):
        retained = os.environ.get("WORKFLOW_OFFSET_TEST_ELF")
        if not retained:
            self.skipTest("requires a retained ARMv7l symbolized DSO")
        file = Path(retained)
        module = ELFNames(file)
        # The test reuses two exact positive-size functions from a retained ARM fixture.
        symbol = min(module.lookup.values(), key=module.elf.code_address)
        anchor = module.elf.code_address(symbol)
        other = next(s for s in module.lookup.values() if module.elf.code_address(s) > anchor and
                     module.map_offsets([module.elf.code_address(s)])[module.elf.code_address(s)] == [s.name])
        self.assertEqual(module.map_offsets([anchor])[anchor], [symbol.name])
        with tempfile.TemporaryDirectory() as d:
            dump = Path(d) / "offsets.txt"
            dump.write_text(f"0\n{module.elf.code_address(other)-anchor}\n")
            result = offsets([f"fixture:pid:0:{dump}"], file, sha(file), "chromium", symbol.name)
            names = [e["symbol"] for e in result["captures"][0]["events"]]
            self.assertEqual(names, [symbol.name, other.name])
            self.assertIsNone(result["captures"][0]["drop_count"])
            with self.assertRaises(ValueError):
                offsets([f"fixture:pid:0:{dump}"], file, "wrong-hash", "chromium", symbol.name)

    def test_frozen_h1_and_cdsort_strategy_wrappers(self):
        self.assertEqual(strategy("cdsort")["argv"], ["--call-graph-profile-sort=cdsort"])
        h1 = strategy("h1")["argv"][1].split("=", 1)[1]
        self.assertEqual(len(Path(h1).read_text().splitlines()), 231)

    def test_official_cluster_receipt_for_both_real_inputs(self):
        cases = ROOT / "evidence/matrix"
        for source in ("T", "C"):
            with tempfile.TemporaryDirectory() as directory:
                order = Path(directory) / "test.order"
                generate(cases / f"{source}.json", "chromium", order)
                self.assertEqual(order.read_bytes(), (cases / f"{source}-chromium.order").read_bytes())
                self.assertEqual(load(order.with_suffix(".receipt.json"))["ranks"], 194)


if __name__ == "__main__":
    unittest.main()
