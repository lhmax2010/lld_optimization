"""Unit identity checks and offline negatives against retained real demo builds."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main, mock

from identity import project
from provenance import descriptor, need, read, write

HERE = Path(__file__).resolve().parent


class IdentityTests(TestCase):
    def test_two_outline_locations_are_ambiguous(self):
        launch = {"collision": {(".text", 16, 4)}}
        linked = {"collision": {(".text", 64, 4), (".text", 128, 4)}}
        with mock.patch("identity.owned_functions", side_effect=[(launch, {"collision": set()}), (linked, {"collision": set()})]):
            order, rows, counts = project(["collision"], {}, {})
        self.assertEqual(order, [])
        self.assertEqual(rows[0][2], "AMBIGUOUS_EXACT_SYMBOL")
        self.assertEqual(counts["selected_identities"], 0)

    def test_shared_address_is_not_two_ordered_ranks(self):
        train = {"one": {(".text", 16, 8)}, "two": {(".text", 16, 8)}}
        release = {"one": {(".text", 64, 8)}, "two": {(".text", 64, 8)}}
        root = Path("/fixture")
        t = (root, root/"one.c", ("one.c", "a"*64), "one.o", ".text", 16, 8)
        r = (*t[:5], 64, 8)
        with mock.patch("identity.owned_functions",
                        side_effect=[(train, {"one": {t}, "two": {t}}), (release, {"one": {r}, "two": {r}})]):
            order, rows, _ = project(["one", "two"], {}, {})
        self.assertEqual(order, ["one"])
        self.assertEqual(rows[1][2], "ALIAS_OR_SHARED_ADDRESS")


def integrations(demo, other, out):
    out.mkdir()
    original = demo/"llvm-bp.json"

    def invoke(step, manifest, output, error=None):
        result = subprocess.run([sys.executable, "-B", HERE/"core.py", step, "--manifest", manifest,
                                 "--out", output], text=True, capture_output=True)
        if error is None:
            need(result.returncode == 0, f"{step} failed: {result.stderr}")
        else:
            need(result.returncode != 0 and error in result.stderr, f"expected {error}; got {result.stdout}{result.stderr}")
        return "PASS"

    checks = {}
    with TemporaryDirectory(dir=out) as scratch:
        folder = Path(scratch)
        config = folder/"mutated.json"
        original_config = read(original)

        def mutation(name, edit, error):
            content = read(original)
            edit(content)
            write(config, content)
            target = folder/name
            checks[name] = invoke("generate", config, target, error)
            need(not (target/"generation").exists(), "failed generation published a Release order")

        mutation("wrong_elf_build_id", lambda job: job["training"].update(build_id="a"*40), "ELF Build ID")
        mutation("wrong_profile_provider", lambda job: job.update(profile=read(other/"llvm-bp.json")["profile"]),
                 "Profile Build ID")
        mutation("wrong_logical_tu", lambda job: job["release"]["objects"][0]["tu"].update(id="mismatch.c"),
                 "RELEASE_TU_MISMATCH")
        mutation("wrong_tu_source", lambda job: job["release"]["objects"][0]["tu"].update(
            source=job["release"]["objects"][1]["tu"]["source"]), "TU dependency evidence")
        mutation("wrong_map", lambda job: job["release"].update(map=job["training"]["map"]),
                 "Map does not contain")
        def duplicate_path(job):
            collection = read(Path(job["profile"]["collection"]["path"]))
            collection["records"][1]["raw"] = collection["records"][0]["raw"]
            collection["records"][1]["raw_profile_sha256"] = collection["records"][0]["raw_profile_sha256"]
            duplicate = folder/"duplicate.json"
            write(duplicate, collection)
            job["profile"]["collection"] = descriptor(duplicate)

        mutation("duplicate_profile_path", duplicate_path, "duplicate acquisition raw")

        copied = folder/"stale"
        shutil.copytree(demo/"llvm-bp", copied)
        checks["valid_existing_replay"] = invoke("verify", original, copied)
        order = copied/"generation/release.order"
        historical_order = order.read_bytes()
        order.write_bytes(historical_order+b"modified\n")
        checks["changed_release_order"] = invoke("verify", original, copied, "Generation output changed")
        order.write_bytes(historical_order)
        checks["regenerate_same_bytes"] = invoke("generate", original, copied)
        need(order.read_bytes() == historical_order, "fixed input unexpectedly changed the order")
        checks["stale_candidate_after_regeneration"] = invoke("verify", original, copied, "stale replay")
        checks["replay_recovery"] = invoke("replay", original, copied)
        checks["verify_recovery"] = invoke("verify", original, copied)
        elf = copied/"replay/ordered"/original_config["dso_name"]
        elf.write_bytes(elf.read_bytes()+b"\0")
        checks["changed_candidate_elf"] = invoke("verify", original, copied, "replay ELF/Map/response changed")
    write(out/"negative-tests.json", {"status": "PASS", "retained_real_dso_checks": checks})
    print(f"PASS: {len(checks)} checks on retained real assets")


if __name__ == "__main__":
    if "--demo" not in sys.argv:
        main()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--demo", type=Path, required=True)
        parser.add_argument("--other-demo", type=Path, required=True)
        parser.add_argument("--out", type=Path, required=True)
        args = parser.parse_args()
        integrations(args.demo.resolve(), args.other_demo.resolve(), args.out.resolve())
