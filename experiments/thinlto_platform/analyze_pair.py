#!/usr/bin/env python3
"""Compare paired RPM payload ELF sections, dynamic ABI, and load security."""

import csv
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "python-tools"))
from elftools.elf.elffile import ELFFile  # noqa: E402

SECTIONS = (".text", ".rodata", ".data", ".data.rel.ro", ".bss", ".dynsym", ".dynstr",
            ".rel.dyn", ".rela.dyn", ".relr.dyn", ".rel.plt", ".ARM.exidx", ".ARM.extab")


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def unpack_rpm(rpm, destination):
    destination.mkdir(parents=True, exist_ok=True)
    extractor = subprocess.Popen(["rpm2cpio", str(rpm)], stdout=subprocess.PIPE)
    unpack = subprocess.run(["cpio", "-idu", "--quiet", "--no-absolute-filenames"],
                            cwd=destination, stdin=extractor.stdout, capture_output=True)
    extractor.stdout.close()
    assert extractor.wait() == 0, rpm
    assert unpack.returncode == 0, (rpm, unpack.stderr.decode(errors="replace")[:1000])


def dynsym(path):
    output = subprocess.run(["readelf", "--dyn-syms", "--wide", str(path)], capture_output=True, text=True, check=True).stdout
    symbols = []
    for line in output.splitlines():
        parts = line.split(maxsplit=7)
        if len(parts) < 8 or not re.fullmatch(r"\d+:", parts[0]):
            continue
        name = re.sub(r" \(\d+\)$", "", parts[7])
        symbols.append((name, parts[3], parts[4], parts[5], parts[6]))
    return symbols


def elf_record(path):
    with path.open("rb") as file:
        elf = ELFFile(file)
        sections = {name: (elf.get_section_by_name(name).header["sh_size"] if elf.get_section_by_name(name) else 0)
                    for name in SECTIONS}
        segments = []
        for seg in elf.iter_segments():
            if seg["p_type"] in ("PT_LOAD", "PT_GNU_RELRO", "PT_GNU_STACK"):
                segments.append({"type": seg["p_type"], "offset": seg["p_offset"], "vaddr": seg["p_vaddr"],
                                 "filesz": seg["p_filesz"], "memsz": seg["p_memsz"], "flags": seg["p_flags"],
                                 "align": seg["p_align"]})
        dynamic = elf.get_section_by_name(".dynamic")
        needed, soname, tags, dynamic_flags = [], None, [], {}
        rpath, runpath = None, None
        if dynamic:
            for tag in dynamic.iter_tags():
                tags.append(tag.entry.d_tag)
                if tag.entry.d_tag == "DT_NEEDED":
                    needed.append(tag.needed)
                elif tag.entry.d_tag == "DT_SONAME":
                    soname = tag.soname
                elif tag.entry.d_tag == "DT_RPATH":
                    rpath = tag.rpath
                elif tag.entry.d_tag == "DT_RUNPATH":
                    runpath = tag.runpath
                elif tag.entry.d_tag in ("DT_FLAGS", "DT_FLAGS_1"):
                    dynamic_flags[tag.entry.d_tag] = tag.entry.d_val
        relocs = Counter()
        for sec in elf.iter_sections():
            if sec.header["sh_type"] in ("SHT_REL", "SHT_RELA"):
                for rel in sec.iter_relocations():
                    relocs[f'{sec.name}:{rel.entry.r_info_type}'] += 1
        symbols = dynsym(path)
        return {"bytes": path.stat().st_size, "sha256": sha(path), "machine": elf.header["e_machine"],
                "elfclass": elf.elfclass, "sections": sections, "segments": segments,
                "load_filesz_sum": sum(s["filesz"] for s in segments if s["type"] == "PT_LOAD"),
                "needed": needed, "soname": soname, "rpath": rpath, "runpath": runpath,
                "dynamic_tags": tags, "dynamic_flags": dynamic_flags,
                "relocation_types": dict(relocs),
                "exported_symbols": [s for s in symbols if s[4] != "UND"],
                "imported_symbols": [s for s in symbols if s[4] == "UND"],
                "has_textrel": "DT_TEXTREL" in tags,
                "has_gnu_relro": any(s["type"] == "PT_GNU_RELRO" for s in segments),
                "has_exec_stack": any(s["type"] == "PT_GNU_STACK" and s["flags"] & 1 for s in segments),
                "has_wx_load": any(s["type"] == "PT_LOAD" and s["flags"] & 3 == 3 for s in segments)}


