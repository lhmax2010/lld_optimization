#!/usr/bin/env python3
"""Manifest-driven native Orderfile generation, replay and receipt verification."""
import argparse
import csv
import fcntl
from pathlib import Path
import re
import tarfile
from tempfile import TemporaryDirectory
from uuid import uuid4

from identity import build, project
from provenance import artifact, command, need, publish, read, sha, write
from replay import layout, link, unpack
from temporal import generate, profile_inputs, read_temporal

SCHEMA = "generic-orderfile-manifest-v1"
HERE = Path(__file__).resolve().parent
ORDER_FILES = ("native.order", "release.order", "identity.tsv", "coverage.json")
NO_OUTLINE = {"NO_TRAINING_OUTLINE", "NO_RELEASE_OUTLINE"}


def dso_filename(name):
    need(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_+.-]+", name)
         and name not in (".", "..") and not name.startswith("-"), "DSO name must be a portable filename")
    return name


def core_hashes():
    return {p.name: sha(p) for p in sorted(HERE.glob("*.py")) if not p.name.startswith("test_")}


class Inputs:
    def __init__(self, manifest):
        self.manifest = manifest
        self.manifest_sha = sha(manifest)
        data = read(manifest)
        need(data["schema"] == SCHEMA, "unknown manifest schema")
        root = manifest.parent
        self.name = dso_filename(data["dso_name"])
        self.profdata, self.linker = (artifact(root, data["tools"][key]) for key in ("llvm_profdata", "lld"))
        self.strategy = data["strategy"]
        need(self.strategy in ("llvm-bp", "google"), "unsupported generator")
        self.training, self.release = (build(root, data[k]) for k in ("training", "release"))
        self.closure = artifact(root, data["release"]["closure"])
        self.encoding = data["profile"]["format"]
        self.profiles = profile_inputs(root, data["profile"])
        self.allow = set(data.get("permitted_exclusions", []))
        need(self.allow <= NO_OUTLINE, "only positively classified missing outlines may be excluded")

    def tools(self):
        versions = {}
        for name, path in (("llvm_profdata", self.profdata), ("lld", self.linker)):
            version = command([path, "--version"]).stdout
            need(re.search(r"\b22\.1\.8\b", version), "Phase 1 requires LLVM/LLD 22.1.8")
            versions[name] = {"version": next(row.strip() for row in version.splitlines() if "22.1.8" in row),
                              "sha256": sha(path)}
        return versions

    def evidence(self):
        return {"manifest_sha256": self.manifest_sha, "strategy": self.strategy,
                "closure_sha256": sha(self.closure), **{
                    role: {"build_id": build["build_id"], "elf_sha256": sha(build["elf"]), "map_sha256": sha(build["map"])}
                    for role, build in (("training", self.training), ("release", self.release))}}


def verify_generation(out, data):
    folder = out/"generation"
    receipt = read(folder/"generation.json")
    need(receipt["status"] == "PASS" and receipt["generation_id"] == read(out/"active.json")["generation_id"]
         and receipt["inputs"] == data.evidence() and receipt["core_sha256"] == core_hashes(),
         "stale Generation, Core or manifest; regenerate")
    need({file: sha(folder/file) for file in ORDER_FILES} == receipt["outputs"], "Generation output changed")
    return receipt, sha(folder/"generation.json")


def make_generation(out, data, token):
    (out/"rejection.json").unlink(missing_ok=True)
    tools = data.tools()
    with TemporaryDirectory(dir=out, prefix=".generation-") as scratch:
        folder = Path(scratch)/"bundle"
        folder.mkdir()
        _, response = unpack(data.closure, Path(scratch)/"closure", data.release)
        profile, traces, source = read_temporal(data.profdata, data.training["build_id"], data.profiles,
                                                data.encoding, Path(scratch))
        ranked, generator = generate(data.profdata, profile, traces, data.strategy, folder/"native.order")
        release, rows, coverage = project(ranked, data.training, data.release)
        rejected = set(coverage["categories"]) - {"INCLUDED"} - data.allow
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
        need(Inputs(data.manifest).evidence() == data.evidence(), "inputs changed during Generation")
        hashes = {file: sha(folder/file) for file in ORDER_FILES}
        write(folder/"generation.json", {"status": "PASS", "generation_id": token, "dso_name": data.name,
                                          "inputs": data.evidence(), "profile": source, "tools": tools,
                                          "generator": generator, "response_sha256": response,
                                          "core_sha256": core_hashes(),
                                          "outputs": hashes, "coverage": coverage})
        publish(folder, out/"generation", "generation.json")
    print(f"Generated {out/'generation/release.order'} | {len(release)}/{len(ranked)} | SHA256 {hashes['release.order']}")


def make_replay(out, data, token):
    try:
        generation, generation_sha = verify_generation(out, data)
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
            actual_layout = layout(folder, data.name, order.read_text().splitlines())
            write(folder/"layout.json", actual_layout)
            need(verify_generation(out, Inputs(data.manifest))[1] == generation_sha, "generation changed during replay")
            write(folder/"link.json", {"attempt_id": token, "generation_sha256": generation_sha,
                                      "baseline": orig, "ordered": variant, "layout_sha256": sha(folder/"layout.json")})
            publish(folder, out/"replay", "link.json")
    except (ValueError, KeyError, OSError):
        write(out/"attempt.json", {"attempt_id": token, "state": "FAILED"})
        raise
    write(out/"attempt.json", {"attempt_id": token, "state": "PUBLISHED"})
    print(f"Replayed {out/'replay/ordered'/data.name} | {actual_layout['placed_ranks']} placed")


def verify_replay(out, data):
    generation, generation_sha = verify_generation(out, data)
    register, folder = read(out/"attempt.json"), out/"replay"
    receipt = read(folder/"link.json")
    need(register["state"] == "PUBLISHED" and register["attempt_id"] == receipt["attempt_id"]
         and generation_sha == receipt["generation_sha256"], "stale replay or failed attempt")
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
    actual = layout(folder, data.name, (out/"generation/release.order").read_text().splitlines())
    need(sha(folder/"layout.json") == receipt["layout_sha256"] and actual == read(folder/"layout.json"),
         "actual layout or ABI differs from the receipt")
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
                write(out/"active.json", {"generation_id": token})
            elif args.phase == "replay":
                write(out/"attempt.json", {"attempt_id": token, "state": "STARTED"})
            data = Inputs(args.manifest.resolve())
            if args.phase == "generate":
                make_generation(out, data, token)
            elif args.phase == "replay":
                make_replay(out, data, token)
            else:
                verify_replay(out, data)
    except (KeyError, ValueError, OSError, tarfile.TarError) as exc:
        parser.exit(1, f"BLOCKED: {exc}\n")


if __name__ == "__main__":
    main()
