#!/usr/bin/env python3
"""Read-only ELF32 ARM RELRO page attribution for G0 hash-matched files."""
import bisect
import collections
import csv
import hashlib
import importlib.util
import json
import pathlib
import struct

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
G0_DIR = ROOT / "experiments/system_runtime_memory_hotspots/g0/run_20261203_root"
G0_ELF_CSV = G0_DIR / "elf-hotspots-top30.csv"
G0_PARSER = G0_DIR / "analyze.py"
SAMPLES = ROOT / "experiments/quickbuild_image_validation/p0/samples/baseline"
TARGETS = {
    "/usr/share/chromium-efl/lib/libchromium-impl.so": SAMPLES / "18760-libchromium-impl.so",
    "/usr/share/chromium-efl/lib/libv8.so": SAMPLES / "18762-libv8.so",
    "/usr/share/chromium-efl/lib/libnode.so": SAMPLES / "18761-libnode.so",
}
PAGE = 4096
R_ARM_RELATIVE = 23
SHF_ALLOC = 2


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


class Elf32:
    def __init__(self, path):
        self.path = path
        self.data = path.read_bytes()
        d = self.data
        if d[:5] != b"\x7fELF\x01" or d[5] != 1:
            raise ValueError("expected ELF32 little-endian")
        fields = struct.unpack_from("<16sHHIIIIIHHHHHH", d)
        _, _, machine, _, _, phoff, shoff, _, _, phentsize, phnum, shentsize, shnum, shstrndx = fields
        if machine != 40 or phentsize != 32 or shentsize != 40:
            raise ValueError("expected ARM ELF32 normal headers")
        self.phdrs = [struct.unpack_from("<IIIIIIII", d, phoff + i * phentsize) for i in range(phnum)]
        self.shdrs = [struct.unpack_from("<IIIIIIIIII", d, shoff + i * shentsize) for i in range(shnum)]
        if shstrndx >= shnum:
            raise ValueError("extended section numbering unsupported")
        names = self.section_bytes(self.shdrs[shstrndx])
        self.sections = []
        for h in self.shdrs:
            end = names.find(b"\0", h[0])
            name = names[h[0]:end].decode(errors="replace") if end >= 0 else "UNKNOWN"
            self.sections.append(dict(name=name, type=h[1], flags=h[2], addr=h[3], offset=h[4],
                                      size=h[5], link=h[6], entsize=h[9], header=h))
        relro = [h for h in self.phdrs if h[0] == 0x6474e552]
        if len(relro) != 1:
            raise ValueError("expected one PT_GNU_RELRO")
        self.relro = relro[0]
        _, self.relro_offset, self.relro_start, _, _, memsz, _, _ = self.relro
        self.relro_end = self.relro_start + memsz
        self.allocated = sorted((s for s in self.sections if s["flags"] & SHF_ALLOC and s["size"]), key=lambda s: s["addr"])
        self.addrs = [s["addr"] for s in self.allocated]
        self.symbols = self.read_symbols()
        self.symbol_starts = [s[0] for s in self.symbols]

    def section_bytes(self, h):
        return self.data[h[4]:h[4] + h[5]]

    def read_symbols(self):
        result = []
        for sec in self.sections:
            if sec["type"] not in (2, 11) or sec["entsize"] != 16 or sec["link"] >= len(self.sections):
                continue
            strings = self.section_bytes(self.shdrs[sec["link"]])
            b = self.section_bytes(sec["header"])
            for i in range(0, len(b), 16):
                name_offset, value, size, info, _, shndx = struct.unpack_from("<IIIBBH", b, i)
                if not (size and shndx and shndx < len(self.sections)) or name_offset >= len(strings):
                    continue
                end = strings.find(b"\0", name_offset)
                name = strings[name_offset:end].decode(errors="replace") if end >= 0 else ""
                if name:
                    result.append((value, value + size, name, info & 15))
        return sorted(result)

    def section_at(self, addr):
        i = bisect.bisect_right(self.addrs, addr) - 1
        if i < 0:
            return "UNKNOWN"
        sec = self.allocated[i]
        return sec["name"] if addr < sec["addr"] + sec["size"] else "UNKNOWN"

    def symbol_at(self, addr):
        i = bisect.bisect_right(self.symbol_starts, addr) - 1
        # Aliased weak/exported symbols may share a start. A small local search
        # avoids assigning a different neighboring object to a relocation.
        for j in range(i, max(-1, i - 8), -1):
            start, end, name, _ = self.symbols[j]
            if start <= addr < end:
                return name
        return ""

    def relocations(self):
        for sec in self.sections:
            if sec["type"] not in (9, 4):
                continue
            expected = 8 if sec["type"] == 9 else 12
            if sec["entsize"] != expected:
                raise ValueError("unexpected REL/RELA entry size")
            start, end = sec["offset"], sec["offset"] + sec["size"]
            for pos in range(start, end, expected):
                offset, info = struct.unpack_from("<II", self.data, pos)
                yield offset, info & 255, sec["name"]


