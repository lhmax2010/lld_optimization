"""Require the exact Release reference and independently compare its deployment bytes."""
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
import json

from shared import DSOS, artifact, file_sha, read_json, require

SCHEMA = "joint-deployment-equivalence-v1"
LAYOUT_SEGMENTS = {"PT_LOAD", "PT_DYNAMIC", "PT_TLS", "PT_ARM_EXIDX", "PT_GNU_RELRO",
                   "PT_GNU_STACK", "PT_GNU_EH_FRAME", "PT_INTERP"}
SECTION_GROUPS = {
    "dynamic_symbols": (".dynsym", ".dynstr", ".gnu.hash", ".hash", ".dynamic"),
    "versions": (".gnu.version", ".gnu.version_d", ".gnu.version_r"),
    "relocations": (".rel", ".rela", ".relr", ".crel", ".android.rel", ".android.rela"),
    "abi": (".ARM.attributes", ".note.ABI-tag", ".note.gnu.property"),
    "unwind": (".ARM.exidx", ".ARM.extab", ".eh_frame", ".eh_frame_hdr", ".gcc_except_table"),
}


def _signature(elf):
    notes = elf.get_section_by_name(".note.gnu.build-id")
    require(notes is not None, "deployment ELF has no .note.gnu.build-id")
    note_records = list(notes.iter_notes())
    require(len(note_records) == 1 and note_records[0]["n_name"] == "GNU"
            and note_records[0]["n_type"] == "NT_GNU_BUILD_ID", "unexpected build ID note shape")
    note = note_records[0]
    note_start = note["n_offset"] + 12 + ((note["n_namesz"] + 3) & ~3)
    masks = [(note_start, note["n_descsz"])]
    # A stripped deployment can have a different section-header table outside PT_LOAD.
    masks.extend(((40, 8), (58, 6)) if elf.elfclass == 64 else ((32, 4), (46, 6)))

    def content(data, offset, note_only=False):
        data = bytearray(data)
        for start, size in masks[:1] if note_only else masks:
            lo, hi = max(start - offset, 0), min(start + size - offset, len(data))
            if lo < hi:
                data[lo:hi] = bytes(hi - lo)
        return sha256(data).hexdigest()

    header = {key: elf[key] for key in ("e_type", "e_machine", "e_version", "e_entry", "e_flags",
                                       "e_phoff", "e_ehsize", "e_phentsize", "e_phnum")}
    header.update(elf_class=elf.elfclass, little_endian=elf.little_endian, abi=elf["e_ident"]["EI_OSABI"],
                  abi_version=elf["e_ident"]["EI_ABIVERSION"])
    segments = []
    for segment in elf.iter_segments():
        if segment["p_type"] in LAYOUT_SEGMENTS:
            item = tuple(segment[key] for key in ("p_type", "p_flags", "p_offset", "p_vaddr", "p_paddr",
                                                "p_filesz", "p_memsz", "p_align"))
            digest = content(segment.data(), segment["p_offset"]) if segment["p_filesz"] else None
            segments.append((item, digest))
    require(any(row[0][0] == "PT_LOAD" for row in segments), "deployment ELF has no PT_LOAD")
    alloc = {}
    groups = {key: {} for key in SECTION_GROUPS}
    for section in elf.iter_sections():
        if not section["sh_flags"] & 2 and not any(section.name.startswith(prefix)
                                                 for prefixes in SECTION_GROUPS.values() for prefix in prefixes):
            continue
        entry = tuple(section[key] for key in ("sh_type", "sh_flags", "sh_addr", "sh_size", "sh_addralign", "sh_entsize"))
        digest = None if section["sh_type"] == "SHT_NOBITS" else content(section.data(), section["sh_offset"], True)
        if section["sh_flags"] & 2:
            require(section.name not in alloc, "duplicate loaded section names in deployment ELF")
            alloc[section.name] = (entry, section["sh_offset"], digest)
        for key, prefixes in SECTION_GROUPS.items():
            if section.name.startswith(prefixes):
                require(section.name not in groups[key], "duplicate ABI section names in deployment ELF")
                groups[key][section.name] = (entry, digest)
    return note["n_desc"], {"abi_header": header, "segments": segments, "alloc_sections": alloc, **groups}


