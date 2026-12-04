import csv
import io
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = runpy.run_path(str(ROOT / "benchmark/physical-device.py"))
ANALYSIS = runpy.run_path(str(ROOT / "benchmark/physical-analysis.py"))


class TestPhysicalBenchmark(unittest.TestCase):
    def test_plan_uses_balanced_seeded_permutations(self):
        first = DRIVER["release_plan"]()
        self.assertEqual(first, DRIVER["release_plan"]())
        for plan in first["scenarios"].values():
            schedule = plan["permutations"]
            self.assertEqual(len(set(schedule)), 6)
            self.assertTrue(all(schedule.count(p) == plan["blocks"] // 6 for p in schedule))
            self.assertEqual(plan["valid_runs"], plan["blocks"] * 3)
            self.assertTrue(plan["input"].startswith("held-out"))

    def test_complete_block_filter_and_zero_fault_denominator(self):
        rows = []
        for phase, block, invalid in (("pilot", "1", ""), ("formal", "2", "C"), ("formal", "3", "")):
            for index, variant in enumerate("ABC"):
                row = dict.fromkeys(ANALYSIS["METRICS"], "0")
                row.update(phase=phase, scenario="cold", block=block, variant=variant, valid=str(int(variant != invalid)))
                row["wall_ms"] = str(10 - index)
                rows.append(row)
        statistics = ANALYSIS["analyze"](rows, {})
        cold = statistics["scenarios"]["cold"]
        self.assertEqual(cold["complete_blocks"], 1)
        self.assertEqual(cold["valid_runs"], 5)
        stats = cold["metrics"]["wall_ms"]["paired_percent"]["B"]
        self.assertEqual(stats["median_paired_percent"], -10)
        self.assertIsNone(stats["bootstrap_95_percent"])
        faults = cold["metrics"]["major_faults"]["paired_percent"]["B"]
        self.assertEqual((faults["ties"], faults["zero_baseline_n"]), (1, 1))
        self.assertIsNone(faults["median_paired_percent"])
        output = io.StringIO()
        ANALYSIS["comparison"](statistics, output)
        reader = list(csv.reader(io.StringIO(output.getvalue()), delimiter="\t"))
        self.assertTrue(all(len(r) == len(reader[0]) for r in reader))

    def test_paired_bootstrap_and_metric_direction(self):
        compare = ANALYSIS["paired"]
        slower = compare([10, 10, 10], [12, 12, 12], "wall_ms", 3)
        faster = compare([10, 10, 10], [12, 12, 12], "fps", 3)
        self.assertEqual(slower["bootstrap_95_percent"], [20, 20])
        self.assertEqual((slower["wins"], slower["losses"]), (0, 3))
        self.assertEqual((faster["wins"], faster["losses"]), (3, 0))


if __name__ == "__main__":
    unittest.main()
