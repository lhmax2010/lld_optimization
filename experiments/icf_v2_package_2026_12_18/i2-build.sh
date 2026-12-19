#!/usr/bin/env bash
set -euo pipefail

work=$(realpath "$1")
packaging=$(realpath "$2")
here=$(cd -- "$(dirname -- "$0")" && pwd)
patches="$here/../../patches"
scratch="$work/i2"
source="$work/llvm-source/llvm-22.1.8"
build="$work/lld-build"
stock="$scratch/stock/llvm-22.1.8"
ninja=$(sed -n 's/^CMAKE_MAKE_PROGRAM:[^=]*=//p' "$build/CMakeCache.txt")
clang=$(sed -n 's/^CMAKE_CXX_COMPILER:[^=]*=//p' "$build/CMakeCache.txt")

run() {
    local stage=$1 rc=0
    shift
    "$@" >"$scratch/$stage.log" 2>&1 || rc=$?
    printf '%s\n' "$rc" >"$scratch/$stage.exit"
    return "$rc"
}

if [[ ${3:-} != --resume-verified ]]; then
mkdir "$scratch"
mkdir "$scratch/stock" "$scratch/i1b-source" "$scratch/linker"
python3 -B - "$here/step0/source-audit.json" "$packaging" <<'PY'
import hashlib, json, sys
from pathlib import Path
manifest, packaging = map(Path, sys.argv[1:])
for name, identity in json.loads(manifest.read_text())['stack'].items():
    with (packaging/name).open('rb') as src:
        assert hashlib.file_digest(src,'sha256').hexdigest() == identity['native_sha256'], name
PY
run extract tar -xzf "$packaging/llvm-22.1.8.tar.gz" -C "$scratch/stock"
for p in 1334c36-to-61ef5d3.diff \
         0002-x86_64-hybrid-linkage-BOLT-clang-fixed-flags-and-arc.patch \
         0003-packaging-split-tool-subpackages-into-a-standalone-l.patch \
         0004-Select-Clang-PGO-profiles-from-the-toolchain.patch; do
    run "stock-$p" patch --batch --forward -d "$stock" -p1 -i "$packaging/$p"
done

cmp "$here/i1b-h1-exidx-prerequisite.patch" "$patches/04a-ehabi-icf-exidx-prerequisite.patch"
printf 'patch\tsha256\tcheck\tapply\n' > "$scratch/patch-application.tsv"
for p in 03-safe-icf-default-96bcbbe6.patch 04-ehabi-icf-correctness.patch \
         04a-ehabi-icf-exidx-prerequisite.patch 05-ehabi-icf-v2.patch \
         05a-ehabi-icf-v2-narrowing-fix.patch 05b-ehabi-icf-v2-negative-lit.patch; do
    run "$p.check" git -C "$stock" apply --check "$patches/$p"
    run "$p.apply" git -C "$stock" apply "$patches/$p"
    printf '%s\t%s\tPASS\tPASS\n' "$p" "$(sha256sum "$patches/$p" | cut -d' ' -f1)" >> "$scratch/patch-application.tsv"
done

run source-tests diff -qr "$source/lld/test" "$stock/lld/test"
run source-driver cmp "$source/lld/ELF/Driver.cpp" "$stock/lld/ELF/Driver.cpp"
run source-cmake cmp "$work/i1b/ELF-CMakeLists.before.txt" "$stock/lld/ELF/CMakeLists.txt"
python3 -B - "$source" "$stock" "$here/i1b-h1-source-match.tsv" "$scratch/source-gate.json" <<'PY'
import csv, hashlib, json, sys
from pathlib import Path
old, new, inventory, out = map(Path, sys.argv[1:])
icf = 'lld/ELF/ICF.cpp'
original = b'{rel.r_offset, rel.getType(ctx.arg.isMips64EL),'
changed = b'{static_cast<uint32_t>(rel.r_offset), rel.getType(ctx.arg.isMips64EL),'
digest = lambda data: hashlib.sha256(data).hexdigest()
files = {}
for entry in csv.DictReader(inventory.open(), delimiter='\t'):
    name = entry['path']
    before, after = (old/name).read_bytes(), (new/name).read_bytes()
    assert digest(before) == entry['sha256'], name
    if name == icf:
        assert before.count(original) == 1 and before.replace(original, changed) == after
    else:
        assert before == after, name
    files[name] = {'i1b_sha256': digest(before), 'i2_sha256': digest(after)}
out.write_text(json.dumps(dict(exact_single_cast=True, full_lld_test_tree_identical=True,
                               driver_identical=True, files=files), indent=2)+'\n')
PY

# Preserve the two I-1b inputs before updating the existing incremental tree.
for path in lld/ELF/ICF.cpp lld/ELF/CMakeLists.txt; do
    cp -p "$source/$path" "$scratch/i1b-source/"
    cp -p "$stock/$path" "$source/$path"
    touch "$source/$path"
done
run regenerate "$ninja" -C "$build" build.ninja
run build-commands "$ninja" -C "$build" -t commands lld
else
    test -f "$scratch/source-gate.json"
    test "$(cat "$scratch/build-commands.exit")" = 0
    test ! -f "$scratch/lld.exit"
    cmp "$source/lld/ELF/ICF.cpp" "$stock/lld/ELF/ICF.cpp"
    cmp "$source/lld/ELF/CMakeLists.txt" "$stock/lld/ELF/CMakeLists.txt"
fi
python3 -B - "$scratch" "$clang" <<'PY'
import hashlib, json, re, shlex, subprocess, sys
from pathlib import Path
scratch, compiler = map(Path, sys.argv[1:])
commands = (scratch/'build-commands.log').read_text().splitlines()
assert not any(re.search(r'(?:^|[\s,"\x27])-Wno-error(?:=|[\s"\x27]|$)', line) for line in commands)
icf, = [line for line in commands if '/lld/ELF/ICF.cpp' in line and ' -c ' in line]
args = shlex.split(icf)
assert str(compiler) in args and any(token.endswith('/lld/ELF/ICF.cpp') for token in args)
version = subprocess.check_output([compiler,'--version'],text=True).splitlines()[0]
revision = re.search(r'\b[0-9a-f]{40}\b',version)
compiler_digest = hashlib.sha256(compiler.read_bytes()).hexdigest()
(scratch/'compile-gate.json').write_text(json.dumps(dict(clang_version=version.split(' (',1)[0],
    clang_revision=revision[0] if revision else None,
    clang_sha256=compiler_digest, icf_command_sha256=hashlib.sha256(icf.encode()).hexdigest(),
    no_wno_error=True, audited_lld_commands=len(commands)),indent=2)+'\n')
PY
printf '%s\n' 'I-2: all six patches applied; source parity and compile argv gates passed.'
run lld /usr/bin/time -v -o "$scratch/lld.resources" "$ninja" -C "$build" -j6 lld
cp "$build/bin/lld" "$scratch/linker/ld.lld"
run linker-version "$scratch/linker/ld.lld" --version
run linker-elf readelf -lWd "$scratch/linker/ld.lld"
if grep -Eq 'INTERP|\(NEEDED\)' "$scratch/linker-elf.log"; then exit 1; fi
printf '%s\n' 'I-2: host Clang built LLD; running complete check-lld.'
run check-lld /usr/bin/time -v -o "$scratch/check-lld.resources" \
    env LIT_OPTS=-j2 "$ninja" -C "$build" -j6 check-lld
