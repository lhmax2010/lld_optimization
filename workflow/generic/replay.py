"""Replay the same LLD archive and verify layout plus a bounded dynamic ABI signature."""
from collections import defaultdict
from pathlib import Path
import re
import shlex
import tarfile

from identity import functions, image, parse_map
from provenance import command, digest, need, sha

SYMBOL = re.compile(r"^\s*\d+:\s+[0-9a-f]+\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*)$", re.M)
DYNAMIC = {"NEEDED", "SONAME", "RPATH", "RUNPATH", "FLAGS", "FLAGS_1"}


def unpack(archive, folder, release):
    with tarfile.open(archive) as stream:
        stream.extractall(folder, filter="data")
    response = list(folder.rglob("response.txt"))
    need(len(response) == 1, "closure must have one response.txt")
    response, = response
    root = response.parent
    args = shlex.split(response.read_text())
    need(args[:2] == ["--chroot", "."] and "-shared" in args, "expected a chrooted shared-LLD replay")
    blocked = ("--symbol-ordering-file", "--irpgo-profile", "--bp-startup-sort", "--bp-compression-sort",
               "--reproduce", "--why-extract", "--dependency-file", "--time-trace")
    need(not any(arg.startswith(("@", *blocked)) for arg in args), "response has existing layout or output side effects")
    for i, arg in enumerate(args):
        if arg in ("-Map", "--Map"):
            need(i+1 < len(args) and args[i+1] == "final.map", "unapproved captured map output")
        elif arg.startswith(("-Map", "--Map")):
            need(arg in ("-Map=final.map", "--Map=final.map"), "unapproved captured map output")
    for label, obj in release["objects"].items():
        cwd = obj["tu"][0]
        relative = (release.get("build_roots", {}).get(cwd, cwd) / label).as_posix().lstrip("/")
        options = {(root/label.lstrip("/")).resolve(), (root/relative).resolve()}
        matched = {path for path in options if path.is_relative_to(root) and path.is_file()
                   and sha(path) == obj["sha256"]}
        need(len(matched) == 1, "Release ET_REL differs from captured closure")
    return root, sha(response)


def link(tool, root, folder, name, order=None):
    folder.mkdir()
    argv = [tool, "@response.txt", "--no-demangle", "-o", folder/name, "-Map", folder/"link.map"]
    used_order = None
    if order:
        staged = root/"generic-approved.order"
        need(not staged.exists(), "archive unexpectedly includes a generated Orderfile")
        staged.write_bytes(order.read_bytes())
        used_order = sha(staged)
        argv.append("--symbol-ordering-file=" + staged.name)
    result = command(argv, cwd=root)
    need(not re.search(r"warning:.*(?:symbol ordering|symbol-ordering|duplicate ordered symbol)", result.stderr, re.I),
         "LLD emitted a symbol order warning")
    (folder/"link.log").write_text(result.stdout + result.stderr)
    elf = folder/name
    bid, sections = image(elf, 3)
    need(bid, "replay ELF has no GNU Build ID")
    return {"elf_sha256": sha(elf), "map_sha256": sha(folder/"link.map"), "build_id": bid,
            "response_sha256": sha(root/"response.txt"), "used_order_sha256": used_order,
            "exec_sections": sections}


def abi(elf, readelf):
    text = command([readelf, "--wide", "--dyn-syms", "--dynamic", elf]).stdout
    entries = sorted((size, typ, bind, visibility, "UND" if sec == "UND" else "DEF", name)
                     for size, typ, bind, visibility, sec, name in SYMBOL.findall(text) if name)
    need(entries and "Dynamic section" in text, "cannot read the ELF dynamic ABI")
    dynamic = re.findall(r"\((\w+)\)\s+([^\n]+)", text)
    return entries, [(tag, value.strip()) for tag, value in dynamic if tag in DYNAMIC]


def places(folder, name, order):
    found = functions(folder/name, set(order))
    _, exec_sections = image(folder/name, 3)
    mapped = defaultdict(set)
    for row in parse_map((folder/"link.map").read_text()).values():
        if row.output in exec_sections:
            for symbol, addr, _ in row.symbols:
                if symbol in found:
                    for section, start, _ in found[symbol]:
                        if section == row.output and addr in (start, start | 1) and row.address <= start < row.address + row.size:
                            mapped[symbol].add((section, start))
    spans = []
    for symbol in order:
        definitions = found[symbol]
        need(len(definitions) == 1, f"ambiguous linked location: {symbol}")
        sec, addr, size = next(iter(definitions))
        need((sec, addr) in mapped[symbol], f"no Map/ELF placement for {symbol}")
        spans.append((sec, addr, size))
    return spans


def layout(root, name, order, readelf):
    base, variant = root/"baseline", root/"ordered"
    abi_ref = abi(base/name, readelf)
    need(abi_ref == abi(variant/name, readelf), "dynamic ABI or dependency signature changed")
    before, after = places(base, name, order), places(variant, name, order)
    by_section = defaultdict(list)
    for (original, _, _), (placed, address, _) in zip(before, after, strict=True):
        need(original == placed, "function changed output section")
        by_section[placed].append(address)
    need(all(addresses == sorted(set(addresses)) for addresses in by_section.values()),
         "actual LLD order does not match Release ranks inside output sections")
    def pages(spans, size):
        return len({page for _, address, length in spans
                    for page in range(address//size, (address+length-1)//size+1)})
    return {"abi_sha256": digest(abi_ref), "placed_ranks": len(order), "counts_by_output_section": {
        section: len(addresses) for section, addresses in sorted(by_section.items())},
        "ranked_virtual_pages": {label: {str(size): pages(spans, size) for size in (4096, 65536)}
                                 for label, spans in (("baseline", before), ("ordered", after))},
        "addresses_changed": sum(old[1] != new[1] for old, new in zip(before, after, strict=True)),
        "elf_sha256": {"baseline": sha(base/name), "ordered": sha(variant/name)},
        "map_sha256": {"baseline": sha(base/"link.map"), "ordered": sha(variant/"link.map")}}
