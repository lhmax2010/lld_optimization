#!/usr/bin/env python3
"""Create review-only project_config patches from the pinned scm/meta/qb master."""

import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "qb-master/TIZEN/Tizen"
OUT = HERE / "config-draft"
BASE = SRC / "Tizen-Base-Toolchain/project_config"
UNIFIED = SRC / "Tizen-Unified-Toolchain/project_config"
HEAD = "eee2734cef71868814e6e8e625a2118a56e428cc"


def once(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new, 1)


def patch(original, edited, label, name):
    (OUT / name).write_text("".join(difflib.unified_diff(
        original.splitlines(keepends=True), edited.splitlines(keepends=True),
        fromfile=f"a/{label}/project_config", tofile=f"b/{label}/project_config")))


def main():
    actual_head = subprocess.check_output(
        ["git", "-C", str(HERE / "qb-master"), "rev-parse", "HEAD"], text=True
    ).strip()
    assert actual_head == HEAD, ("project_config master changed", actual_head, HEAD)
    OUT.mkdir(exist_ok=True)
    base0 = BASE.read_text()
    unified0 = UNIFIED.read_text()
    # The condition is embedded in the Clang-only macros. When absent it emits
    # zero bytes, preserving the old optflags and ldflags exactly.
    gate = "%{?_with_thinlto:%{!?_lto_disable:%{!?_lto_cflags:"
    base = once(base0,
        "%__optflags_toolchain_clang -Os -ffunction-sections -fdata-sections -fstack-protector -Wno-unused-command-line-argument -Wno-error=unused-but-set-variable -Wno-error=unused-command-line-argument %{?___optflags_toolchain_clang:%{___optflags_toolchain_clang}}",
        "%__optflags_toolchain_clang -Os -ffunction-sections -fdata-sections -fstack-protector -Wno-unused-command-line-argument -Wno-error=unused-but-set-variable -Wno-error=unused-command-line-argument %{?___optflags_toolchain_clang:%{___optflags_toolchain_clang}}" + gate + " -flto=thin}}}")
    base = once(base,
        "%__ldflags_toolchain_clang -Wl,--gc-sections\n",
        "%__ldflags_toolchain_clang -Wl,--gc-sections" + gate + " -flto=thin -Wl,--thinlto-jobs=1}}}\n"
        "%__thinlto_nm_clang 1\n"
        "%_thinlto_nm_active %{?_with_thinlto:%{!?_lto_disable:%{!?_lto_cflags:%{expand:%%{?__thinlto_nm_%{_toolchain}}}}}}\n")
    base = once(base,
        "%build %%build\\\nexport AR=%{__ar} RANLIB=%{__ranlib};\\\nexport CC=%{__cc} CXX=%{__cxx};\\\n%{nil}\n",
        "%build %%build\\\nexport AR=%{__ar} RANLIB=%{__ranlib};\\\nexport CC=%{__cc} CXX=%{__cxx};\\\n"
        "test -n \"%{?_thinlto_nm_active}\" && export NM=llvm-nm || :;\\\n"
        "%{nil}\n")
    base = once(base,
        "export CC=%{__cc} CXX=%{__cxx};\\\n%{nil}\n:Macros",
        "export CC=%{__cc} CXX=%{__cxx};\\\n"
        "test -n \"%{?_thinlto_nm_active}\" && export NM=llvm-nm || :;\\\n"
        "%{nil}\n:Macros")
    unified = once(unified0,
        "# For classifying debug/release mode\n",
        "# Experimental Unified ARMv7l ThinLTO switch; remove for rollback.\n"
        "%ifarch armv7l\nMacros:\n%_with_thinlto 1\n:Macros\n%endif\n\n"
        "# For classifying debug/release mode\n")
    unified = once(unified,
        "export CC=%{__cc} CXX=%{__cxx};\\\nexport MAKEFLAGS+=\" -k\";\\\n",
        "export CC=%{__cc} CXX=%{__cxx};\\\n"
        "test -n \"%{?_thinlto_nm_active}\" && export NM=llvm-nm || :;\\\n"
        "export MAKEFLAGS+=\" -k\";\\\n")
    (OUT / "base.original").write_text(base0)
    (OUT / "base.candidate").write_text(base)
    (OUT / "unified.original").write_text(unified0)
    (OUT / "unified.candidate").write_text(unified)
    patch(base0, base, "TIZEN/Tizen/Tizen-Base-Toolchain", "base-support.patch")
    patch(unified0, unified, "TIZEN/Tizen/Tizen-Unified-Toolchain", "unified-experiment.patch")
    (OUT / "identity.json").write_text(json.dumps({
        "remote": "ssh://review.tizen.org:29418/scm/meta/qb",
        "master_commit": HEAD,
        "base_project_config_sha256": hashlib.sha256(base0.encode()).hexdigest(),
        "unified_project_config_sha256": hashlib.sha256(unified0.encode()).hexdigest(),
        "note": "Draft only; upstream master checkout is unchanged."
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
