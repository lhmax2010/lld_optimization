import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"workflow/generic"))
from arm_gate import prel31
from identity import source_prefix_matches


class TestArmContracts(unittest.TestCase):
    def test_prel31_signed_and_wrapped(self):
        self.assertEqual(prel31(0x1000, 4), 0x1004)
        self.assertEqual(prel31(0x1000, 0x7ffffffc), 0xffc)
        self.assertEqual(prel31(0, 0x7fffffff), 0xffffffff)

    def test_source_namespace_projection_rejects_wrong_root(self):
        local = Path("/work/extracted")
        src = local/"src/entry.c"
        entry = {"build_roots": {local: Path("/guest/package")}}
        self.assertTrue(source_prefix_matches(entry, local, src, "/guest/package/src/entry.c"))
        self.assertTrue(source_prefix_matches(entry, local, src, "src/entry.c"))
        self.assertFalse(source_prefix_matches(entry, local, src, "/guest/other/src/entry.c"))


if __name__ == "__main__":
    unittest.main()
