"""Targeted provenance, dependency and per-identity regressions on real fixtures."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

from capture import EXTERNAL
from examples.run_demo import collect_runs
from provenance import descriptor, need, read, sha, write

HERE = Path(__file__).resolve().parent


def check(demo, other, ffmpeg, out):
    out.mkdir()
    results = {}
    native = demo/"llvm-bp.json"
    google = demo/"google.json"

    def invoke(label, phase, manifest, workspace, error=None, *, core=HERE/"core.py", path=None):
        env = {**os.environ, **({"PATH": path} if path else {})}
        completed = subprocess.run([sys.executable, "-B", core, phase, "--manifest", manifest, "--out", workspace],
                                   env=env, text=True, capture_output=True)
        if error:
            need(completed.returncode != 0 and error in completed.stderr, f"{label}: {completed.stdout}{completed.stderr}")
        else:
            need(completed.returncode == 0, f"{label}: {completed.stderr}")
        results[label] = "PASS"
        return completed

    def changed_collection(label, adjust):
        cfg = read(native)
        collection = read(Path(cfg["profile"]["collection"]["path"]))
        adjust(collection)
        dst = out/(label+"-collection.json")
        write(dst, collection)
        cfg["profile"]["collection"] = descriptor(dst)
        manifest = out/(label+".json")
        write(manifest, cfg)
        return manifest

    def copy_raw(collection):
        one, two = collection["records"]
        copy = out/"copied-profraw.profraw"
        shutil.copyfile(one["raw"]["path"], copy)
        two.update(raw=descriptor(copy), raw_profile_sha256=sha(copy), run_id="invented-run",
                   process_instance="claimed-other-process", trace_sequence_sha256=one["trace_sequence_sha256"])

    invoke("copied_raw_with_invented_label", "generate", changed_collection("copy", copy_raw),
           out/"copied", "collector observation disagrees")
    def assert_external(collection):
        copy_raw(collection)
        collection["source"] = EXTERNAL
        for row in collection["records"]:
            row["origin_evidence"] = [descriptor(native)]
    # The same label/path-attempt also fails with a caller-declared external collection.
    invoke("external_copy_cannot_attest_independent_run", "generate",
           changed_collection("external", assert_external), out/"external", "duplicate raw bytes")
    def duplicate(collection):
        collection["records"][1]["process_instance"] = collection["records"][0]["process_instance"]
    invoke("duplicate_process_instance", "generate", changed_collection("dup", duplicate),
           out/"duplicate", "duplicate acquisition process")
    def duplicate_observation(collection):
        collection["records"][1]["observation"] = collection["records"][0]["observation"]
    invoke("duplicate_observation_receipt", "generate", changed_collection("dup-obs", duplicate_observation),
           out/"duplicate-obs", "collector observation disagrees")

    data = read(google)
    mapping = read(Path(data["profile"]["index"]["path"]))
    a,b = mapping["traces"]
    a["run_id"],b["run_id"] = b["run_id"],a["run_id"]
    index = out/"swapped-index.json"
    write(index, mapping)
    data["profile"]["index"] = descriptor(index)
    manifest = out/"swapped.json"
    write(manifest, data)
    invoke("indexed_trace_label_swap", "generate", manifest, out/"swap", "trace-to-acquisition mapping")
    data = read(native)
    another = read(other/"llvm-bp.json")
    data["profile"] = another["profile"]
    manifest = out/"other-build.json"
    write(manifest, data)
    invoke("other_buildid_rejected", "generate", manifest, out/"other", "Profile Build ID")

    # Real process receipts, identical bytes. Two east invocations differ only in process instance.
    fixture = read(native)
    scenario = (("east-first", "east", 4, "19"), ("east-second", "east", 4, "19"))
    collection, rows = collect_runs(demo/"oracle", Path(fixture["training"]["elf"]["path"]), scenario,
                                    out/"identical-raw", Path(fixture["tools"]["llvm_profdata"]["path"]),
                                    fixture["training"]["build_id"], launcher=("setarch", "x86_64", "-R"))
    need(rows[0]["raw_profile_sha256"] == rows[1]["raw_profile_sha256"], "repeat east did not produce identical raw bytes")
    need(rows[0]["process_instance"] != rows[1]["process_instance"], "distinct process instances were not observed")
    fixture["profile"] = {"format": "profraw", "collection": descriptor(collection)}
    manifest = out/"identical.json"
    write(manifest, fixture)
    invoke("real_identical_bytes_distinct_observations", "generate", manifest, out/"identical")
    need(read(out/"identical/generation/coverage.json")["selected_identities"] == 3, "repeat east identities changed")

    # Establish locks on the isolated dependency tree, then modify one dependency at a time.
    mirror = out/"isolated/Orderfile"
    shutil.copytree(HERE, mirror/"workflow/generic")
    shutil.copytree(HERE.parent/"vendor", mirror/"workflow/vendor")
    shutil.copytree(HERE.parents[1]/"research/phase2/validator", mirror/"research/phase2/validator")
    joint = mirror/"workflow/joint_generation"
    joint.mkdir()
    shutil.copyfile(HERE.parent/"joint_generation/dwarf_identity.py", joint/"dwarf_identity.py")
    core = mirror/"workflow/generic/core.py"
    locked = out/"dependency"
    invoke("dependency_fixture_generate", "generate", google, locked, core=core)
    invoke("dependency_fixture_replay", "replay", google, locked, core=core)
    for label in ("research/phase2/validator/elf.py", "research/phase2/validator/layout.py", "workflow/vendor/chromium/cluster.py"):
        path = mirror/label
        original = path.read_bytes()
        try:
            path.write_bytes(original+b"\n# harmless dependency-change check\n")
            invoke("reject_drift_"+path.name, "verify", google, locked, "stale dependency lock", core=core)
        finally:
            path.write_bytes(original)
    p = mirror/"workflow/generic/google_adapter.py"
    original = p.read_bytes()
    try:
        p.write_bytes(original+b"\n# adapter-change check\n")
        invoke("replay_rejects_adapter_drift", "replay", google, locked, "stale dependency lock", core=core)
    finally:
        p.write_bytes(original)
    invoke("dependency_replay_recovers", "replay", google, locked, core=core)
    invoke("dependency_verify_recovers", "verify", google, locked, core=core)
    tool = out/"bin/readelf"
    tool.parent.mkdir()
    real_readelf = shutil.which("readelf")
    need(real_readelf, "readelf unavailable")
    wrapper = "#!/bin/sh\nexec "+shlex.quote(real_readelf)+' "$@"\n'
    tool.write_text(wrapper)
    tool.chmod(0o700)
    path = str(tool.parent)+":"+os.environ["PATH"]
    invoke("reject_replaced_tool_path", "verify", google, locked, "stale dependency lock", core=core, path=path)
    custom = out/"custom-readelf"
    invoke("wrapper_tool_generate", "generate", google, custom, core=core, path=path)
    invoke("wrapper_tool_replay", "replay", google, custom, core=core, path=path)
    tool.write_text(wrapper+"# same path, version and output, different SHA256\n")
    need(subprocess.check_output([tool, "--version"]) == subprocess.check_output([real_readelf, "--version"]),
         "wrapper version must match")
    invoke("reject_same_path_version_different_tool_sha", "verify", google, custom, "stale dependency lock", core=core, path=path)
    tool.write_text(wrapper)
    invoke("tool_identity_restored", "verify", google, custom, core=core, path=path)

    fixture = read(native)
    missing = next(line for line in (demo/"llvm-bp/generation/release.order").read_text().splitlines() if "transform" in line)
    renamed = out/"partial-symtab.so"
    subprocess.run(["objcopy", "--strip-symbol="+missing, fixture["training"]["elf"]["path"], renamed], check=True)
    fixture["training"]["elf"] = descriptor(renamed)
    manifest = out/"partial.json"
    write(manifest, fixture)
    target = out/"partial"
    invoke("partial_training_symtab_does_not_drop_release_outline", "generate", manifest, target, "NO_TRAINING_OUTLINE")
    need(not (target/"generation").exists() and missing in subprocess.check_output(
        ["readelf", "-sW", fixture["release"]["elf"]["path"]], text=True), "negative fixture is invalid")
    fixture["permitted_exclusions"] = ["NO_TRAINING_OUTLINE"]
    write(manifest, fixture)
    invoke("category_exclusion_obsolete", "generate", manifest, out/"old-policy", "category-wide exclusions")

    ff = read(ffmpeg/"llvm-bp.json")
    ref = read(Path(ff["identity_proofs"]["reference"]["path"]))
    ref["exclusions"][0]["proof"]["instances"][0]["die"] += 1
    forged = out/"different-inline-reference.json"
    write(forged, ref)
    ff["identity_proofs"]["reference"] = descriptor(forged)
    manifest = out/"inline.json"
    write(manifest, ff)
    invoke("archived_inline_claim_must_match_live_ranges", "generate", manifest,
           out/"inline", "live inline instance differs")
    write(out/"p1-tests.json", {"status": "PASS", "checks": results,
          "real_equal_raw_sha256": rows[0]["raw_profile_sha256"],
          "identical_bytes_observation_hashes": [r["observation"]["sha256"] for r in rows]})
    print(f"PASS: {len(results)} P1 checks")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("demo", "other", "ffmpeg", "out"):
        cli.add_argument("--"+field, required=True, type=Path)
    args = cli.parse_args()
    check(*(getattr(args, field).resolve() for field in ("demo", "other", "ffmpeg", "out")))
