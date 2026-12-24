#!/usr/bin/env bash
set -euo pipefail
umask 077
w=$(realpath "$1")
w1=$(realpath "$2")
builtin=$(realpath "$3")
here=$(cd "$(dirname "$0")" && pwd)
export TMPDIR="$w/tmp"
mkdir -p "$TMPDIR"
clang=$w1/probe/clang
lld=$w1/probe/ld.lld
opts=(--target=armv7l-tizen-linux-gnueabi -march=armv7-a -mfloat-abi=softfp -mfpu=neon -mthumb)
header=$w/sysroot/usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0/include/c++
lib=$w/sysroot/usr/lib
run_stage() {
    local stage=$1 file=$2 rc=0
    shift 2
    "$@" > "$file.log" 2>&1 || rc=$?
    printf '%s\t%s\n' "$stage" "$rc" >> results.tsv
    return "$rc"
}
for variant in absolute relative; do
    mkdir -p "$w/$variant"
    cd "$w/$variant"
    if [[ "$variant" == relative ]]; then
        flags=(-fexperimental-relative-c++-abi-vtables)
    else
        flags=(-fno-experimental-relative-c++-abi-vtables)
    fi
    : > results.tsv
    compile=("$clang" "${opts[@]}" "${flags[@]}" -O2 -fPIC -fno-exceptions -fno-unwind-tables -fno-asynchronous-unwind-tables -std=c++20)
    rc=0
    for unit in base dispatch main; do
        run_stage "a-compile-$unit" "$unit" "${compile[@]}" -fno-rtti -c "$here/v0-$unit.cc" -o "$unit.o" || rc=$?
    done
    if [[ $rc == 0 ]]; then
        if run_stage a-dso a-dso "$lld" -m armelf_linux_eabi -soname libbase.so -shared -z defs base.o dispatch.o -o libbase.so &&
           run_stage a-exe a-exe "$lld" -m armelf_linux_eabi -pie -z defs -e _start --dynamic-linker /lib/ld-linux.so.3 -rpath '$ORIGIN' main.o libbase.so -o app; then
            qemu=$(command -v qemu-arm || command -v qemu-arm-static || true)
            if [[ -n $qemu && -f "$w/sysroot/lib/ld-linux.so.3" ]]; then
                run_stage a-run a-run timeout 20 "$qemu" -L "$w/sysroot" ./app || true
            else
                printf 'a-run\tNOT_TESTED\n' >> results.tsv
            fi
        fi
    fi
    headers=(--sysroot="$w/sysroot" -nostdinc -isystem "$header" -isystem "$header/armv7l-tizen-linux-gnueabi" -isystem "$builtin" -isystem "$w/sysroot/usr/include")
    if run_stage b-compile b-compile "${compile[@]}" "${headers[@]}" -c "$here/v0-streambuf.cc" -o streambuf.o; then
        run_stage b-link b-link "$lld" -m armelf_linux_eabi -shared -z defs streambuf.o \
            "$lib/libstdc++.so.6" "$lib/libc.so.6" "$lib/libgcc_s.so.1" -rpath-link "$lib" -o libstreambuf.so || true
        "${compile[@]}" "${headers[@]}" -S -emit-llvm "$here/v0-streambuf.cc" -o streambuf.ll
    fi
    cat results.tsv
done
