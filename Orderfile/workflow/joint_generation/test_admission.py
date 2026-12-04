"""SYNTHETIC_TEST_FIXTURE only. Semantic regression tests without a compiler, linker or device."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main, mock

from deployment import reference_output_options, verify_equivalence
from dwarf_identity import inline_proof, mapped_cu, namespaces, pc_ranges, training_catalog
from identity import event_identity
from joint_check import check
from real_inputs import ordered_runs
from run import REAL, generator_inputs, release_projection
from shared import DSOS
from test_joint import ORDERFILE, fixture_elf
from trace import entry_traces


class FixtureDIE:
    tag = "DW_TAG_subprogram"

    def __init__(self, offset, fields, references=None, form="DW_FORM_addr"):
        self.offset = offset
        self.attributes = {name: SimpleNamespace(value=val, form=form) for name, val in fields.items()}
        self.refs = references or {}
        self.attributes.update({key: SimpleNamespace(value=row.offset) for key, row in self.refs.items()})
        top = SimpleNamespace(attributes={key: SimpleNamespace(value=val) for key, val in
              {"DW_AT_language": 29, "DW_AT_comp_dir": b"/fixture", "DW_AT_name": b"src/test.c"}.items()})
        self.cu = SimpleNamespace(get_top_DIE=lambda: top)

    def get_DIE_from_attribute(self, key):
        return self.refs[key]


class AdmissionTests(TestCase):
    def test_abstract_origin_and_specification_resolve_exact_name(self):
        spec = FixtureDIE(1, {"DW_AT_linkage_name": b"fixture_exact"})
        origin = FixtureDIE(2, {}, {"DW_AT_specification": spec})
        instance = FixtureDIE(3, {}, {"DW_AT_abstract_origin": origin})
        self.assertEqual(namespaces(instance), ("fixture_exact", "DWARF_LINKAGE_NAME", [spec]))
        self.assertEqual(mapped_cu(spec, ["/fixture"]), "src/test.c")
        self.assertIsNone(mapped_cu(spec, ["/wrong-root"]))
        instance.attributes["DW_AT_linkage_name"] = SimpleNamespace(value=b"fixture_other")
        self.assertIsNone(namespaces(instance))

    def test_high_pc_offset_and_multiple_ranges(self):
        row = FixtureDIE(3, {"DW_AT_low_pc": 64, "DW_AT_high_pc": 8}, form="DW_FORM_data4")
        self.assertEqual(pc_ranges(row), ((64, 72),))
        row.attributes["DW_AT_ranges"] = SimpleNamespace(value=4)
        ranges = [SimpleNamespace(base_address=64),
                  SimpleNamespace(is_absolute=False, begin_offset=2, end_offset=8),
                  SimpleNamespace(is_absolute=True, begin_offset=128, end_offset=144)]
        row.cu.dwarfinfo = SimpleNamespace(range_lists=lambda: SimpleNamespace(get_range_list_at_offset=lambda *_: ranges))
        self.assertEqual(pc_ranges(row), ((66, 72), (128, 144)))

    def test_wrong_tu_and_same_name_distinct_addresses(self):
        provider = {"build_id": "a"*40, "source_roots": ["/fixture"], "symbols": Path("fixture")}
        spans = {"symbol": {(64, 72, ".text", 4), (88, 96, ".text", 28)}}
        rows = [{"die": 2, "tu": "a.c", "instance_tu": "a.c", "origin_dies": (2,), "ranges": ((64, 72),)},
                {"die": 3, "tu": "b.c", "instance_tu": "b.c", "origin_dies": (3,), "ranges": ((88, 96),)}]
        with mock.patch("dwarf_identity.checked_symbols", return_value=spans),                 mock.patch("dwarf_identity.dwarf_index", return_value={"symbol": rows}):
            found = training_catalog(provider, {"symbol"})
        event = {"address_status": "EXACT_EXTENT", "candidates": [{"entry_va": 88, "size": 8, "aliases": ["symbol"]}]}
        self.assertEqual(event_identity(event, found, {"symbol": [found["symbol"][0]]}, {}, {})["status"],
                         "UNKNOWN_RELEASE_DEFINITION_OR_TU")
        self.assertEqual(event_identity(event, found, {"symbol": [found["symbol"][1]]}, {}, {})["training_identity"],
                         "b.c;symbol")

    def test_exact_build_id_and_deployment_equivalence(self):
        from dwarf_identity import checked_symbols
        with TemporaryDirectory(dir=ORDERFILE, prefix=".joint-synthetic-test-") as work:
            reference, deployed = Path(work)/"reference.so", Path(work)/"rpm.so"
            fixture_elf(reference, ["fixture"], "a"*40)
            fixture_elf(deployed, ["fixture"], "b"*40)
            self.assertEqual(verify_equivalence(reference, deployed)[:2], ("a"*40, "b"*40))
            with self.assertRaisesRegex(ValueError, "Build ID"):
                checked_symbols({"elf": reference, "symbols": deployed, "build_id": "a"*40}, {"fixture"})
            data = bytearray(deployed.read_bytes())
            data[0x100] ^= 0x80
            deployed.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "deployment mismatch"):
                verify_equivalence(reference, deployed)

    def test_reference_link_allows_map_and_elf_output_only(self):
        exact = ["ld.lld", "@response.txt", "-o", "fixture.so", "-Map", "fixture.map"]
        self.assertEqual(reference_output_options(exact), {"-o", "-Map"})
        with self.assertRaisesRegex(ValueError, "unexpected reference link option"):
            reference_output_options([*exact, "--call-graph-profile-sort=none"])

    def test_jsonl_is_never_a_real_input_and_run_multiplicity_is_checked(self):
        with TemporaryDirectory(dir=ORDERFILE, prefix=".joint-synthetic-test-") as work:
            from test_joint import desc
            raw = Path(work)/"incomplete.jsonl"
            raw.write_text('{}\n')
            spec = {"classification": REAL, "id": "fixture", "input": desc(raw), "format": "JOINT_TRACE_JSONL"}
            with self.assertRaisesRegex(ValueError, "raw Entry TSV"):
                entry_traces(None, {}, [spec], Path(work), "fixture", REAL)
        rows = [{"run": i, "process_ref": f"p{i}", "raw": f"f{i}", "source_sha256": "a"*64} for i in range(1, 11)]
        self.assertEqual(ordered_runs(rows, "fixture"), rows)
        for bad in (rows[:-1], rows + [rows[0]], [*rows[:-1], {**rows[-1], "run": 11}],
                    [*rows[:-1], {**rows[-1], "raw": rows[0]["raw"]}]):
            with self.assertRaises(ValueError):
                ordered_runs(bad, "fixture")

    def test_inline_receipt_requires_exact_origin_and_caller_map_containment(self):
        instance = {"tu": "a.c", "caller": "caller", "caller_tu": "b.c", "ranges": ((100, 105),),
                    "caller_ranges": ((96, 120),)}
        site = {"tu": "b.c", "address": 96, "size": 16, "section": "b.o:(.text.caller)"}
        release = {"symbols": Path("fixture.debug"), "source_roots": ["/fixture"], "map": Path("fixture.map"),
                   "elf": Path("fixture.so"), "build_id": "b"*40}
        with mock.patch("dwarf_identity.dwarf_index", return_value={"target": [instance]}), \
                mock.patch("dwarf_identity.checked_symbols", return_value={}), \
                mock.patch("dwarf_identity.catalog", return_value={"caller": [site]}), \
                mock.patch("dwarf_identity.file_sha", return_value="a"*64):
            result = inline_proof("libavutil", {"build_id": "a"*40}, release, {("target", "a.c")})
            proof = result["target", "a.c"]
            self.assertEqual(proof["schema"], "validator-inline-only-v1")
            self.assertEqual(proof["instances"][0]["caller_map_section"], "b.o:(.text.caller)")
            self.assertFalse(inline_proof("libavutil", {"build_id": "a"*40}, release, {("target", "wrong.c")}))
            site["size"] = 6
            self.assertFalse(inline_proof("libavutil", {"build_id": "a"*40}, release, {("target", "a.c")}))

    def test_generate_before_release_projection(self):
        def event(name, release, status):
            return {"identity": {"training_identity": name, "selected": release, "status": status}}
        events = [event("a.c;inline", None, "VERIFIED_INLINE_ONLY"),
                  event("a.c;b", "b", "EXACT_TU_BINDING"), event("a.c;alias", "b", "ALIAS_EXTENT_PROVEN")]
        traces = [{"dso": "libavutil", "weight": 1, "events": events}]
        native = ["a.c;b", "a.c;inline", "a.c;alias"]
        self.assertEqual(generator_inputs(traces, "libavutil"), [(1, [native[1], native[0], native[2]])])
        order, receipt = release_projection(traces, "libavutil", native)
        self.assertEqual(order, ["b"])
        self.assertEqual([row["reason"] for row in receipt],
                         ["SELECTED", "VERIFIED_INLINE_ONLY", "VERIFIED_DUPLICATE_RELEASE_SYMBOL"])
        with self.assertRaisesRegex(ValueError, "Training identity set"):
            release_projection(traces, "libavutil", native[::2])

    def test_cross_arm_release_and_identity_lock(self):
        inputs = dict(generator_input_sha256="a"*64, projection_policy_sha256="b"*64)
        j4 = {"arm": "J4", "training_family": "ENTRY_AUTOFDO", "joint_closure_sha256": "c"*64,
              "orders": {dso: inputs for dso in DSOS}}
        self.assertEqual(check([j4, {**j4, "arm": "J6"}]), ["J4", "J6"])
        with self.assertRaisesRegex(ValueError, "Release closure"):
            check([j4, {**j4, "arm": "J6", "joint_closure_sha256": "d"*64}])
        with self.assertRaisesRegex(ValueError, "projection differs"):
            check([j4, {**j4, "arm": "J6", "orders": {dso: {**inputs, "projection_policy_sha256": "e"*64}
                                                    for dso in DSOS}}])


if __name__ == "__main__":
    main()