def reference_output_options(argv):
    require(isinstance(argv, list) and all(isinstance(arg, str) for arg in argv)
            and argv.count("@response.txt") == 1, "reference link argv lack the frozen response")
    split = argv.index("@response.txt")
    require(split > 0 and Path(argv[split - 1]).name == "ld.lld", "reference link did not use LLD")
    args = iter(argv[split+1:])
    seen = set()
    for option in args:
        if option == "--why-extract=":
            continue
        require(option in ("-o", "-Map") and option not in seen, "unexpected reference link option")
        target = next(args, "")
        require(target and not target.startswith(("-", "@")), "reference link output path missing")
        seen.add(option)
    require(seen == {"-o", "-Map"}, "reference link needs ELF and Map output")
    return seen


def verify_equivalence(reference, deployment):
    from elftools.elf.elffile import ELFFile

    with ExitStack() as stack:
        left, right = (_signature(ELFFile(stack.enter_context(path.open("rb"))))
                       for path in (reference, deployment))
    checks = {key: left[1][key] == right[1][key] for key in left[1]}
    require(left[1]["abi_header"]["e_type"] == "ET_DYN", "deployment is not an ET_DYN image")
    require(all(checks.values()), "deployment mismatch: " + ",".join(key for key, ok in checks.items() if not ok))
    return left[0], right[0], checks


def validate_objects(provider, seal, label):
    expected = sorted(row["sha256"] for row in seal["members"] if row["elf_type"] == "ET_REL")
    actual = sorted(digest for _, digest, _ in provider["objects"].values())
    require(actual == expected and len(actual) == seal["counts"]["ET_REL"], f"{label}: ET_REL closure differs")


def validate_release(base, config, providers, fixed_publication, fixed_seals):
    """Bind each ET_REL to the published A-DEF seal and the produced Map to a specific reference ELF."""
    require(config["configuration_id"] == "A-DEF", "real generation requires the common A-DEF closure")
    receipts, lock = {}, {}
    for dso in DSOS:
        item = config["providers"][dso]
        short = dso.removeprefix("lib")
        published = fixed_publication[short]
        sealed = fixed_seals[short]
        proof_path = artifact(base, item["deployment_equivalence"])
        proof = read_json(proof_path)
        reference, deployed = providers[dso]["elf"], artifact(base, proof["deployed_elf"])
        validate_objects(providers[dso], sealed, dso)
        require(proof["schema"] == SCHEMA and proof["verdict"] == "VERIFIED_EQUIVALENT" and proof["dso"] == dso
                and proof["sealed_link_sha256"] == sealed["original_manifest_sha256"]
                and proof["linker_sha256"] == sealed["linker_sha256"]
                and proof["reproduction_sha256"] == sealed["reproduction_sha256"]
                and proof["map_sha256"] == file_sha(providers[dso]["map"])
                and proof["reference_elf_sha256"] == file_sha(reference)
                and proof["deployed_elf"]["sha256"] == published["sha256"],
                f"{dso}: unbound deployment equivalence receipt")
        ref_run = read_json(artifact(base, proof["reference_link_receipt"]))
        response_hash, = [row["sha256"] for row in sealed["members"] if row["path"].endswith("/response.txt")]
        require(ref_run["exit_code"] == 0 and ref_run["response_sha256"] == response_hash
                and not ref_run["sorting_input_sha256"]
                and reference_output_options(ref_run["argv"]) == {"-o", "-Map"}
                and ref_run["compile_profile_sha256"] == sealed["compile_profile_sha256"]
                and ref_run["map_sha256"] == proof["map_sha256"]
                and ref_run["output_sha256"] == proof["reference_elf_sha256"],
                f"{dso}: reference link provenance differs")
        ref_id, deployed_id, checks = verify_equivalence(reference, deployed)
        require(ref_id == proof["reference_build_id"] == providers[dso]["build_id"]
                and deployed_id == proof["deployed_build_id"] == published["build_id"],
                f"{dso}: reference or deployment Build ID differs")
        row = {key: proof[key] for key in ("sealed_link_sha256", "linker_sha256", "map_sha256",
                                          "reference_elf_sha256", "reference_build_id", "deployed_build_id")}
        row["deployed_elf_sha256"] = proof["deployed_elf"]["sha256"]
        row["objects"] = sorted((label, digest, tu) for label, (_, digest, tu) in providers[dso]["objects"].items())
        lock[dso] = row
        receipts[dso] = {"receipt_sha256": file_sha(proof_path), "reference_build_id": ref_id,
                         "deployed_build_id": deployed_id, "checks": checks}
    digest = sha256(json.dumps(lock, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    require(config["joint_closure_sha256"] == digest, "common three-DSO Release closure hash differs")
    return digest, receipts
