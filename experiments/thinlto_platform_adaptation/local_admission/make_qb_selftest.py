#!/usr/bin/env python3
"""Use existing Meson artifacts plus marked synthetic negative states to test QB audit."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[2]
OUT = HERE / "qb-audit"


def path(p):
    return str(p.resolve())


def main():
    OUT.mkdir(exist_ok=True)
    summary = json.loads((HERE / "meson-libdrm/summary.json").read_text())
    root = WORK / "experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
    lld = root / "emul/usr/bin/lld"
    expected = "9ecd1893b14dd19d8ffb8b582e48c1a4f1019b45019e1851e227c55b9ba57405"
    cases = []
    for name in ("enabled", "optout"):
        dir = HERE / "meson-libdrm" / name
        row = summary[name]
        cases.append({
            "name": "libdrm_meson_" + name,
            "rebuilt": True, "build_exit": 0,
            "lld_binary": path(lld), "expected_lld_sha256": expected,
            "expected_lld_execve_paths": ["/usr/bin/ld.lld", "/emul//usr/bin/lld"],
            "traces": [path(dir / "build.execve.log")],
            "object_samples": [path(dir / x) for x in row["bitcode_objects"] + row["native_objects"]
                               if ".lto." not in x],
            "index_files": [path(dir / x) for x in row["index_files"] if "sanitycheck" not in x],
            "backend_objects": [path(dir / x) for x in row["native_objects"] if ".lto." in x],
            "delivered_archives": [path(HERE / "archive-audit/fixtures/native.a")],
            "elf_pair": {"baseline": path(HERE / "meson-libdrm/optout/build/libdrm.so.2.131.0"),
                         "candidate": path(HERE / "meson-libdrm/enabled/build/libdrm.so.2.131.0")},
        })
    cases.append({"name": "existing_pipewire_log_only", "rebuilt": True, "build_exit": 0,
                  "traces": [], "object_samples": [],
                  "build_logs": [path(WORK / "experiments/relr_expansion/evidence/pipewire.buildlog.txt")],
                  "note": "Existing buildlog, no actual execve/backend artifacts supplied."})
    bad_archive = dict(cases[0])
    bad_archive.update(name="synthetic_archive_violation",
                       delivered_archives=[path(HERE / "archive-audit/fixtures/mixed.a")])
    cases.append(bad_archive)
    fno = WORK / "experiments/thinlto_platform_adaptation/toolchain-probes/clang_explicit_fno_lto"
    cases.append({"name": "existing_explicit_fno_lto", "rebuilt": True, "build_exit": 0,
                  "lld_binary": path(lld), "expected_lld_sha256": expected,
                  "expected_lld_execve_paths": ["/usr/bin/ld.lld", "/emul//usr/bin/lld"],
                  "traces": [path(fno / "compile.execve.log"), path(fno / "link.execve.log")],
                  "object_samples": [path(fno / "probe.o")]})
    cases.append({"name": "unchanged_rpm", "rebuilt": False})
    cases.append({"name": "historical_nsjail_resource_only", "rebuilt": True, "build_exit": 0,
                  "resource_json": path(WORK / "experiments/thinlto_platform/nsjail/thinlto/result.json"),
                  "note": "Existing package resource artifact, unrelated to this Meson probe or QB."})
    (OUT / "synthetic-link-failure.log").write_text("ld.lld: error: undefined symbol: synthetic_example\n")
    cases.append({"name": "synthetic_failure", "rebuilt": True, "build_exit": 1,
                  "failure_log": path(OUT / "synthetic-link-failure.log")})
    manifest = {"scope": "Local self-test only: real libdrm Meson artifacts; marked synthetic failure/not-rebuilt/archive violation. Not a QB result.",
                "expected_packages": [x["name"] for x in cases] + ["missing_expected_package"],
                "cases": cases}
    (OUT / "selftest-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(path(OUT / "selftest-manifest.json"))


if __name__ == "__main__":
    main()
