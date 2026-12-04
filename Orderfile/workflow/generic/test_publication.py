"""Check Generation publication against real retained profile and link inputs."""
import argparse
from pathlib import Path
import subprocess
import sys

from provenance import need, read, sha, write

HERE = Path(__file__).resolve().parent

# Interrupt after the new bundle is on disk, before the publication record is replaced.
INTERRUPT = """
import os
import sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
import core

original_write = core.write
def stop_before_commit(path, record):
    if path.name == 'active.json' and record['state'] == 'PUBLISHED':
        assert (path.parent/'generation/generation.json').is_file()
        os._exit(73)
    original_write(path, record)

core.write = stop_before_commit
core.main()
"""


def check(manifest, out):
    out.mkdir()
    workspace = out/"workspace"
    active = workspace/"active.json"
    receipt = workspace/"generation/generation.json"
    lock = workspace/"generation/dependency-lock.json"
    link = workspace/"replay/link.json"
    checks = {}

    def invoke(label, phase, error=None, *, code=0, entry=None, config=manifest):
        entry = entry or [HERE/"core.py"]
        result = subprocess.run([sys.executable, "-B", *entry, phase, "--manifest", config, "--out", workspace],
                                text=True, capture_output=True)
        need(result.returncode == code and (error is None or error in result.stderr),
             f"{label}: {result.stdout}{result.stderr}")
        checks[label] = {"exit": result.returncode, "matched_error": error}

    def reject_both(label, error):
        publication, prior_link = active.read_bytes(), link.read_bytes()
        invoke(f"{label}_verify", "verify", error, code=1)
        invoke(f"{label}_replay", "replay", error, code=1)
        need(active.read_bytes() == publication and link.read_bytes() == prior_link,
             f"{label}: rejection changed published Generation or Link Receipt")

    for phase in ("generate", "replay", "verify"):
        invoke(f"initial_{phase}", phase)
    valid = active.read_bytes()
    receipt_bytes = receipt.read_bytes()
    generation = read(receipt)
    anchor = read(active)
    need(anchor == {"state": "PUBLISHED", "generation_id": generation["generation_id"],
                    "generation_sha256": sha(receipt), "dependency_lock_sha256": sha(lock)},
         "initial atomic publication record does not bind both hashes and Generation ID")

    def change_receipt(name, edit):
        data = read(receipt)
        edit(data)
        write(receipt, data)
        reject_both(name, "Generation receipt differs from its publication record")
        receipt.write_bytes(receipt_bytes)

    change_receipt("generator_id", lambda data: data["generator"].update(generator_id="edited-review-generator"))
    change_receipt("scenario", lambda data: data["profile"]["traces"][0].update(scenario="edited-review-scenario"))
    change_receipt("other_receipt_field", lambda data: data["repeat"].update(independent_runs=1))
    receipt.write_bytes(receipt_bytes+b"\n")
    reject_both("receipt_byte_change", "Generation receipt differs from its publication record")
    receipt.write_bytes(receipt_bytes)

    for data, label, error in (
        ({"generation_id": "wrong"}, "publication_id", "Generation ID or status differs"),
        ({"dependency_lock_sha256": "0"*64}, "publication_lock", "Dependency lock differs"),
        ({"state": "STARTED"}, "publication_started", "Generation is not PUBLISHED"),
        ({"state": "FAILED"}, "publication_failed", "Generation is not PUBLISHED"),
    ):
        write(active, {**anchor, **data})
        reject_both(label, error)
    write(active, {"generation_id": anchor["generation_id"]})
    reject_both("legacy_publication_record", "Generation is not PUBLISHED")
    active.write_bytes(valid)
    invoke("restored_replay", "replay")
    invoke("restored_verify", "verify")

    old = read(active)
    old_order = (workspace/"generation/release.order").read_bytes()
    invoke("regenerate_valid", "generate")
    need(old["generation_id"] != read(active)["generation_id"]
         and old_order == (workspace/"generation/release.order").read_bytes(), "fixed-input Generation changed")
    invoke("regenerate_rejects_old_replay", "verify", "stale replay", code=1)
    invoke("regenerate_new_replay", "replay")
    invoke("regenerate_new_verify", "verify")

    prior = read(active)
    invoke("interrupt_after_directory_publish", "generate", code=73, entry=["-c", INTERRUPT, HERE])
    started = read(active)
    need(started["state"] == "STARTED" and started["generation_id"] != prior["generation_id"]
         and started["generation_id"] == read(receipt)["generation_id"], "interrupt missed the publication boundary")
    reject_both("interrupted_publication", "Generation is not PUBLISHED")
    write(active, prior)
    reject_both("interrupted_stale_published_record", "Generation receipt differs from its publication record")
    write(active, started)

    bad_manifest = out/"invalid.json"
    write(bad_manifest, {**read(manifest), "schema": "invalid-review-schema"})
    invoke("generation_declared_failure", "generate", "unknown manifest schema", code=1, config=bad_manifest)
    need(read(active)["state"] == "FAILED", "generation failure did not invalidate the active publication")
    reject_both("failed_generation", "Generation is not PUBLISHED")
    for phase in ("generate", "replay", "verify"):
        invoke(f"recover_after_failure_{phase}", phase)

    write(out/"publication-tests.json", {"status": "PASS", "checks": checks})
    print(f"PASS: {len(checks)} Generation publication checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    check(args.manifest.resolve(), args.out.resolve())