def category(section, symbol):
    if section in (".got", ".got.plt"):
        return "GOT"
    if section in (".init_array", ".fini_array", ".preinit_array"):
        return "init_fini_array"
    if section == ".dynamic":
        return "dynamic_metadata"
    if section == ".data.rel.ro":
        if symbol.startswith(("_ZTV", "_ZTT")):
            return "vtable_named"
        if symbol.startswith("_ZTI"):
            return "RTTI_named"
        if any(token in symbol.lower() for token in ("switch.table", "lookup.table", "llvm.lookup")):
            return "lookup_table_candidate_named"
        if any(token in symbol.lower() for token in ("dispatchtable", "functiontable", "callbacktable")):
            return "function_pointer_table_candidate_named"
        if symbol:
            return "global_object_named"
        return "data_rel_ro_symbol_unknown"
    return "other_relro_section"


def g0_rows():
    spec = importlib.util.spec_from_file_location("g0_analyze", G0_PARSER)
    g0 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g0)
    result = collections.defaultdict(list)
    for index in (1, 2, 3):
        _, blocks = g0.read_blocks(G0_DIR / f"snapshot-{index}.txt.gz")
        for (pid, kind), (body, rc) in blocks.items():
            if kind != "smaps" or rc or not pid.isdigit():
                continue
            for item in g0.parse_smaps(body):
                if item["header"][6] in TARGETS:
                    result[(index, item["header"][6])].append((int(pid), item))
    return result


