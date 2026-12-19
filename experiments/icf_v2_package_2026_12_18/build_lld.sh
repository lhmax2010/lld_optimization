#!/usr/bin/env bash
set -euo pipefail

work=$(realpath "$1")
packaging=$(realpath "$2")
cmake=$(realpath "$3")
ninja=$(realpath "$4")
clang=$(realpath "$5")
clangxx="$6"
bootstrap="$7"
repo=$(cd -- "$(dirname -- "$0")/../.." && pwd)
logs="$work/lld-logs"
build="$work/lld-build"
src="$work/llvm-source/llvm-22.1.8"
mkdir -p "$logs" "$work/llvm-source" "$work/linkers"

run() {
    local name=$1 rc=0
    shift
    "$@" >"$logs/$name.log" 2>&1 || rc=$?
    printf '%s\n' "$rc" >"$logs/$name.exit"
    return "$rc"
}

patches=(
    1334c36-to-61ef5d3.diff
    0002-x86_64-hybrid-linkage-BOLT-clang-fixed-flags-and-arc.patch
    0003-packaging-split-tool-subpackages-into-a-standalone-l.patch
    0004-Select-Clang-PGO-profiles-from-the-toolchain.patch
)
if [[ ${8:-} == --resume-build ]]; then
    test -d "$src"
    test -f "$build/build.ninja"
    test "$(cat "$logs/configure.exit")" = 0
    test "$(cat "$logs/L0.exit")" = 130
    for i in "${!patches[@]}"; do test "$(cat "$logs/packaging-$i.exit")" = 0; done
    test ! -e "$logs/patch-03.exit"
    for suffix in log exit resources; do
        test ! -e "$logs/L0-interrupted.$suffix"
        cp "$logs/L0.$suffix" "$logs/L0-interrupted.$suffix"
    done
elif [[ ${8:-} == --resume-configure ]]; then
    test -d "$src"
    test "$(cat "$logs/extract.exit")" = 0
    for i in "${!patches[@]}"; do test "$(cat "$logs/packaging-$i.exit")" = 0; done
    test "$(cat "$logs/configure.exit")" != 0
    if [[ ! -f "$logs/first-configure.log" ]]; then
        cp "$logs/configure.log" "$logs/first-configure.log"
        cp "$logs/configure.exit" "$logs/first-configure.exit"
    else
        cp "$logs/configure.log" "$logs/initial-compiler-probe.log"
        cp "$logs/configure.exit" "$logs/initial-compiler-probe.exit"
    fi
else
    test ! -e "$src"
    run extract tar -xzf "$packaging/llvm-22.1.8.tar.gz" -C "$work/llvm-source"
    for i in "${!patches[@]}"; do
        run "packaging-$i" patch --batch --forward -d "$src" -p1 -i "$packaging/${patches[$i]}"
    done
fi

if [[ ${8:-} != --resume-build ]]; then
run configure "$cmake" -G Ninja -S "$src/llvm" -B "$build" \
    -DCMAKE_MAKE_PROGRAM="$ninja" -DCMAKE_C_COMPILER="$clang" -DCMAKE_CXX_COMPILER="$clangxx" \
    -DCMAKE_BUILD_TYPE=Release \
    "-DCMAKE_C_FLAGS_RELEASE=-O2 -DNDEBUG -ffunction-sections -fdata-sections" \
    "-DCMAKE_CXX_FLAGS_RELEASE=-O2 -DNDEBUG -ffunction-sections -fdata-sections" \
    "-DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=$bootstrap -static -Wl,--gc-sections,--build-id=sha1,--thinlto-jobs=2" \
    -DLLVM_USE_LINKER="$bootstrap" -DLLVM_ENABLE_LTO=Thin -DLLVM_ENABLE_PROJECTS=lld \
    '-DLLVM_TARGETS_TO_BUILD=X86;ARM;AArch64;BPF' -DLLVM_ENABLE_ASSERTIONS=OFF \
    -DLLVM_ENABLE_ZLIB=ON -DZLIB_USE_STATIC_LIBS=ON -DLLVM_ENABLE_ZSTD=OFF \
    -DLLVM_ENABLE_LIBXML2=OFF -DLLVM_ENABLE_TERMINFO=OFF -DLLVM_ENABLE_LIBEDIT=OFF \
    -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_TESTS=ON
fi

build_linker() {
    local label="$1" dest="$work/linkers/$1"
    run "$label" /usr/bin/time -v -o "$logs/$label.resources" "$ninja" -C "$build" -j6 lld
    mkdir -p "$dest"
    cp "$build/bin/lld" "$dest/ld.lld"
    readelf -hW "$dest/ld.lld" > "$logs/$label.elf"
    readelf -lWd "$dest/ld.lld" > "$logs/$label.linkage"
    grep -q 'Advanced Micro Devices X86-64' "$logs/$label.elf"
    if grep -Eq 'INTERP|\(NEEDED\)' "$logs/$label.linkage"; then
        return 1
    fi
    (cd "$dest" && sha256sum ld.lld > SHA256SUMS)
    "$dest/ld.lld" --version >"$logs/$label.version"
}

build_linker L0
run patch-03 git -C "$src" apply "$repo/patches/03-safe-icf-default-96bcbbe6.patch"
build_linker L1
run patch-04 git -C "$src" apply "$repo/patches/04-ehabi-icf-correctness.patch"
run patch-05 git -C "$src" apply "$repo/patches/05-ehabi-icf-v2.patch"
run patch-05b git -C "$src" apply "$repo/patches/05b-ehabi-icf-v2-negative-lit.patch"
build_linker L2
