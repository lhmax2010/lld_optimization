"""Check the identity and trace gates with small synthetic records."""
from pathlib import Path
import unittest
from unittest.mock import patch

from evidence import bind_order, native_traces, order_names


class EvidenceTests(unittest.TestCase):
    def test_native_order_preserves_source_namespace(self):
        text = "# Ordered 2 functions\n# src/one.c\nlocal.uniq.1\npublic\n"
        self.assertEqual(order_names(text), ["src/one.c;local.uniq.1", "public"])
        with self.assertRaises(ValueError):
            order_names(text + "# src/lonely.c\n")

    def test_trace_count_and_reservoir_are_fail_closed(self):
        text = ("Binary IDs:\n" + "a"*40 + "\nTemporal Profile Traces (samples=1 seen=1):\n\n"
                "  Temporal Profile Trace 0 (weight=1 count=2):\n    public\n    src/one.c;local\n")
        self.assertEqual(native_traces(text), (["a"*40], [(1, ["public", "src/one.c;local"])]))
        for changed in (text.replace("count=2", "count=3"), text.replace("seen=1", "seen=2")):
            with self.assertRaises(ValueError):
                native_traces(changed)

    def test_binding_rejects_mismatched_tu_or_namespace(self):
        source = Path("/fixture/src")
        work = Path("/fixture")
        symbols = {"same": {(".text", 8, 4)}}
        proved = {"same": {("one.c", 8, 4)}}
        other = {"same": {("two.c", 8, 4)}}
        for identity, end, expected in (("src/one.c;same", proved, "INCLUDED"),
                                        ("src/one.c;same", other, "RELEASE_TU_MISMATCH"),
                                        ("src/two.c;same", proved, "IRPGO_NAMESPACE_MISMATCH")):
            with patch.object(Path, "rglob", return_value=[work/"response.txt"]), \
                    patch("evidence.rank_locations", side_effect=[(symbols, proved), (symbols, end)]):
                output, rows = bind_order([identity], source, work, work, None, None, None, None)
            self.assertEqual(rows[0][2], expected)
            self.assertEqual(bool(output), expected == "INCLUDED")


if __name__ == "__main__":
    unittest.main()