def main():
    inventory = {row["path"]: row for row in csv.DictReader(G0_ELF_CSV.open())}
    g0 = g0_rows()
    totals, categories, pages, measurements, named_evidence = [], [], [], [], []
    for path, file in TARGETS.items():
        sha = hashlib.sha256(file.read_bytes()).hexdigest()
        record = inventory[path]
        if sha != record["device_sha256"] or not record["inventory_match"].startswith("HASH_MATCH"):
            raise ValueError("device/file hash mismatch: " + path)
        elf = Elf32(file)
        site_counts = collections.Counter()
        type_counts = collections.Counter()
        page_types = collections.defaultdict(set)
        page_counts = collections.Counter()
        page_reloc_types = collections.defaultdict(collections.Counter)
        named_counts = collections.Counter()
        total_rel = 0
        total_relative = 0
        relro_rel = 0
        for offset, typ, source in elf.relocations():
            total_rel += 1
            total_relative += typ == R_ARM_RELATIVE
            if not elf.relro_start <= offset < elf.relro_end:
                continue
            relro_rel += 1
            section = elf.section_at(offset)
            symbol = elf.symbol_at(offset) if section == ".data.rel.ro" else ""
            cls = category(section, symbol)
            if symbol and cls not in ("data_rel_ro_symbol_unknown",):
                named_counts[(cls, symbol)] += 1
            page = offset // PAGE
            site_counts[cls] += 1
            type_counts[typ] += 1
            page_types[page].add(cls)
            page_counts[page] += 1
            page_reloc_types[page][typ] += 1
        if total_relative != int(record["exact_elf_relative_count"]):
            raise AssertionError("relative relocation count differs from saved inventory: " + path)
        if sum(site_counts.values()) != relro_rel or sum(page_counts.values()) != relro_rel:
            raise AssertionError("RELRO relocation site conservation failed: " + path)
        relro_pages = set(range(elf.relro_start // PAGE, (elf.relro_end + PAGE - 1) // PAGE))
        relocated_pages = set(page_types)
        if not relocated_pages <= relro_pages:
            raise AssertionError("relocation page outside PT_GNU_RELRO")
        if sum(len(cats) == 1 for cats in page_types.values()) + sum(len(cats) > 1 for cats in page_types.values()) != len(relocated_pages):
            raise AssertionError("exclusive/mixed page partition failed")
        for page in sorted(relocated_pages):
            classes = sorted(page_types[page])
            pages.append(dict(elf=path, device_sha256=sha, page_vaddr=f"0x{page*PAGE:08x}",
                              category="mixed" if len(classes) > 1 else classes[0],
                              category_membership=";".join(classes),
                              relocations=page_counts[page], relative_relocations=page_reloc_types[page][R_ARM_RELATIVE],
                              other_relocations=page_counts[page]-page_reloc_types[page][R_ARM_RELATIVE]))
        for cls, count in sorted(site_counts.items()):
            members = {page for page, cats in page_types.items() if cls in cats}
            exclusive = {page for page in members if len(page_types[page]) == 1}
            categories.append(dict(elf=path, device_sha256=sha, category=cls,
                                   relocation_sites=count, page_membership=len(members),
                                   exclusive_pages=len(exclusive), mixed_pages=len(members-exclusive),
                                   caveat="page_membership overlaps; sum only exclusive pages plus global mixed union"))
        for (cls, symbol), count in named_counts.most_common(30):
            named_evidence.append(dict(elf=path, category=cls, symbol=symbol,
                                       relocation_sites=count, evidence="defined dynamic symbol range only"))
        measured = []
        mapped_counts = []
        file_start = elf.relro_offset // PAGE * PAGE
        file_end = (elf.relro_offset + (elf.relro_end - elf.relro_start) + PAGE - 1) // PAGE * PAGE
        for snapshot in (1, 2, 3):
            entries = g0[(snapshot, path)]
            direct = [(pid, item) for pid, item in entries
                      if item["header"][2] == "r--p" and int(item["header"][3], 16) == file_start
                      and int(item["header"][1], 16)-int(item["header"][0], 16) == file_end-file_start]
            if len(direct) != 1:
                raise ValueError("cannot uniquely match RELRO VMA: " + path)
            mapped_counts.append(len({pid for pid, _ in direct}))
            pid, item = direct[0]
            metrics = item["metrics"]
            measured.append(metrics["Private_Dirty"])
            measurements.append(dict(snapshot=snapshot, elf=path, device_sha256=sha,
                                     pid=pid, vma_start="0x"+item["header"][0], vma_end="0x"+item["header"][1],
                                     file_offset="0x"+item["header"][3], vma_private_dirty_kib=metrics["Private_Dirty"],
                                     vma_pss_kib=metrics["Pss"], vma_rss_kib=metrics["Rss"],
                                     mapped_processes=mapped_counts[-1]))
        totals.append(dict(elf=path, device_sha256=sha, g0_mapped_processes=max(mapped_counts),
                           g0_relro_vma_private_dirty_kib_median=sorted(measured)[1],
                           pt_gnu_relro_pages=len(relro_pages), relocated_relro_pages=len(relocated_pages),
                           relro_relative_sites=type_counts[R_ARM_RELATIVE],
                           relro_other_sites=relro_rel-type_counts[R_ARM_RELATIVE],
                           all_dynamic_relocations=total_rel, all_relative_relocations=total_relative,
                           mixed_category_pages=sum(len(x)>1 for x in page_types.values()),
                           unrelocated_relro_pages=len(relro_pages-relocated_pages),
                           symbol_table_present=any(s["type"]==2 for s in elf.sections)))
    write_csv(HERE / "cost-attribution.csv", totals)
    write_csv(HERE / "category-attribution.csv", categories)
    write_csv(HERE / "relro-pages.csv", pages)
    write_csv(HERE / "g0-relro-vmas.csv", measurements)
    write_csv(HERE / "named-symbol-evidence.csv", named_evidence)
    by_path = {item["elf"]: item for item in totals}
    ranking = []
    ordered = sorted(inventory.values(), key=lambda r: int(r["private_dirty_kib_median"]), reverse=True)
    selected = ordered[:15] + [r for r in ordered[15:] if r["path"] in by_path]
    for source in selected:
        known = by_path.get(source["path"])
        ranking.append(dict(elf=source["path"], device_sha256=source["device_sha256"],
                            hash_match=source["inventory_match"],
                            g0_file_pss_kib=source["pss_kib_median"],
                            g0_file_private_dirty_kib=source["private_dirty_kib_median"],
                            g0_mapped_processes=source["mapped_processes_max"],
                            g0_relro_vma_dirty_kib=known["g0_relro_vma_private_dirty_kib_median"] if known else "UNKNOWN",
                            unique_relocated_relro_pages=known["relocated_relro_pages"] if known else "UNKNOWN",
                            decision="symbolized owner handoff" if known and known["relocated_relro_pages"] > 100 else
                                     ("static attribution possible" if known else
                                      ("UNKNOWN: exact saved ELF outside bounded sample set" if source["inventory_match"].startswith("HASH_MATCH") else
                                       "UNKNOWN: device ELF hash differs or unavailable"))))
    write_csv(HERE / "candidate-ranking.csv", ranking)
    (HERE / "analysis-summary.json").write_text(json.dumps(dict(elfs=totals,
        category_rows=len(categories), distinct_relocated_pages=len(pages), g0_vma_rows=len(measurements)), indent=2) + "\n")
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
