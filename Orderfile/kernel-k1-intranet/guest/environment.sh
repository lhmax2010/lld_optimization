#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
export ARCH=arm
export KBUILD_BUILD_TIMESTAMP='Fri Nov 20 09:22:45 UTC 2026'
export KBUILD_BUILD_USER=k1 KBUILD_BUILD_HOST=research KBUILD_BUILD_VERSION=1
export LLVM=$1
shift
observe_tools() {
    mkdir -p "$1"
    if [[ "$LLVM" == 1 ]]; then K1_PREFIX=; else K1_PREFIX=$LLVM; fi
    K1_CLANG=$(command -v "${K1_PREFIX}clang")
    K1_LD=$(command -v "${K1_PREFIX}ld.lld")
    K1_AR=$(command -v "${K1_PREFIX}llvm-ar")
    K1_READELF=$(command -v "${K1_PREFIX}llvm-readelf")
    export K1_AR K1_LD K1_READELF
    "$K1_CLANG" --version > "$1/clang.version"
    "$K1_LD" --version > "$1/linker.version"
    grep -Eq 'clang version 22\.1\.8([[:space:]]|$)' "$1/clang.version"
    grep -Eq 'LLD 22\.1\.8([[:space:]]|$)' "$1/linker.version"
    K1_LD_SHA=$(sha256sum "$K1_LD" | cut -d' ' -f1)
    export K1_LD_SHA
    sha256sum "$K1_CLANG" "$K1_LD" "$K1_AR" "$K1_READELF" > "$1/tools.sha256"
    rpm -qa --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n' | sort > "$1/installed-rpms.txt"
}
bind_tools() {
    observe_tools "$1"
    # Installed tool binaries and roles are bound to the approved inventory delivered as Source.
    python3 - "$1" "$K1_LOCK" <<'PY'
import json, pathlib, sys
out, lock = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text())
actual = [(line.split()[0]) for line in (out/"tools.sha256").read_text().splitlines()]
if actual != [lock["tools"][key] for key in ("clang","ld.lld","llvm-ar","llvm-readelf")]:
    raise SystemExit("GBS guest compiler/linker/tool SHA differs")
if sorted(lock["installed_rpms"]) != (out/"installed-rpms.txt").read_text().splitlines():
    raise SystemExit("GBS installed RPM closure differs")
PY
}
