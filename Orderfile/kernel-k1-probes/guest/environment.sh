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
    {
        bash --version
        python3 --version 2>&1
        rpm --version
        sha256sum --version
        readlink --version
        tar --version
        make --version
    } > "$1/guest-utilities.version"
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
    rpm -qa --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\t%{SOURCERPM}\t%{HDRID}\n' |
        sort > "$1/installed-rpms.tsv"
    rpm -qf --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n' \
        "$(readlink -f "$K1_CLANG")" "$(readlink -f "$K1_LD")" \
        "$(readlink -f "$K1_AR")" "$(readlink -f "$K1_READELF")" > "$1/tool-provider-rpms.txt"
}
