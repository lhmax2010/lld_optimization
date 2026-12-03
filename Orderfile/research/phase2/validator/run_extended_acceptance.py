"""Recheck the frozen v0a reports and exercise v0b with retained inputs."""

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from struct import pack, unpack_from
from types import SimpleNamespace

from cgprofile import CG_PROFILE, crel_rows, object_profile, relocation_rows, resolved_nodes, section_graph
from elf import ELF
from extended import arm_direct_branch, arm_insert_index, bp_checks
from layout import MapSection
from run_acceptance import Acceptance, DEFAULT_PROBE, DEFAULT_LIBS, DEFAULT_LINKER
from validate import analyze, load_json, sha256, write_report

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
FF_INDEX = Path(__file__).resolve().parents[3] / "evidence/source-provenance/ffmpeg-cgprofile-objects.tsv"
PROMOTED = "leaf.llvm.7263011760984174574"


def dump(file, content):
    file.write_text(json.dumps(content, indent=2, sort_keys=True) + "\n")
    return file


def override(baseline, folder, config, inputs=None, description="RETAINED_ARTIFACTS"):
    original = load_json(baseline)
    folder.mkdir(parents=True, exist_ok=True)
    if "argv_cwd" in original:
        original["argv_cwd"] = str((baseline.parent / original["argv_cwd"]).resolve())
    original["link_id"] = folder.name
    original["extended"] = {"scope": description, **config}
    for spec in original["inputs"].values():
        spec["path"] = str((baseline.parent / spec["path"]).resolve())
    for role, file in (inputs or {}).items():
        original["inputs"][role] = {"path": str(file.resolve()), "sha256": sha256(file)}
    return dump(folder / "manifest.json", original)


def code_range(report, name):
    entry = next(e for e in report["entries"] if e["name"] == name)
    return next(c for c in entry["candidates"] if c["defined"])


def retention(report, name):
    entry = next(e for e in report["entries"] if e["name"] == name)
    return {row["status"] for row in entry["extended"]["retention"]}


