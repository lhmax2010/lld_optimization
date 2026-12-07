#!/usr/bin/env python3
"""Exercise project-config macro draft inside the existing read-only GBS root."""

import itertools
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
OLD = ROOT / "home/abuild/.rpmmacros"
BASE = HERE / "config-draft/base.candidate"
UNIFIED = HERE / "config-draft/unified.candidate"
OUT = HERE / "macro-eval"


def definition(text, name):
    matches = [line for line in text.splitlines() if line.startswith("%" + name + " ")]
    assert len(matches) == 1, (name, len(matches))
    return matches[0]


def make_overlay():
    OUT.mkdir(exist_ok=True)
    original = OLD.read_text()
    candidate = original
    base = BASE.read_text()
    unified = UNIFIED.read_text()
    for name in ("__optflags_toolchain_clang", "__ldflags_toolchain_clang"):
        candidate = candidate.replace(definition(original, name), definition(base, name), 1)
    # These are new macros; define them after the existing toolchain dispatch.
    candidate += "\n" + definition(base, "__thinlto_nm_clang") + "\n"
    candidate += definition(base, "_thinlto_nm_active") + "\n"
    # The inherited Base %install and final Unified %build both export NM.
    candidate = candidate.replace(
        "%install %{?_enable_debug_packages:%{?buildsubdir:%{debug_package}}}\\\n%%install\\\nexport AR=%{__ar} RANLIB=%{__ranlib};\\\nexport CC=%{__cc} CXX=%{__cxx};\\\n%{nil}",
        "%install %{?_enable_debug_packages:%{?buildsubdir:%{debug_package}}}\\\n%%install\\\nexport AR=%{__ar} RANLIB=%{__ranlib};\\\nexport CC=%{__cc} CXX=%{__cxx};\\\ntest -n \"%{?_thinlto_nm_active}\" && export NM=llvm-nm || :;\\\n%{nil}", 1)
    old_build = "%build %%build\\\nexport AR=%{__ar} RANLIB=%{__ranlib};\\\nexport CC=%{__cc} CXX=%{__cxx};\\\nexport MAKEFLAGS+=\" -k\";\\\n%{nil}"
    new_build = old_build.replace("export MAKEFLAGS", "test -n \"%{?_thinlto_nm_active}\" && export NM=llvm-nm || :;\\\nexport MAKEFLAGS")
    assert old_build in candidate
    candidate = candidate.replace(old_build, new_build, 1)
    (OUT / "original.rpmmacros").write_text(original)
    (OUT / "candidate.rpmmacros").write_text(candidate)


def eval_case(macrofile, definitions):
    cmd = ["bwrap", "--die-with-parent", "--unshare-user", "--uid", "0", "--gid", "0",
           "--unshare-net", "--unshare-pid", "--ro-bind", str(ROOT), "/",
           "--ro-bind", str(macrofile), "/home/abuild/.rpmmacros",
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
           "--setenv", "HOME", "/home/abuild", "/usr/bin/rpm"]
    for name, value in definitions.items():
        cmd += ["--define", f"{name} {value}"]
    names = ("_toolchain", "__optflags_toolchain", "optflags", "build_ldflags",
             "_thinlto_nm_active", "__nm", "_lto_cflags", "build")
    query = "\n".join(f"{name}=%{{{name}}}" if name in ("_toolchain", "__optflags_toolchain", "optflags", "build_ldflags", "__nm") else f"{name}=%{{?{name}}}" for name in names)
    cmd += ["--eval", query]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    return {"returncode": result.returncode, "stdout": result.stdout,
            "stderr": result.stderr, "command": cmd}


def main():
    make_overlay()
    cases = []
    for toolchain, enabled, disabled, lto_cflags_defined in itertools.product(
            ("clang", "gcc"), (False, True), (False, True), (False, True)):
        defs = {}
        if toolchain == "gcc":
            defs["_toolchain_override"] = "gcc"
        if enabled:
            defs["_with_thinlto"] = "1"
        if disabled:
            defs["_lto_disable"] = "1"
        if lto_cflags_defined:
            defs["_lto_cflags"] = "%{nil}"
        base = eval_case(OUT / "original.rpmmacros", defs)
        trial = eval_case(OUT / "candidate.rpmmacros", defs)
        cases.append({"toolchain": toolchain, "enabled": enabled,
                      "disabled": disabled, "lto_cflags_defined": lto_cflags_defined,
                      "original": base, "candidate": trial})
    (OUT / "matrix.json").write_text(json.dumps(cases, indent=2) + "\n")
    verdicts = []
    for x in cases:
        def fields(side):
            prefix = x[side]["stdout"].split("build=", 1)[0]
            return dict(line.split("=", 1) for line in prefix.splitlines() if "=" in line)
        before, after = fields("original"), fields("candidate")
        active = x["toolchain"] == "clang" and x["enabled"] and not x["disabled"] and not x["lto_cflags_defined"]
        flag_names = ("__optflags_toolchain", "optflags", "build_ldflags")
        if active:
            flags_ok = (after["optflags"].count("-flto=thin") == 1 and
                        after["build_ldflags"].count("-flto=thin") == 1 and
                        after["build_ldflags"].count("--thinlto-jobs=1") == 1 and
                        after["_thinlto_nm_active"] == "1" and
                        'test -n "1" && export NM=llvm-nm' in x["candidate"]["stdout"])
        else:
            flags_ok = (all(before[k] == after[k] for k in flag_names) and
                        after["_thinlto_nm_active"] == "" and
                        'test -n "" && export NM=llvm-nm' in x["candidate"]["stdout"])
        ok = x["original"]["returncode"] == x["candidate"]["returncode"] == 0 and flags_ok
        verdicts.append({"toolchain": x["toolchain"], "enabled": x["enabled"],
                         "lto_disable": x["disabled"], "legacy_lto_cflags_defined": x["lto_cflags_defined"],
                         "expect_thinlto": active, "pass": ok})
    summary = {"cases": len(cases), "passed": sum(v["pass"] for v in verdicts),
               "verdicts": verdicts,
               "scope": "GBS root rpm macro expansion; OBS project-config parsing still requires QB validation."}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"cases": summary["cases"], "passed": summary["passed"]}))
    assert summary["passed"] == summary["cases"], "RPM macro matrix failed"


if __name__ == "__main__":
    main()
