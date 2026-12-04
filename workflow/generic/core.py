#!/usr/bin/env python3
"""Manifest-driven native Orderfile generation, replay and receipt verification."""
import argparse
import csv
import fcntl
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory
from uuid import uuid4

from capture import ProfileInputs
from dependencies import dependency_lock
from identity import build, project
from inline_proofs import EXCLUDED, PROMOTED, derived_root, prove
from provenance import artifact, command, need, publish, read, sha, write
from replay import layout, link, unpack
from temporal import generate

SCHEMA = "generic-orderfile-manifest-v2"
HERE = Path(__file__).resolve().parent
ORDER_FILES = ("native.order", "release.order", "identity.tsv", "coverage.json", "identity-proofs.json",
               "dependency-lock.json")
PHASE_ERRORS = (KeyError, ValueError, OSError, tarfile.TarError)


def dso_filename(name):
    need(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_+.-]+", name)
         and name not in (".", "..") and not name.startswith("-"), "DSO name must be a portable filename")
    return name


class Inputs:
    def __init__(self, manifest, profile_factory=None):
        self.manifest = manifest
        self.manifest_sha = sha(manifest)
        data = read(manifest)
        need(data["schema"] == SCHEMA, "unknown manifest schema")
        root = manifest.parent
        self.name = dso_filename(data["dso_name"])
        self.profdata, self.linker = (artifact(root, data["tools"][key]) for key in ("llvm_profdata", "lld"))
        readelf = data["tools"].get("readelf")
        located = shutil.which("readelf")
        need(readelf or located, "readelf is unavailable")
        self.readelf = artifact(root, readelf) if readelf else Path(located).absolute()
        self.strategy = data["strategy"]
        need(self.strategy in ("llvm-bp", "google"), "unsupported generator")
        self.training, self.release = (build(root, data[k]) for k in ("training", "release"))
        self.closure = artifact(root, data["release"]["closure"])
        need("permitted_exclusions" not in data, "category-wide exclusions are forbidden in v2")
        self.profile = (ProfileInputs(root, data["profile"], self.training["build_id"])
                        if profile_factory is None else profile_factory(root, data["profile"], self.training))
        self.files = {"manifest": self.manifest, "closure": self.closure}
        self.files.update({f"profile:{label}": path for label, path in self.profile.files.items()})
        for role, build_info in (("training", self.training), ("release", self.release)):
            self.files.update({f"{role}:{label}": path for label, path in build_info["files"].items()})
        self.proofs = self.proof_configuration(root, data.get("identity_proofs"))

    def proof_configuration(self, root, requested):
        if requested is None:
            locations = {f"{role}_root": derived_root(image) for role, image in
                         (("training", self.training), ("release", self.release))}
            return locations if all(locations.values()) and find_spec("elftools") is not None else {}
        need(requested.keys() <= {"training_root", "release_root", "training_dwarf_root", "release_dwarf_root", "reference"}, "unknown proof configuration field")
        paths = {role: (root/requested[role]).absolute() for role in ("training_root", "release_root")}
        need(all(p.is_dir() for p in paths.values()), "DWARF source root unavailable")
        for role in ("training", "release"):
            key = f"{role}_dwarf_root"
            if key in requested:
                recorded = Path(requested[key])
                need(recorded.is_absolute() and ".." not in recorded.parts
                     and recorded in getattr(self, role)["build_roots"].values(),
                     "DWARF root differs from locked object build cwd")
                paths[key] = recorded
        if "reference" in requested:
            paths["reference"] = self.files["archived_inline_reference"] = artifact(root, requested["reference"])
        return paths

    def evidence(self):
        return {"manifest_sha256": self.manifest_sha, "strategy": self.strategy,
                "closure_sha256": sha(self.closure), **{
                    role: {"build_id": build["build_id"], "elf_sha256": sha(build["elf"]), "map_sha256": sha(build["map"])}
                    for role, build in (("training", self.training), ("release", self.release))}}


def published_generation(out):
    register = out/"active.json"
    need(register.is_file(), "Generation publication record is missing; regenerate")
    publication = read(register)
    need(publication.get("state") == "PUBLISHED", "Generation is not PUBLISHED; regenerate")
    payload = (out/"generation/generation.json").read_bytes()
    need(sha256(payload).hexdigest() == publication["generation_sha256"],
         "Generation receipt differs from its publication record; regenerate")
    receipt = json.loads(payload)
    need(receipt["status"] == "PASS" and receipt["generation_id"] == publication["generation_id"],
         "Generation ID or status differs from its publication record; regenerate")
    need(receipt["dependency_lock_sha256"] == publication["dependency_lock_sha256"],
         "Dependency lock differs from its Generation publication record; regenerate")
    return receipt, publication["generation_sha256"]


