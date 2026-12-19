#!/usr/bin/env bash
set -euo pipefail

build=$(realpath "$1")
ninja=$(realpath "$2")
compilers=$(realpath "$3")
work=$(realpath "$4")
clang="$build/bin/clang-22"
lit="$build/bin/llvm-lit"
suite="$build/tools/clang/test/Driver"
l6sha=154577b8ae4be566cbe7a4d0949b15f0e64a08352e3637885756ccae835440da
basesha=6c241459fe3361833480566bce776bb633145da12084bf8f51241b9e6f7fb885
hash() { sha256sum "$1" | cut -d' ' -f1; }
test "$(hash "$clang")" = "$l6sha"
test "$(hash "$compilers/clang-l6")" = "$l6sha"
test "$(hash "$compilers/clang-baseline")" = "$basesha"

exec 9>"$work/driver-test.lock"
flock -n 9
status=0
/usr/bin/time -v -o "$work/ninja-resources.txt" "$ninja" -C "$build" -j4 llvm-dis llvm-objcopy \
    >"$work/ninja.log" 2>&1 || status=$?
printf '%s\n' "$status" >"$work/ninja.exit"
test "$status" = 0
sha256sum "$build/bin/llvm-dis" "$build/bin/llvm-objcopy" > "$work/tool-sha256.txt"

swap="$build/bin/.clang-22-l6-test-swap"
test ! -e "$swap"
restore() {
    cp "$compilers/clang-l6" "$swap"
    chmod --reference="$compilers/clang-l6" "$swap"
    mv -f "$swap" "$clang"
}
trap restore EXIT
cp "$compilers/clang-baseline" "$swap"
chmod --reference="$compilers/clang-baseline" "$swap"
mv -f "$swap" "$clang"
common=(--no-progress-bar -j4 --filter-out '/clang-shared-libgcc-helpers\.c$')
status=0
"$lit" "${common[@]}" -o "$work/baseline.json" "$suite" > "$work/baseline.log" 2>&1 || status=$?
printf '%s\n' "$status" >"$work/baseline.exit"
restore
status=0
"$lit" "${common[@]}" -o "$work/l6.json" "$suite" > "$work/l6.log" 2>&1 || status=$?
printf '%s\n' "$status" >"$work/l6.exit"
status=0
"$lit" --no-progress-bar -j4 -o "$work/focused.json" "$suite/clang-shared-libgcc-helpers.c" \
    >"$work/focused.log" 2>&1 || status=$?
printf '%s\n' "$status" >"$work/focused.exit"
test "$(hash "$clang")" = "$l6sha"
