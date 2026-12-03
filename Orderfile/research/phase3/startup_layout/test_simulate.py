"""Unit and public-fixture regression tests for the offline simulator."""

from copy import deepcopy
from itertools import permutations
from pathlib import Path
import unittest

from simulate import (
    Fixture, GROUPS, Section, checked_order, distances, expressibility, footprint,
    gate_results, interval_bytes, move_to_rank, pack, required_front_rank,
)


class ModelTests(unittest.TestCase):
    def test_align_sections_and_synthetic_tail(self):
        sections = (Section(3, 4, True), Section(9, 16, True), Section(5, 2, True))
        tail = {"size": 10, "alignment": 8}
        original = pack(sections, (0, 1, 2), 0, tail)
        swapped = pack(sections, (1, 0, 2), 0, tail)
        self.assertEqual((original.addresses, original.padding, original.synthetic_address, original.text_size),
                         ((0, 16, 26), 15, 32, 42))
        self.assertEqual((swapped.addresses, swapped.padding, swapped.synthetic_address, swapped.text_size),
                         ((12, 0, 16), 7, 24, 34))

    def test_three_distances_and_gap_are_distinct(self):
        self.assertEqual(distances(0, 12, 5, 4), (12, 9, 23, 7))
        self.assertEqual(distances(12, 0, 4, 5), (12, 14, 23, 7))
        self.assertEqual(distances(0, 5, 5, 4), (5, 2, 9, 0))

    def test_half_open_pages_and_shared_ranges(self):
        self.assertEqual(footprint([(0, 4096), (1, 5), (4096, 4096)], 4096), 1)
        self.assertEqual(footprint([(4095, 4097)], 4096), 2)
        self.assertEqual(footprint([(65534, 65537)], 65536), 2)
        self.assertEqual(footprint([(65534 - 4096, 65537 - 4096)], 65536), 1)
        self.assertEqual(interval_bytes([(10, 20), (16, 23), (30, 35)]), 18)

    def test_stable_extraction_is_residual_only(self):
        self.assertEqual(move_to_rank((3, 4, 5, 6, 7), (7, 4), 1), (3, 4, 7, 5, 6))
        self.assertEqual(move_to_rank((3, 4, 5, 6, 7), (7, 4), 0), (4, 7, 3, 5, 6))

    def test_permutation_rejects_duplicates_and_missing_sections(self):
        self.assertEqual(checked_order((1, 0), 2), (1, 0))
        with self.assertRaisesRegex(ValueError, "not a section permutation"):
            checked_order((1, 1), 2)
        with self.assertRaisesRegex(ValueError, "not a section permutation"):
            checked_order((0,), 2)

    def test_minimal_extra_prefix_matches_exhaustive_small_permutations(self):
        base = tuple(range(5))
        for actual in permutations(base):
            needed = required_front_rank(actual)
            self.assertEqual(needed + tuple(i for i in base if i not in needed), actual)
            if needed:
                shorter = needed[:-1]
                self.assertNotEqual(shorter + tuple(i for i in base if i not in shorter), actual)


class FrozenFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "evidence/3.3b"
        cls.fixture = Fixture(source)
        cls.base = cls.fixture.metrics(cls.fixture.place(cls.fixture.order["R-E1"], "R-E1"), "R-E1")

    def test_all_four_calibrations_reconstruct_address_and_distance(self):
        fit = self.fixture.validate()
        self.assertEqual(tuple(fit), GROUPS)
        for group in GROUPS:
            self.assertEqual(fit[group]["sections"], 4564)
            self.assertEqual(fit[group]["edge_rows"], 87)
            for name in fit[group].keys() - {"sections", "edge_rows"}:
                self.assertEqual(fit[group][name], 0)

    def test_individual_regression_guards_reject_changes(self):
        limits = self.fixture.freeze["acceptance"]
        trial = deepcopy(self.base)
        trial["cabac"]["gap"] += 1
        trial["padding_bytes"] += 1
        trial["pages"]["startup"]["65536_file"] += 1
        trial["pages"]["hot80"]["4096_va"] += 1
        trial["classes"]["R-R"]["weighted_sums_x2_centers"][2] *= 2
        gate = gate_results(trial, self.base, limits)
        for key in ("CABAC", "padding", "startup_pages", "hot80_pages", "R-R"):
            self.assertFalse(gate[key])
        self.assertTrue(gate["O-O"])

    def test_h1_reconstructs_fixed_prefix_and_passes_registered_gates(self):
        f = self.fixture
        variants, trace, trials = f.variants()
        self.assertTrue(0 < len(trace) <= f.freeze["search"]["max_passes"])
        self.assertGreater(trials, 0)
        for name, residual in variants.items():
            layout = f.place(f.prefix + residual, "R-E1")
            self.assertEqual(layout.addresses[:len(f.prefix)], f.observed["R-E1"][:len(f.prefix)])
            metrics = f.metrics(layout, "R-E1")
            gate = gate_results(metrics, self.base, f.freeze["acceptance"])
            self.assertEqual(all(gate.values()), name == "H1_BOUNDARY")
            self.assertFalse(expressibility(f, residual)["compatible_with_current_199_name_overlay"])

    def test_relaxed_bound_is_below_observed_and_proposed_cross_distance(self):
        f = self.fixture
        candidates, _, _ = f.variants()
        floor = f.boundary_lower_bound()["relaxed_means_bytes"]
        self.assertTrue(all(x <= y for x, y in zip(floor, self.base["classes"]["O-R/R-O"]["means_bytes"])))
        h1 = f.metrics(f.place(f.prefix + candidates["H1_BOUNDARY"], "R-E1"), "R-E1")
        self.assertTrue(all(x <= y for x, y in zip(floor, h1["classes"]["O-R/R-O"]["means_bytes"])))


if __name__ == "__main__":
    unittest.main()