class Suite:
    def __init__(self, out):
        self.out = out.resolve()
        self.baseline = EVIDENCE / "v0a"
        self.manifests = []
        self.results = []

    def record(self, case, status, scope, detail):
        self.results.append({"case": case, "status": status, "scope": scope, "detail": detail})

    def replay(self, name, report, output):
        storage = sorted(p for p in output.iterdir() if p.is_file())
        with tempfile.TemporaryDirectory(prefix="validator-extended-replay-") as temporary:
            for run in ("first", "second"):
                dest = Path(temporary) / run
                subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("validate.py")),
                                "--manifest", str(report), "--out", str(dest)], check=True)
                for file in storage:
                    assert file.read_bytes() == (dest / file.name).read_bytes(), (name, file.name)
        return [{"case": name, "file": file.name, "sha256": sha256(file)} for file in storage]

    def v0a_regression(self):
        with tempfile.TemporaryDirectory(prefix="validator-v0a-suite-") as temporary:
            work = Path(temporary)
            for name in ("platform-ld.help.txt", "platform-ld.version.txt"):
                (work/name).symlink_to(EVIDENCE/name)
            output = work/"suite"
            output.mkdir()
            Acceptance(output, DEFAULT_PROBE, DEFAULT_LIBS, DEFAULT_LINKER).run_all()
            exercised = load_json(output/"test-results.json")
            assert {row["id"] for row in exercised} == {"V01","V02","V05","V09","V11","V13","REPRO"}
            assert all(row["result"] == "PASS" for row in exercised)
            dump(self.out/"v0a-suite-results.json", exercised)
        self.record("v0a-suite", "PASS", "CORE_SUITE", "All six core tests and their replays reran from the retained inputs.")
        checks = []
        for folder in sorted(self.baseline.iterdir()):
            if folder.is_dir() and (folder / "result").is_dir():
                checks.extend(self.replay(folder.name, folder / "manifest.json", folder / "result"))
        assert len(checks) == 42
        frozen = load_json(self.baseline / "reproducibility.json")
        assert sorted(checks, key=lambda r: (r["case"], r["file"])) == sorted(
            frozen["files"], key=lambda r: (r["case"], r["file"]))
        with tempfile.TemporaryDirectory(prefix="validator-v0a-failures-") as temporary:
            for case in ("wrong-debug", "wrong-build-id", "wrong-hash", "empty"):
                out = Path(temporary)/case
                check = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("validate.py")),
                                        "--manifest", str(self.baseline/case/"manifest.json"), "--out", str(out)],
                                       capture_output=True)
                assert check.returncode == 2 and not out.exists()
        self.record("v0a-archive", "PASS", "FROZEN_BASELINE", "14 original manifests, 42 byte-identical outputs, 4 rejection cases.")
        return checks

    def reports(self, manifest):
        result = analyze(manifest)
        write_report(result, manifest.parent / "result")
        self.manifests.append(manifest)
        return result

    def promotion(self):
        base = self.baseline / "promotion-B/manifest.json"
        names = [{"source": "leaf", "target": PROMOTED, "kind": "PROMOTION",
                  "module_role": "one.o", "ir_role": "module_ir",
                  "backend_label": f"B.so.lto.one.o:(.text.{PROMOTED})"}]
        p = override(base, self.out/"promotion", {"lineage": names},
                     {"module_ir": EVIDENCE/"promotion-one.retained.ll"})
        result = self.reports(p)
        assert result["extended"]["identity"][0]["status"] == "VERIFIED", result["extended"]["identity"]
        assert retention(result, PROMOTED) == {"LIVE_LOCAL"}
        assert retention(result, "leaf") == {"UNKNOWN"}
        assert result["entries"][-1]["name"] == "leaf"  # No remap of the consumed list.
        altered = override(base, self.out/"promotion-no-module-match",
                           {"lineage": [{**names[0], "module_role": "two.o"}]},
                           {"module_ir": EVIDENCE/"promotion-one.retained.ll"}, "DERIVED_NEGATIVE")
        assert self.reports(altered)["extended"]["identity"][0]["status"] == "UNKNOWN"
        self.record("V03-promotion", "PASS", "REAL_PLUS_NEGATIVE", "Local live leaf provenance follows bitcode module hash and exact backend row.")

    def phase0(self):
        for name, functions in [("native.B", ["alpha", "beta", "gamma"]),
                                ("thinlto.B", ["alpha", "beta", "gamma"]),
                                ("derived-icf", ["__aeabi_fadd", "__addsf3"])]:
            archive = self.baseline/name
            original = load_json(archive/"result/report.json")
            candidates = [code_range(original, symbol) for symbol in functions]
            folder = self.out/f"phase0-{name}"
            folder.mkdir()
            sha = original["inputs"]["elf"]
            receipt = {"reference_elf": "elf", "reference_sha256": sha, "elf_sha256": sha,
                       "complete": True, "entries": [
                           {"source": n, "address": c["address"]} for n, c in zip(functions, candidates)]}
            if "debuginfo" in original["inputs"]:
                receipt["reference_debug"] = "debuginfo"
            proof = dump(folder/"phase0.json", receipt)
            test = self.reports(override(archive/"manifest.json", folder, {"phase0": {"receipt": "phase"}},
                                         {"phase": proof}, "DERIVED_PHASE_LABELS"))
            row = test["extended"]["phase0"]
            expected = candidates[0]["size"] if name == "derived-icf" else 16
            assert row["reference_bytes"] == row["covered_reference_bytes"] == expected, row
            assert row["coverage_lower_bound"] == 1
            if name == "derived-icf":
                assert test["extended"]["known_ranked_code_section_bytes"] == expected
            if name == "native.B":
                receipt["entries"].append({"source": "missing_size_or_symbol", "address": 0})
                bad = self.out/"phase0-incomplete"
                bad.mkdir()
                report = self.reports(override(archive/"manifest.json", bad, {"phase0": {"receipt": "phase"}},
                    {"phase": dump(bad/"phase0.json", receipt)}, "DERIVED_NEGATIVE"))
                v = report["extended"]["phase0"]
                assert v["coverage_lower_bound"] is None and v["known_reference_bytes"] == 16
        self.record("V03-phase0", "PASS", "REAL_RANGES_DERIVED_PHASES",
                    "Native & ThinLTO validate 16/16 bytes. ICF aliases share a single code span. Unknown range invalidates complete ratio.")

    def shared_section(self):
        archive = self.baseline/"native.B"
        original = load_json(archive/"result/report.json")
        folder = self.out/"derived-shared-input-section"
        folder.mkdir()
        lines = (DEFAULT_PROBE/"native.B.map").read_text().splitlines()
        gamma_row = code_range(original,"gamma")["map_row"]-1
        beta_row = code_range(original,"beta")["map_row"]-1
        columns = lines[gamma_row].split(maxsplit=4)
        lines[gamma_row] = f"{columns[0]} {columns[1]} c {columns[3]}         {columns[4]}"
        del lines[beta_row]
        map_path = folder/"shared.map"
        map_path.write_text("\n".join(lines)+"\n")
        script = load_json(archive/"script-receipt.json")
        script["map_sha256"] = sha256(map_path)
        argv = folder/"shared.argv"
        argv.write_text((DEFAULT_PROBE/"native.B.argv").read_text().replace(
            "native.B.map",str(map_path)))
        result = self.reports(override(archive/"manifest.json", folder, {}, {
            "layout_evidence":dump(folder/"layout.json",script),"argv":argv,"map":map_path},
            "REAL_ELF_DERIVED_SHARED_MAP"))
        assert len(result["isd_compliance"]["ranked_sections"]) == 2
        assert result["extended"]["known_ranked_code_section_bytes"] == 16
        assert code_range(result,"gamma")["map_row"] == code_range(result,"beta")["map_row"]
        self.record("V03-shared-section", "PASS", "REAL_ELF_DERIVED_SHARED_MAP",
                    "Different function addresses in one input section count as one layout unit.")

    def retention_cases(self):
        p = self.baseline/"native.B/manifest.json"
        base = load_json(p)
        real = load_json(self.baseline/"native.B/result/report.json")
        gamma = code_range(real, "gamma")
        beta = code_range(real, "beta")
        folder = self.out/"derived-transform-evidence"
        folder.mkdir()
        # Fit the cases to existing ELF addresses without claiming they happened on that link.
        target_events = [{"kind": kind, "source": source, "target": target,
                          "target_address": sym["address"], "map_row": sym["map_row"],
                          "reference_role": "fixture_description", "reference": "derived event"}
                         for kind, source, target, sym in [
                             ("CLONE", "original_beta", "beta", beta),
                             ("INTERNALIZED", "before_gamma", "gamma", gamma),
                             ("OUTLINED_HELPER", "parent", "gamma", gamma),
                             ("SPLIT_FRAGMENT", "parent", "beta", beta)]]
        loss_events = [{"kind": kind, "source": name, "source_input_role": "native.o",
                        "reference_role": "fixture_description", "reference": "derived event"}
                       for kind, name in [("FULLY_INLINED", "outlined_source"),
                                          ("COMDAT_DISCARDED", "comdat_copy"),
                                          ("NOT_EXTRACTED", "archive_member")]]
        source = folder/"FIXTURE.txt"
        source.write_text("Derived event projections for analyzer tests using retained ELF addresses. No actual transformation evidenced.\n")
        events = dump(folder/"events.json", {k+"_sha256": base["inputs"][k]["sha256"] for k in ("elf", "map")}
                      | {"events": target_events + loss_events})
        order = folder/"derived.orderfile"
        order.write_text("gamma\nbeta\nprobe.c\noutlined_source\ncomdat_copy\narchive_member\nparent.cold\nOUTLINED_FUNCTION_0\n")
        report = self.reports(override(p, folder, {
            "lineage": [{"kind": x["kind"], "source": x["source"], "target": x["target"],
                         "event_role": "events", "event_index": i} for i,x in enumerate(target_events)],
            "retention_events": [{"source": x["source"], "event_role": "events", "event_index": i + len(target_events)}
                                 for i,x in enumerate(loss_events)],
        }, {"orderfile": order, "events": events, "fixture_description": source}, "DERIVED_EVENTS"))
        assert all(x["status"] == "VERIFIED" for x in report["extended"]["identity"])
        assert retention(report, "probe.c") == {"ABSOLUTE"}
        assert all(retention(report, x["source"]) == {x["kind"]} for x in loss_events)
        assert retention(report, "parent.cold") == retention(report, "OUTLINED_FUNCTION_0") == {"UNKNOWN"}
        self.record("V03-inline", "PASS", "DERIVED_EVENTS", "Fully inlined requires an explicit record. Shared range handled by canonical section.")
        self.record("V04-classes", "PASS", "DERIVED_EVENTS_AND_REAL_ABS", "COMDAT and archive decisions require explicit records. ELF ABS is direct.")
        self.record("V06", "PASS", "DERIVED_EVENTS", "Parent/helper/fragment associated separately. Names alone stay UNKNOWN.")
        self.record("V06-execution", "BLOCKED", "NO_RETAINED_PAIR", "No matching ARM/AArch64 Outliner/MFS toggle or ARM32 rejection log.")

    def gc(self):
        original = self.baseline/"promotion-B/manifest.json"
        folder = self.out/"derived-gc"
        folder.mkdir()
        log = folder/"derived-link.log"
        log.write_text("removing unused section native.o:(.text.alpha)\n")
        order = folder/"names.order"
        order.write_text("alpha\nmissingName\n")
        result = self.reports(override(original, folder, {"gc_inputs": [{"role": "original_object",
                                      "linker_label": "native.o"}]},
                                      {"link_log": log, "orderfile": order, "original_object": DEFAULT_PROBE/"native.o"},
                                      "DERIVED_GC_DIAGNOSTIC_REAL_ET_REL"))
        assert retention(result, "alpha") == {"GC_DISCARDED_INPUT"}
        assert retention(result, "missingName") == {"UNKNOWN"}
        self.record("V04-gc", "PASS", "DERIVED_LOG_REAL_OBJECT", "GC removal classified via explicit log + original section/symbol. Omitted name stays UNKNOWN.")
        self.record("V04-link", "BLOCKED", "NO_RETAINED_PAIR", "No paired GC/COMDAT/extraction link with full diagnostic provenance.")

    def icf_and_import(self):
        native = self.baseline/"native.B/manifest.json"
        folder = self.out/"derived-icf-alias"
        folder.mkdir()
        log = folder/"icf.log"
        log.write_text("selected section native.o:(.text.alpha)\n  removing identical section duplicate.o:(.text.alpha)\n")
        result = self.reports(override(native, folder, {"icf_inputs": [{"role":"native.o",
                                      "linker_label":"duplicate.o"}]},
                                      {"link_log": log}, "DERIVED_ICF_DIAGNOSTIC_REAL_ET_REL"))
        assert retention(result, "alpha") == {"LIVE", "ICF_ALIAS"}
        assert retention(result, "beta") == {"LIVE"}
        folder = self.out/"ffmpeg-import"
        folder.mkdir()
        order = folder/"imports.order"
        order.write_text("av_buffer_create\nnot_a_function_in_libavcodec\n")
        imports = self.reports(override(self.baseline/"ffmpeg-shared-symbols/manifest.json", folder,
                                       {}, {"orderfile":order}))
        assert retention(imports, "av_buffer_create") == {"FINAL_DYNSYM_UNDEFINED"}
        assert retention(imports, "not_a_function_in_libavcodec") == {"UNKNOWN"}
        self.record("ICF-import", "PASS", "DERIVED_ICF_REAL_FINAL_IMPORT",
                    "An explicit ICF original section supports the alias. Final UND is observed separately from input/link resolution.")

    def ffmpeg(self):
        with FF_INDEX.open() as stream:
            inputs = [r for r in csv.DictReader(stream, delimiter="\t") if r["variant"] == "AFDO"]
        artifacts, graphs = {}, []
        for dso, name in (("libavcodec", "libavcodec.so.62.11.100"), ("libavutil", "libavutil.so.60.8.100")):
            roles = []
            for row in inputs:
                p = Path(row["object"])
                if p.parent.name != dso:
                    continue
                role = f"{dso}/{p.name}"
                assert sha256(p) == row["sha256"]
                artifacts[role] = p
                roles.append(role)
            artifacts[dso] = DEFAULT_LIBS/name
            graphs.append({"id": dso, "objects": roles, "final_elf": dso})
        final = self.reports(override(self.baseline/"ffmpeg-shared-symbols/manifest.json",
            self.out/"ffmpeg-graph", {"cgprofile": graphs}, artifacts))
        reports = final["extended"]["cgprofile"]
        assert [x["record_count_known"] for x in reports] == [60, 29]
        assert sum(g["weight_sum_known"] for g in reports) == 305
        assert sum(g["distinct_executable_input_sections"] for g in reports) == 12
        assert sum(g["callee_final_dynsym_counts"].get("UND", 0) for g in reports) == 31
        assert all(g["linked_graph"]["resolution"] == "UNKNOWN" for g in reports)
        assert sum(o["relocations"] for g in reports for o in g["objects"]) == 178
        f = next(iter(artifacts.values()))
        elf = ELF(f)
        section = next(s for s in elf.sections if s.kind == CG_PROFILE)
        malformed = self.out/"derived-malformed-profile.o"
        contents = bytearray(elf.data)
        rela = next(s for s in elf.sections if s.kind in (4,9) and elf.sections[s.info] == section)
        contents[rela.offset+4:rela.offset+8] = b"\xff"*4
        malformed.write_bytes(contents)
        assert object_profile(malformed)["status"] == "INVALID"
        assert object_profile(DEFAULT_PROBE/"native.o")["status"] == "NO_SECTION"
        assert object_profile(DEFAULT_PROBE/"thinlto.o")["status"] == "BITCODE_BACKEND_REQUIRED"
        assert list(crel_rows(bytes([19,1,1,1,1]), 64)) == [(0,1,0),(0,2,0)]
        rela = pack("<QQq",8,3<<32,0) + pack("<QQq",8,9<<32,0)
        elf_header = SimpleNamespace(machine=183, is_64=True, endian="<",
            slice=lambda pos,size: rela[pos:pos+size],
            unpack=lambda fmt,pos: unpack_from("<"+fmt,rela,pos))
        assert relocation_rows(elf_header,SimpleNamespace(kind=4,entry_size=24,size=48,offset=0)) == [
            (8,3,0),(8,9,0)]
        self.record("V07", "PASS", "REAL_ELF_REL_AND_DERIVED_INVALID_CREL", "89 records, 178 relocations, weight 305. Invalid input differs from absent and bitcode.")
        self.record("V07-thinlto", "BLOCKED", "NO_RETAINED_BACKEND_OBJECT", "No retained ThinLTO CGProfile backend or real RELA/CREL product sample.")

    def graph_filters(self):
        sections = {1: MapSection(1,10,".text","one",0,4,1),
                    2: MapSection(2,10,".text","two",4,4,1),
                    3: MapSection(3,10,".text","three",8,4,1),
                    4: MapSection(4,11,".text.cold","four",12,4,1)}
        domains = {1:("a",), 2:("a",), 3:("b",), 4:("c",)}
        nodes = {( "o", i): {"state": "LIVE", "map_row": 1 if i == 6 else i} for i in (1,2,3,4,6)}
        nodes["o",5] = {"state":"GC_DISCARDED"}
        nodes["o",7] = {"state":"SHARED_IMPORT"}
        inputs = [(1,2,2),(6,2,3),(1,6,10),(2,1,0),(1,3,2),(1,4,5),(1,5,8),(1,7,9),(8,1,2)]
        records = [("o", {"from":{"index":a},"to":{"index":b},"weight":w}) for a,b,w in inputs]
        result = section_graph(records,nodes,sections,domains,{1:0})
        assert result["pair_classes"] == {"CDSORT_SAME_ISD": 1,"SELF_EDGE":1,"ZERO_WEIGHT":1,
                                          "CDSORT_CROSS_ISD":1,"CROSS_OUTPUT":1}
        pair = next(p for p in result["pairs"] if p["to_map_row"] == 2)
        assert pair["weight"] == 5 and pair["known_explicit_ranked_endpoints"] == 1
        assert result["resolution"] == "PARTIAL" and result["unresolved_records"] == 1
        assert result["actual_cdsort_ranked_sections"] is None
        proof = {"map_sha256": "same", "nodes": [
                 {"object": "o", "symbol_index": 6, "state": "LIVE", "map_row": 1,
                  "folded_input": "duplicate", "reference_role": "proof", "reference": "derived"}]}
        assert resolved_nodes(proof, nodes, sections, {1:["duplicate"]}, {"proof": None},
                              {"map":"same"})["o",6]["map_row"] == 1
        try:
            resolved_nodes(proof, nodes, sections, {}, {"proof": None}, {"map": "same"})
        except ValueError as error:
            assert "requires ICF fold evidence" in str(error)
        else:
            raise AssertionError("ICF evidence was not enforced")
        dump(self.out/"derived-graph-filter-result.json", result)
        self.record("V08", "PASS", "DERIVED_GRAPH", "Canonical pair merging, GC/ICF, zero/self, cross-output vs cross-ISD and UNKNOWN independently exercised.")
        self.record("V08-effect", "BLOCKED", "NO_RETAINED_LINK_RESOLUTION", "FFmpeg final glyphs do not prove canonical graph or actual sorter ranks.")

    def layout_gates(self):
        real = self.reports(override(self.baseline/"native.B/manifest.json",
                                    self.out/"native-arm-gates", {}))
        cap = real["capability"]
        for args,error in [
            (["--bp-startup-sort=function"], "startup_requires_irpgo"),
            (["--bp-startup-sort=bad"], "invalid_bp_mode"),
            (["--bp-startup-sort=function","--irpgo-profile=p","--call-graph-ordering-file=g"],
             "bp_conflicts_with_explicit_graph"),
            (["--symbol-ordering-file=s","--call-graph-ordering-file=g"],"orderfile_conflicts_with_explicit_graph"),
        ]:
            assert error in bp_checks(cap,args)["diagnostics"]
        bp = bp_checks(cap,["--bp-startup-sort=function","--irpgo-profile=p","--symbol-ordering-file=s"])
        assert bp["first_layout_branch"] == "BP" and bp["orderfile_overrides_base_rank"]
        assert bp["membership"] == "UNKNOWN"
        self.record("V10", "PASS", "DERIVED_ARGV_LOCKED_SOURCE", "BP branch precedence, required profile and conflicts classified. No membership/replay.")
        self.record("V10-link", "BLOCKED", "NO_RETAINED_TEMPORAL_LINK", "No observed BP link on the locked fixture.")
        spacing = 0xFD0000
        assert [arm_insert_index(n,[1,2,3],1,True,True) for n in (spacing-1,spacing,spacing+1)] == [0,2,2]
        assert arm_insert_index(spacing,[1,2,3],1,False,True) == 0
        assert arm_direct_branch("R_ARM_THM_JUMP24",0x1000,0x1080,0,True,True)["interworking_constraint"]
        assert not arm_direct_branch("R_ARM_THM_CALL",0x1000,0x1080,0,True,True)["interworking_constraint"]
        assert arm_direct_branch("R_ARM_THM_CALL",0x1000,0x1001001,0,True,True)["range_constraint"]
        assert not arm_direct_branch("R_ARM_THM_CALL",0x1000,0x1000FFF,0,True,True)["range_constraint"]
        actual = real["extended"]["arm_layout"]
        assert actual["section_bytes"][".ARM.exidx"] == 16 and actual["confirmed_thunk_count"] is None
        folder = self.out/"derived-arm-constraints"
        folder.mkdir()
        descriptor = folder/"SOURCE.txt"
        descriptor.write_text("Derived threshold and relocation constraints. Native ELF bound for section-byte readout only.\n")
        source = {"reference_role":"desc", "reference":"derived values for source assertions"}
        cases = [source | {"id": "at-spacing", "kind": "ISD_INSERTION", "total_bytes": spacing,
                          "unordered_sizes": [1,2,3], "ranked_count": 1,
                          "executable": True, "j1j2": True},
                 source | {"id": "state", "kind":"DIRECT_STT_FUNC_BRANCH",
                           "relocation":"R_ARM_THM_JUMP24", "site":0x1000, "destination_with_state":0x1080,
                           "addend":0, "j1j2":True, "has_blx":True}]
        receipt = dump(folder/"arm.json", {"elf_sha256": real["inputs"]["elf"], "cases":cases})
        modeled = self.reports(override(self.baseline/"native.B/manifest.json", folder,
                                        {"arm_layout":{"receipt":"arm"}},
                                        {"arm": receipt, "desc": descriptor}, "DERIVED_ARM_CONSTRAINTS"))
        constraints = modeled["extended"]["arm_layout"]["modeled_constraints"]
        assert constraints[0]["expected_insert_index"] == 2 and constraints[1]["interworking_constraint"]
        self.record("V12", "PASS", "REAL_ELF_DERIVED_BRANCH_MODEL", "ISD threshold/control and direct branch constraints checked with derived inputs. Read retained .ARM.exidx.")
        self.record("V12-link", "BLOCKED", "NO_RETAINED_RELOCATION_PAIR", "No range/interworking paired artifact with exact relocations and final thunk attribution.")

    def run(self):
        baseline = self.v0a_regression()
        self.promotion()
        self.phase0()
        self.shared_section()
        self.retention_cases()
        self.gc()
        self.icf_and_import()
        self.ffmpeg()
        self.graph_filters()
        self.layout_gates()
        replay = [x for m in self.manifests for x in self.replay(m.parent.name,m,m.parent/"result")]
        self.record("v0b-replay", "PASS", "FRESH_CLI", f"{len(self.manifests)} manifests, {len(replay)} outputs, two identical replays.")
        dump(self.out/"reproducibility.json", {"runs_per_manifest":2,"v0a_frozen":baseline,"v0b":replay})
        dump(self.out/"test-results.json", self.results)
        with (self.out/"test-results.tsv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(self.results[0]), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(self.results)
        (self.out/"TEST_RESULTS.md").write_text("# Validator v0b acceptance\n\n"
            "| Case | Result | Source | Assertion |\n|---|---|---|---|\n" +
            "".join("| "+" | ".join(r.values())+" |\n" for r in self.results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    Suite(args.out).run()