def main(package):
    package_dir = HERE / package
    analysis = package_dir / "analysis"
    analysis.mkdir(exist_ok=True)
    raw = {}
    for side in ("baseline", "thinlto"):
        side_dir = package_dir / side
        rpms = sorted((side_dir / "rpmbuild/RPMS").rglob("*.rpm"))
        assert rpms, side_dir
        records = {}
        for rpm in rpms:
            if "debuginfo" in rpm.name or "debugsource" in rpm.name or "devel" in rpm.name:
                continue
            unpack_rpm(rpm, analysis / "extract" / side / rpm.stem)
            elf_files = {}
            for path in sorted((analysis / "extract" / side / rpm.stem).rglob("*")):
                if path.is_symlink() or not path.is_file():
                    continue
                with path.open("rb") as file:
                    if file.read(4) != b"\x7fELF":
                        continue
                elf_files[str(path.relative_to(analysis / "extract" / side / rpm.stem))] = elf_record(path)
            records[rpm.name] = {"rpm_bytes": rpm.stat().st_size, "rpm_sha256": sha(rpm), "elf": elf_files}
        raw[side] = records
    (analysis / "raw.json").write_text(json.dumps(raw, indent=2) + "\n")
    comparisons = []
    for rpm in sorted(set(raw["baseline"]) | set(raw["thinlto"])):
        a, b = raw["baseline"].get(rpm), raw["thinlto"].get(rpm)
        if a is None or b is None:
            comparisons.append({"rpm": rpm, "status": "UNPAIRED"})
            continue
        for elf_path in sorted(set(a["elf"]) | set(b["elf"])):
            x, y = a["elf"].get(elf_path), b["elf"].get(elf_path)
            if x is None or y is None:
                comparisons.append({"rpm": rpm, "elf": elf_path, "status": "UNPAIRED"})
                continue
            security = (x["has_gnu_relro"], x["has_exec_stack"], x["has_wx_load"], x["has_textrel"],
                        x["dynamic_flags"], [(s["type"], s["flags"], s["align"]) for s in x["segments"]])
            candidate_security = (y["has_gnu_relro"], y["has_exec_stack"], y["has_wx_load"], y["has_textrel"],
                                  y["dynamic_flags"], [(s["type"], s["flags"], s["align"]) for s in y["segments"]])
            exports_equal = Counter(tuple(s[:4]) for s in x["exported_symbols"]) == Counter(tuple(s[:4]) for s in y["exported_symbols"])
            imports_equal = Counter(tuple(s[:4]) for s in x["imported_symbols"]) == Counter(tuple(s[:4]) for s in y["imported_symbols"])
            required_versions_equal = {s[0].split("@")[-1] for s in x["imported_symbols"] if "@" in s[0]} == {
                s[0].split("@")[-1] for s in y["imported_symbols"] if "@" in s[0]}
            abi = (x["machine"] == y["machine"] and x["elfclass"] == y["elfclass"] and
                   x["soname"] == y["soname"] and x["needed"] == y["needed"] and
                   x["rpath"] == y["rpath"] and x["runpath"] == y["runpath"] and
                   exports_equal and required_versions_equal)
            row = {"rpm": rpm, "elf": elf_path, "status": "PAIRED", "rpm_baseline": a["rpm_bytes"],
                   "rpm_thinlto": b["rpm_bytes"], "rpm_delta": b["rpm_bytes"] - a["rpm_bytes"],
                   "elf_baseline": x["bytes"], "elf_thinlto": y["bytes"], "elf_delta": y["bytes"] - x["bytes"],
                   "text_baseline": x["sections"][".text"], "text_thinlto": y["sections"][".text"],
                   "text_delta": y["sections"][".text"] - x["sections"][".text"],
                   "load_baseline": x["load_filesz_sum"], "load_thinlto": y["load_filesz_sum"],
                   "load_delta": y["load_filesz_sum"] - x["load_filesz_sum"],
                   "abi_equal": abi, "exports_equal": exports_equal, "imports_equal": imports_equal,
                   "required_versions_equal": required_versions_equal,
                   "security_equal": security == candidate_security,
                   "relocations_equal": x["relocation_types"] == y["relocation_types"],
                   "baseline_sha256": x["sha256"], "thinlto_sha256": y["sha256"]}
            comparisons.append(row)
    (analysis / "comparison.json").write_text(json.dumps(comparisons, indent=2) + "\n")
    fields = sorted(set().union(*(row.keys() for row in comparisons)))
    with (analysis / "comparison.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(comparisons)
    for row in comparisons:
        print(row.get("rpm"), row.get("elf"), row.get("status"), row.get("elf_delta"),
              row.get("text_delta"), row.get("abi_equal"), row.get("security_equal"))


if __name__ == "__main__":
    main(sys.argv[1])
