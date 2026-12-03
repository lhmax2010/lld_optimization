#!/usr/bin/env python3
"""Replay only the frozen C jobs for the instrumented H.264 DSO and its link."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parent = Path(os.environ["TEMPORAL_BASELINE"])
    work = Path(os.environ["TEMPORAL_WORK"])
    base = parent / "build"
    build = work / "build"
    prefix = str(parent / "bin/cc") + " "
    output = "libavcodec/libavcodec.so.62"
    flags = ["-funique-internal-linkage-names", "-fmacro-prefix-map=src/="]
    compile_jobs, link_jobs = {}, []
    for line in (parent / "build.log").read_text().splitlines():
        if not line.startswith(prefix):
            continue
        args = shlex.split(line)
        if "-o" not in args:
            continue
        target = args[args.index("-o") + 1]
        if not target.startswith("libavcodec/"):
            continue
        if target.endswith(".o") and "-c" in args and any(a.endswith(".c") for a in args):
            assert target not in compile_jobs, target
            compile_jobs[target] = [str(work / "bin/cc"), *args[1:], *flags]
        elif target == output and "-shared" in args:
            link_jobs.append([str(work / "bin/cc"), *args[1:]])

    assert compile_jobs and len(link_jobs) == 1
    response = output + ".objs"
    assert "@" + response in link_jobs[0]
    expanded = [shlex.split(line) for line in (parent / "dso-link.jobs").read_text().splitlines()
                if line.startswith(' "')]
    assert len(expanded) == 1
    direct_objects = [a for a in expanded[0] if a.startswith("libavcodec/") and a.endswith(".o")]
    (build / response).write_text(" ".join(direct_objects) + "\n")
    assert all(a.startswith("libavcodec/") and a.endswith(".o") for a in direct_objects)
    assert direct_objects and set(compile_jobs) <= set(direct_objects)
    assert (build / "src").resolve() == (base / "src").resolve()
    inputs = [*direct_objects, "config.h", "config_components.h", "ffbuild/config.mak",
              "libavutil/libavutil.so.60", "libavcodec/libavcodec.ver"]
    before = {p: sha(base / p) for p in inputs}
    assert all(sha(build / p) == digest for p, digest in before.items())
    originals = {name: sha(parent / "collection" / name) for name in
                 ("decode_poc", "AUD_MW_E.264", "SVA_BA1_B.264", "AUD_MW_E.264.yuv", "SVA_BA1_B.264.yuv")}
    assert all(sha(work / "collection" / p) == digest for p, digest in originals.items())
    normal = lambda v: v.replace(str(work), "@WORK@").replace(str(parent), "@BASELINE@")

    receipt = {
        "status": "INPUTS_LOCKED",
        "parallel_jobs": 3, "recompiled_targets": sorted(compile_jobs),
        "direct_dso_objects": direct_objects, "naming_flags": flags,
        "regenerated_response_sha256": sha(build / response),
        "baseline_input_sha256": before, "unchanged_collection_input_sha256": originals,
        "compile_argv": {k: list(map(normal, v)) for k, v in compile_jobs.items()},
        "link_argv": list(map(normal, link_jobs[0])),
    }
    record = work / "rebuild-receipt.json"
    record.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")

    def execute(argv):
        run = subprocess.run(argv, cwd=build, capture_output=True, text=True, timeout=150)
        if run.returncode:
            raise RuntimeError(f"{argv}: {run.stderr}")
        return normal(run.stderr)

    with ThreadPoolExecutor(max_workers=3) as pool:
        diagnostics = list(pool.map(execute, compile_jobs.values()))
    diagnostics.extend(map(execute, link_jobs))
    (work / "rebuild-diagnostics.txt").write_text("".join(diagnostics))
    after = {p: sha(build / p) for p in inputs}
    assert all(before[p] == after[p] for p in inputs if p not in compile_jobs)
    assert all(sha(base / p) == digest for p, digest in before.items())
    receipt.update(
        status="PASS", candidate_object_sha256={k: after[k] for k in compile_jobs},
        recompiled_count=len(compile_jobs), reused_direct_objects=len(direct_objects)-len(compile_jobs),
        libavcodec_sha256=sha(build / output), original_libavcodec_sha256=sha(base / output),
    )
    record.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
