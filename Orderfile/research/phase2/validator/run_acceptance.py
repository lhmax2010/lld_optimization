"""Exercise v0a with retained ELF links, and derived parser/decision fixtures."""

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from capabilities import SOURCE_SEMANTICS, evaluate
from elf import ELF
from layout import page_count, pair_counts, parse_icf, parse_map
from validate import analyze, get_diagnostics, parse_orderfile, sha256, write_report

DEFAULT_PROBE = Path("/review-inputs/armv7l-probe")
DEFAULT_LIBS = Path("/review-inputs/ffmpeg-install/usr/lib")
DEFAULT_LINKER = Path("/review-inputs/llvm-toolchain/usr/bin/ld.lld")


class Acceptance:
    def __init__(self, out, probe, libs, linker):
        self.out, self.probe, self.libs, self.linker = out, probe, libs, linker
        self.profiles = out.parent
        self.results = []
        self.manifests = []

    def artifact(self, path, content):
        path.write_text(content, encoding="utf-8")
        return path

    def manifest(self, name, inputs, cwd=None, identified=False, target=None):
        case = self.out / name
        case.mkdir(exist_ok=True)
        profile = {"id": "reference-output-only"}
        if identified:
            profile = {"id": "pinned-tizen-22.1.8", "semantics": SOURCE_SEMANTICS,
                       "version_contains": "LLD 22.1.8"}
            inputs |= {"linker": self.linker, "linker_version": self.profiles / "platform-ld.version.txt",
                       "linker_help": self.profiles / "platform-ld.help.txt"}
        manifest = {
            "schema": 1, "link_id": name, "linker_profile": profile,
            "target": target or {},
            "inputs": {key: {"path": os.path.relpath(path, case), "sha256": sha256(path)}
                       for key, path in inputs.items()},
        }
        if cwd:
            manifest["argv_cwd"] = os.path.relpath(cwd, case)
        path = self.artifact(case / "manifest.json", json.dumps(manifest, sort_keys=True, indent=2) + "\n")
        self.manifests.append(path)
        return path

    def run(self, manifest):
        report = analyze(manifest)
        write_report(report, manifest.parent / "result")
        return report

    def pinned(self, key, name=None, with_isd=True):
        prefix = self.probe / key
        directory = prefix.parent
        stem = prefix.name
        artifacts = {"elf": directory / f"{stem}.so", "map": directory / f"{stem}.map",
                     "argv": directory / f"{stem}.argv",
                     "orderfile": directory / ("promoted.orderfile" if directory != self.probe else "probe.orderfile")}
        link_log = directory / f"{stem}.link.log"
        if link_log.is_file():
            artifacts["link_log"] = link_log
        name = name or key
        if with_isd:
            originals = (["one.o", "two.o"] if directory != self.probe else
                         ["thinlto.o"] if stem.startswith("thinlto") else ["native.o"])
            artifacts.update({obj: directory / obj for obj in originals})
            receipt = {
                "map_sha256": sha256(artifacts["map"]), "script_state": "no_sections",
                "reference": "Retained complete argv and inspected original input magic, "
                             "LLD OutputSections.cpp:105–112, Driver.cpp:245–264",
                "positional_inputs": [{"arg": obj, "role": obj} for obj in originals],
            }
            case = self.out / name
            case.mkdir(exist_ok=True)
            artifacts["layout_evidence"] = self.artifact(case / "script-receipt.json", json.dumps(receipt, indent=2) + "\n")
        return self.manifest(name, artifacts, cwd=directory, identified=True, target={"machine": 40})

    def ffmpeg_inputs(self, name="libavcodec.so.62.11.100"):
        return {"elf": self.libs / name, "debuginfo": self.libs / "debug/usr/lib" / (name + ".debug")}

    def input_order(self, name, content):
        case = self.out / name
        case.mkdir(exist_ok=True)
        return self.artifact(case / "fixture.orderfile", content)

    def record(self, identifier, scope, details):
        self.results.append({"id": identifier, "result": "PASS", "scope": scope, "details": details})

    def V01(self):
        entries, counts = parse_orderfile(b" # note\r\n\n gamma \r\nbeta\ngamma\nalpha # inline\n")
        assert list(entries) == ["gamma", "beta", "alpha # inline"]
        assert counts == {"raw_lines": 6, "blank": 1, "comment": 1, "duplicate": 1}
        assert entries["gamma"]["duplicate_lines"] == [5]
        log = self.artifact(self.out / "derived-duplicate.log",
                            "ld.lld: warning: fixture.orderfile: duplicate ordered symbol: gamma\n")
        assert get_diagnostics({"link_log": log})[1]["gamma"][0]["kind"] == "LINKER_DUPLICATE"
        reports = {case: self.run(self.pinned(case)) for case in ("native.A", "native.B", "thinlto.A", "thinlto.B")}
        for variant in ("native", "thinlto"):
            a, b = reports[f"{variant}.A"], reports[f"{variant}.B"]
            order = lambda r: [e["name"] for e in sorted(
                (e for e in r["entries"] if e["candidates"]),
                key=lambda e: e["candidates"][0]["address"])]
            assert order(a) == ["alpha", "beta", "gamma"]
            assert order(b) == ["gamma", "beta", "alpha"]
            assert next(e for e in b["entries"] if e["name"] == "absent_deliberately")["linker_lookup"] == "MISSING_DIAGNOSTIC"
            assert b["summary"]["O"] == 3 and b["isd_compliance"]["inversions"] == 0
            assert b["isd_compliance"]["comparable"] == 3
            assert b["page_footprint"]["matched_functions"]["virtual_bytes"] == 16
        assert page_count([(4095, 4096), (4095, 4096)], 4096) == 1
        assert page_count([(65535, 65537)], 65536) == 2
        self.record("V01", "retained Native/ThinLTO A/B + derived text",
                    "Both A/B layouts and missing diagnostics agree. Duplicate/inline comment and boundary checks exercised offline.")

    def V02(self):
        a = self.run(self.pinned("promotion/A", "promotion-A"))
        b = self.run(self.pinned("promotion/B", "promotion-B"))
        assert next(e for e in b["entries"] if e["name"] == "leaf")["linker_lookup"] == "MISSING_DIAGNOSTIC"
        match = next(e for e in b["entries"] if e["name"].startswith("leaf.llvm."))
        assert match["match"] == "EXACT_UNIQUE" and b["isd_compliance"]["comparable"] == 1
        a_by_name = {e["name"]: e for e in a["entries"]}
        b_by_name = {e["name"]: e for e in b["entries"]}
        def va(items, name):
            return items[name]["candidates"][0]["address"]
        assert va(a_by_name, match["name"]) < va(a_by_name, "exported_entry")
        assert va(b_by_name, "exported_entry") < va(b_by_name, match["name"])
        report = self.run(self.manifest("ffmpeg-shared-symbols", self.ffmpeg_inputs() |
                        {"orderfile": self.input_order("ffmpeg-shared-symbols",
                                      "idct16x16_dc_add_neon\n__addsf3\n__aeabi_fadd\n")}))
        matches = {e["name"]: e for e in report["entries"]}
        assert matches["idct16x16_dc_add_neon"]["match"] == "EXACT_AMBIGUOUS"
        assert len(matches["idct16x16_dc_add_neon"]["candidates"]) >= 2
        assert all(c["binding"] == 0 for c in matches["idct16x16_dc_add_neon"]["candidates"])
        assert report["summary"]["O"] == 0
        assert pair_counts([(0, 5), (0, 1), (1, 1), (2, 2)]) == {
            "comparable": 4, "inversions": 2, "address_ties": 1, "rank_ties": 1}
        self.record("V02", "retained promotion A/B and FFmpeg debuginfo + rank unit test",
                    "Exact promotion moves. Bare name warned. Two real STB_LOCAL definitions retained; equal ranks excluded.")

    def V05(self):
        report = json.loads((self.out / "ffmpeg-shared-symbols/result/report.json").read_text())
        both = [e for e in report["entries"] if e["name"] in {"__addsf3", "__aeabi_fadd"}]
        assert all(e["alias"] == "COLOCATED_ADDRESS" and "icf_representative" not in e for e in both)
        assert both[0]["candidates"][0]["value"] == both[1]["candidates"][0]["value"]
        expected = both[0]["candidates"][0]
        name, addr, size = expected["output"], expected["address"], expected["size"]
        case = self.out / "derived-icf"
        case.mkdir()
        order = self.input_order("derived-icf", "__aeabi_fadd\n__addsf3\n")
        header = "VMA LMA Size Align Out In Symbol\n"
        row = f"{addr:x} {addr:x} {size:x} 2"
        thumb = f"{addr+1:x} {addr+1:x} {size:x} 1"
        text = header + f"{row} {name}\n{row}         a.o:(.text.a)\n"
        text += f"{thumb}                 __addsf3\n{thumb}                 __aeabi_fadd\n"
        map_path = self.artifact(case / "derived.map", text)
        log = self.artifact(case / "derived.log",
                            "selected section a.o:(.text.a)\n  removing identical section b.o:(.text.b)\n")
        argv = self.artifact(case / "derived.argv", f"-Map\nderived.map\n--symbol-ordering-file={order}\n--icf=all\n")
        layout = self.artifact(case / "layout.json", json.dumps(
            {"map_sha256": sha256(map_path), "isds": [
                {"map_row": 3, "isd": "test", "reference": "derived ICF diagnostic fixture"}]}) + "\n")
        test = self.run(self.manifest("derived-icf", self.ffmpeg_inputs() |
                                      {"orderfile": order, "map": map_path, "link_log": log,
                                       "argv": argv, "layout_evidence": layout},
                                      cwd=case, identified=True))
        assert parse_icf(log.read_text(), parse_map(text))[3] == ["b.o:(.text.b)"]
        assert all(e["icf_representative"]["map_row"] == 3 for e in test["entries"])
        assert len(test["isd_compliance"]["ranked_sections"]) == 1
        assert test["isd_compliance"]["ranked_sections"][0]["rank"] == 0
        assert test["page_footprint"]["matched_functions"]["virtual_bytes"] == size
        self.record("V05", "retained ELF alias negative + derived map/log positive",
                    "Address alone stays unknown for ICF. Explicit fold + two map names produces one section at earliest rank.")

    def V09(self):
        p = self.pinned("native.B", "native-B-v09")
        report = self.run(p)
        assert report["capability"]["features"]["cdsort"]["configuration"]["value"] == "cdsort"
        assert report["capability"]["features"]["cdsort"]["effect"]["status"] == "UNKNOWN"
        assert report["capability"]["features"]["orderfile"]["effect"]["status"] == "UNKNOWN"
        assert report["capability"]["print_symbol_order_scope"]["value"] == "hfsort"
        inputs = {"orderfile": self.probe / "probe.orderfile",
                  "linker_help": self.profiles / "platform-ld.help.txt"}
        hashes = {"linker": sha256(self.linker)}
        inputs["linker"] = self.linker
        profile = {"id": "fixture", "semantics": SOURCE_SEMANTICS}
        for args, configuration, effect in [
            (["--call-graph-profile-sort=cdsort", "--no-call-graph-profile-sort"], "none", "DISABLED_BY_CONFIGURATION"),
            (["--no-call-graph-profile-sort", "--call-graph-profile-sort=cdsort"], "cdsort", "UNKNOWN"),
            (["--bp-startup-sort=function", "--call-graph-profile-sort=cdsort"], "cdsort", "BYPASSED_BY_BP_BRANCH"),
        ]:
            flags = evaluate(profile, inputs, hashes, args, None)["features"]
            assert flags["cdsort"]["configuration"]["value"] == configuration
            assert flags["cdsort"]["effect"]["status"] == effect
            assert flags["cdsort"]["support"]["status"] == "ADVERTISED"
        partial = evaluate(profile, inputs, hashes, ["@missing.rsp"], None)
        assert not partial["argv_complete"] and partial["features"]["cdsort"]["configuration"]["evidence"] == "UNKNOWN"
        unbound = evaluate({"id": "unknown-bundle"}, inputs, hashes, [], None)
        assert unbound["print_symbol_order_scope"]["evidence"] == "UNKNOWN"
        self.record("V09", "retained argv/help + derived flag-order cases",
                    "Default/override/BP selection evidence checked. Residual graph effect and CDSort ranks remain UNKNOWN.")

    def V11(self):
        manifest = self.pinned("native.B", "v11-no-isd", with_isd=False)
        result = self.run(manifest)
        assert result["isd_compliance"]["status"] == "UNKNOWN"
        assert result["isd_compliance"]["unknown_isd_sections"] == 3
        base = self.probe
        new = self.out / "derived-two-isds"
        new.mkdir()
        sections = [s for s in parse_map((base / "native.B.map").read_text()).values() if s.output == ".text"]
        receipt = {"map_sha256": sha256(base / "native.B.map"),
                   "isds": [{"map_row": s.row, "isd": "a" if i < 2 else "b",
                             "reference": "derived two-ISD test"}
                            for i, s in enumerate(sections)]}
        path = self.artifact(new / "layout.json", json.dumps(receipt) + "\n")
        artifacts = {"orderfile": base / "probe.orderfile", "elf": base / "native.B.so",
                     "map": base / "native.B.map", "argv": base / "native.B.argv",
                     "layout_evidence": path}
        result = self.run(self.manifest("derived-two-isds", artifacts, cwd=base, identified=True))
        assert result["isd_compliance"]["comparable"] == 1
        assert result["isd_compliance"]["cross_isd_pairs"] == 2
        obj = {"orderfile": base / "probe.orderfile", "elf": base / "native.o"}
        result = self.run(self.manifest("relocatable-input", obj))
        assert result["identity"]["elf_type"] == 1 and result["isd_compliance"]["status"] == "NOT_APPLICABLE"
        assert result["page_footprint"]["matched_functions"]["evidence"] == "UNKNOWN"
        order = self.input_order("init-fini", "_init\n_fini\n")
        init = self.run(self.manifest("init-fini", self.ffmpeg_inputs() | {"orderfile": order}))
        assert [e["candidates"][0]["output"] for e in init["entries"]] == [".init", ".fini"]
        assert all(e["layout"] == "PRESENT_NOT_ORDERABLE" for e in init["entries"])
        self.record("V11", "retained map, final ELF, object + derived ISD receipt",
                    "Unknown without receipt. Two known ISDs compare one intra-domain pair. ET_REL and .init/.fini excluded.")

    def must_fail(self, manifest, fragment):
        try:
            analyze(manifest)
        except ValueError as error:
            assert fragment in str(error), error
        else:
            raise AssertionError(f"Expected failure: {fragment}")

    def V13(self):
        files = self.ffmpeg_inputs()
        order = self.input_order("stripped", "idct16x16_dc_add_neon\n")
        stripped = self.run(self.manifest("stripped", {"elf": files["elf"], "orderfile": order}))
        assert stripped["identity"]["symbol_source"] == "elf .dynsym"
        assert stripped["entries"][0]["match"] == "UNKNOWN"
        assert "gnu_build_id" in json.loads((self.out / "ffmpeg-shared-symbols/result/report.json").read_text())["identity"]["debuginfo_checks"]
        p = self.manifest("wrong-debug", files |
                          {"orderfile": order, "debuginfo": self.ffmpeg_inputs("libavutil.so.60.8.100")["debuginfo"]})
        self.must_fail(p, "Build ID mismatch")
        p = self.manifest("wrong-build-id", files | {"orderfile": order}, target={"build_id": "00"})
        self.must_fail(p, "Build ID mismatch")
        empty = self.input_order("empty", "# no symbols\n")
        self.must_fail(self.manifest("empty", files | {"orderfile": empty}), "no symbols")
        p = self.manifest("wrong-hash", files | {"orderfile": order})
        m = json.loads(p.read_text())
        m["inputs"]["elf"]["sha256"] = "0" * 64
        self.artifact(p, json.dumps(m) + "\n")
        self.must_fail(p, "SHA256 mismatch")
        self.record("V13", "retained matched/foreign debuginfo + manifest negatives",
                    "Build ID and debuglink validated on positive pair. Mismatched pair, expected ID, bad hash and empty list block.")

    def reproducibility(self):
        records = []
        manifests = [m for m in self.manifests if (m.parent / "result").exists()]
        with tempfile.TemporaryDirectory(prefix="orderfile-v0a-") as root:
            for path in manifests:
                products = path.parent / "result"
                for repeat in ("a", "b"):
                    out = Path(root) / path.parent.name / repeat
                    subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("validate.py")),
                                    "--manifest", str(path), "--out", str(out)], check=True)
                    for file in sorted(products.iterdir()):
                        assert file.read_bytes() == (out / file.name).read_bytes(), (path, file)
                records.extend({"case": path.parent.name, "file": file.name, "sha256": sha256(file)}
                               for file in sorted(products.iterdir()))
        self.artifact(self.out / "reproducibility.json", json.dumps(
            {"runs_per_manifest": 2, "status": "BYTE_IDENTICAL", "files": records},
            sort_keys=True, indent=2) + "\n")
        self.record("REPRO", "fresh CLI subprocesses", f"{len(manifests)} manifests x two replays, {len(records)} distinct files byte-identical.")

    def run_all(self):
        for name in ("V01", "V02", "V05", "V09", "V11", "V13"):
            getattr(self, name)()
        self.reproducibility()
        self.artifact(self.out / "test-results.json", json.dumps(self.results, indent=2) + "\n")
        with (self.out / "test-results.tsv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(self.results[0]), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(self.results)
        self.artifact(self.out / "TEST_RESULTS.md", "# Validator v0a acceptance\n\n"
                      "| Case | Result | Evidence scope | Assertion |\n|---|---|---|---|\n"
                      + "".join("| " + " | ".join(row.values()) + " |\n" for row in self.results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--probe", type=Path, default=DEFAULT_PROBE)
    parser.add_argument("--libs", type=Path, default=DEFAULT_LIBS)
    parser.add_argument("--linker", type=Path, default=DEFAULT_LINKER)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    Acceptance(args.out.resolve(), args.probe.resolve(), args.libs.resolve(), args.linker.resolve()).run_all()


if __name__ == "__main__":
    main()