def verify_generation(out, data, lock):
    folder = out/"generation"
    receipt, generation_sha = published_generation(out)
    need(receipt["inputs"] == data.evidence(), "stale Generation or manifest; regenerate")
    locked = folder/"dependency-lock.json"
    need(read(locked) == lock and receipt["dependency_lock_sha256"] == sha(locked),
         "stale dependency lock; regenerate")
    need({file: sha(folder/file) for file in ORDER_FILES} == receipt["outputs"], "Generation output changed")
    return receipt, generation_sha


def make_generation(out, data, token, lock):
    (out/"rejection.json").unlink(missing_ok=True)
    with TemporaryDirectory(dir=out, prefix=".generation-") as scratch:
        folder = Path(scratch)/"bundle"
        folder.mkdir()
        _, response = unpack(data.closure, Path(scratch)/"closure", data.release)
        profile, traces, source = data.profile.native(data.profdata, Path(scratch))
        first, repeated = folder/"native.order", Path(scratch)/"repeat.order"
        ranked, generator = generate(data.profdata, profile, traces, data.strategy, first, seed=17)
        reranked, repeated_generator = generate(data.profdata, profile, traces, data.strategy, repeated, seed=412)
        need(first.read_bytes() == repeated.read_bytes() and ranked == reranked and generator == repeated_generator,
             "independent generator processes disagree")
        _, provisional, observed = project(ranked, data.training, data.release)
        proofs = prove(data, provisional)
        release, rows, coverage = project(ranked, data.training, data.release, proofs)
        coverage["original_outline_match_count"] = observed["selected_identities"]
        repeat_release, _, _ = project(reranked, data.training, data.release, proofs)
        need(repeat_release == release, "independent Release projections disagree")
        rejected = set(coverage["categories"]) - {"INCLUDED", EXCLUDED, PROMOTED}
        if not release or rejected:
            write(out/"rejection.json", {"generation_id": token, "status": "BLOCKED",
                                         "coverage": coverage, "rejected_categories": sorted(rejected),
                                         "identities": [row for row in rows if row[2] != "INCLUDED"]})
            raise ValueError(f"identity gate blocked: {', '.join(sorted(rejected)) or 'empty Release order'}")
        (folder/"release.order").write_text("\n".join(release)+"\n")
        with (folder/"identity.tsv").open("w", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(("identity", "symbol", "result", "logical_tu"))
            writer.writerows(rows)
        write(folder/"coverage.json", coverage)
        write(folder/"identity-proofs.json", proofs)
        write(folder/"dependency-lock.json", lock)
        need(dependency_lock(Inputs(data.manifest)) == lock, "dependency lock changed during Generation")
        hashes = {file: sha(folder/file) for file in ORDER_FILES}
        write(folder/"generation.json", {"status": "PASS", "generation_id": token, "dso_name": data.name,
                                          "inputs": data.evidence(), "profile": source, "tools": lock["tools"],
                                          "generator": generator, "response_sha256": response,
                                          "dependency_lock_sha256": hashes["dependency-lock.json"],
                                          "repeat": {"native_sha256": sha(repeated), "release_sha256": hashes["release.order"],
                                                     "independent_runs": 2},
                                          "outputs": hashes, "coverage": coverage})
        generation_sha = sha(folder/"generation.json")
        publish(folder, out/"generation", "generation.json")
    write(out/"active.json", {"generation_id": token, "state": "PUBLISHED", "generation_sha256": generation_sha,
                             "dependency_lock_sha256": hashes["dependency-lock.json"]})
    return f"Generated {out/'generation/release.order'} | {len(release)}/{len(ranked)} | SHA256 {hashes['release.order']}"


def make_replay(out, data, token, lock):
    try:
        generation, generation_sha = verify_generation(out, data, lock)
        order = out/"generation/release.order"
        with TemporaryDirectory(dir=out, prefix=".replay-") as scratch:
            folder = Path(scratch)/"bundle"
            folder.mkdir()
            root, response = unpack(data.closure, Path(scratch)/"closure", data.release)
            need(response == generation["response_sha256"], "closure response changed")
            orig = link(data.linker, root, folder/"baseline", data.name)
            need(orig["elf_sha256"] == generation["inputs"]["release"]["elf_sha256"] and
                 orig["map_sha256"] == generation["inputs"]["release"]["map_sha256"],
                 "supplied Release ELF or Map differs from exact replay")
            variant = link(data.linker, root, folder/"ordered", data.name, order)
            need(variant["used_order_sha256"] == generation["outputs"]["release.order"], "LLD order bytes changed")
            actual_layout = layout(folder, data.name, order.read_text().splitlines(), data.readelf)
            write(folder/"layout.json", actual_layout)
            current = Inputs(data.manifest)
            need(verify_generation(out, current, dependency_lock(current))[1] == generation_sha,
                 "generation changed during replay")
            write(folder/"link.json", {"attempt_id": token, "generation_sha256": generation_sha,
                                      "baseline": orig, "ordered": variant, "layout_sha256": sha(folder/"layout.json"),
                                      "dependency_lock_sha256": generation["dependency_lock_sha256"]})
            publish(folder, out/"replay", "link.json")
    except (ValueError, KeyError, OSError):
        write(out/"attempt.json", {"attempt_id": token, "state": "FAILED"})
        raise
    write(out/"attempt.json", {"attempt_id": token, "state": "PUBLISHED"})
    print(f"Replayed {out/'replay/ordered'/data.name} | {actual_layout['placed_ranks']} placed")


def verify_replay(out, data, lock):
    generation, generation_sha = verify_generation(out, data, lock)
    register, folder = read(out/"attempt.json"), out/"replay"
    receipt = read(folder/"link.json")
    need(register["state"] == "PUBLISHED" and register["attempt_id"] == receipt["attempt_id"]
         and generation_sha == receipt["generation_sha256"]
         and receipt["dependency_lock_sha256"] == generation["dependency_lock_sha256"], "stale replay or failed attempt")
    need(receipt["baseline"]["elf_sha256"] == generation["inputs"]["release"]["elf_sha256"] and
         receipt["baseline"]["map_sha256"] == generation["inputs"]["release"]["map_sha256"],
         "baseline receipt diverges from the manifest")
    for variant in ("baseline", "ordered"):
        entry = receipt[variant]
        need(entry["response_sha256"] == generation["response_sha256"] and
             sha(folder/variant/data.name) == entry["elf_sha256"] and
             sha(folder/variant/"link.map") == entry["map_sha256"], "replay ELF/Map/response changed")
    need(receipt["ordered"]["used_order_sha256"] == generation["outputs"]["release.order"],
         "replay used a different order")
    actual = layout(folder, data.name, (out/"generation/release.order").read_text().splitlines(), data.readelf)
    need(sha(folder/"layout.json") == receipt["layout_sha256"] and actual == read(folder/"layout.json"),
         "actual layout or ABI differs from the receipt")
    current = Inputs(data.manifest)
    need(verify_generation(out, current, dependency_lock(current))[1] == generation_sha,
         "generation changed during verification")
    print(f"PASS | {data.name} | {generation['inputs']['strategy']} | {actual['placed_ranks']} placed | {generation_sha}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("generate", "replay", "verify"))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        out = args.out.resolve()
        out.mkdir(parents=True, exist_ok=True)
        with (out/".generic.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            token = uuid4().hex
            if args.phase == "generate":
                register = out/"active.json"
                write(register, {"generation_id": token, "state": "STARTED"})
                try:
                    data = Inputs(args.manifest.resolve())
                    message = make_generation(out, data, token, dependency_lock(data))
                except PHASE_ERRORS:
                    write(register, {"generation_id": token, "state": "FAILED"})
                    raise
                print(message)
            elif args.phase == "replay":
                write(out/"attempt.json", {"attempt_id": token, "state": "STARTED"})
                published_generation(out)
                data = Inputs(args.manifest.resolve())
                make_replay(out, data, token, dependency_lock(data))
            else:
                published_generation(out)
                data = Inputs(args.manifest.resolve())
                verify_replay(out, data, dependency_lock(data))
    except PHASE_ERRORS as exc:
        parser.exit(1, f"BLOCKED: {exc}\n")


if __name__ == "__main__":
    main()
