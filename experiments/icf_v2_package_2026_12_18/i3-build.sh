#!/usr/bin/env bash
set -euo pipefail

scratch=$(realpath "$1")
reference_cache=$(realpath "$2")
src="$scratch/source"
build="$scratch/build"
logs="$scratch/validation"
if [[ ${3:-} == --resume-release-identity ]]; then
    test "$(cat "$logs/lld.exit")" = 130
    test ! -e "$logs/check-lld.exit"
    for file in configure.log configure.exit lld.log lld.exit lld.resources; do
        test ! -e "$logs/initial-$file"
        cp "$logs/$file" "$logs/initial-$file"
    done
else
    mkdir "$logs" "$scratch/linker"
fi

read_cache() {
    sed -n "s/^$1:[^=]*=//p" "$reference_cache"
}

run() {
    local stage=$1 rc=0
    shift
    "$@" >"$logs/$stage.log" 2>&1 || rc=$?
    printf '%s\n' "$rc" >"$logs/$stage.exit"
    return "$rc"
}

test -z "$(git -C "$src" status --porcelain)"
git -C "$src" rev-parse HEAD > "$logs/source-commit.txt"
cmake=$(read_cache CMAKE_COMMAND)
ninja=$(read_cache CMAKE_MAKE_PROGRAM)
flags=()
for key in CMAKE_MAKE_PROGRAM CMAKE_C_COMPILER CMAKE_CXX_COMPILER CMAKE_BUILD_TYPE \
           CMAKE_C_FLAGS_RELEASE CMAKE_CXX_FLAGS_RELEASE CMAKE_EXE_LINKER_FLAGS \
           LLVM_USE_LINKER LLVM_ENABLE_LTO LLVM_ENABLE_PROJECTS LLVM_TARGETS_TO_BUILD \
           LLVM_ENABLE_ASSERTIONS LLVM_ENABLE_ZLIB ZLIB_USE_STATIC_LIBS LLVM_ENABLE_ZSTD \
           LLVM_ENABLE_LIBXML2 LLVM_ENABLE_TERMINFO LLVM_ENABLE_LIBEDIT \
           LLVM_INCLUDE_BENCHMARKS LLVM_INCLUDE_TESTS; do
    value=$(read_cache "$key")
    test -n "$value"
    flags+=("-D$key=$value")
done
# I-2 used an SRPM tarball with no VCS suffix in the ELF .comment section.
flags+=('-DLLVM_APPEND_VC_REV=OFF')

run configure "$cmake" -G Ninja -S "$src/llvm" -B "$build" "${flags[@]}"
grep -Fxq "CMAKE_HOME_DIRECTORY:INTERNAL=$src/llvm" "$build/CMakeCache.txt"
run build-commands "$ninja" -C "$build" -t commands lld
if grep -Eq -- '(^|[ ,])-Wno-error([ =]|$)' "$logs/build-commands.log"; then
    printf '%s\n' 'Unexpected warning override in the I-3 compile commands' >&2
    exit 1
fi
run lld /usr/bin/time -v -o "$logs/lld.resources" "$ninja" -C "$build" -j6 lld
cp "$build/bin/lld" "$scratch/linker/ld.lld"
run linker-version "$scratch/linker/ld.lld" --version
run linker-elf readelf -lWd "$scratch/linker/ld.lld"
if grep -Eq 'INTERP|\(NEEDED\)' "$logs/linker-elf.log"; then exit 1; fi
printf '%s\n' 'I-3: exact sandbox tree built; running full check-lld.'
run check-lld /usr/bin/time -v -o "$logs/check-lld.resources" \
    env LIT_OPTS=-j2 "$ninja" -C "$build" -j6 check-lld
test -z "$(git -C "$src" status --porcelain)"
