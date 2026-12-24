#!/usr/bin/env bash
# Host capability probe on a tiny ARM ELF. No ARM code is executed.
set -euo pipefail
umask 077
toolchain=$(realpath "$1")
work=$(realpath "$2")
mkdir -p "$work/probe"
cd "$work/probe"
# The selective archive reader preserves contents without its executable modes.
install -m 700 "$toolchain/bin/clang" clang
install -m 700 "$toolchain/bin/lld" ld.lld
sha256sum clang ld.lld
./clang --version
./ld.lld --version
cat > pointer.s <<'ASM'
.data
.p2align 2
.hidden value
value:
.word 7
.global pointer
pointer:
.word value
ASM
./clang -target armv7l-tizen-linux-gnueabi -c pointer.s -o pointer.o
./ld.lld -m armelf_linux_eabi -shared --fatal-warnings pointer.o -o ordinary.so
./ld.lld -m armelf_linux_eabi -shared --fatal-warnings -z pack-relative-relocs pointer.o -o packed.so
readelf -dWr ordinary.so > ordinary.readelf
readelf -dWr packed.so > packed.readelf
grep 'R_ARM_RELATIVE' ordinary.readelf
grep -E '\((RELR|RELRSZ|RELRENT)\)' packed.readelf
if grep -q 'R_ARM_RELATIVE' packed.readelf; then exit 1; fi
readelf --string-dump=.comment packed.so > packed.comment
grep -E 'Linker: LLD 22\.0\.0.*efe9a8c954' packed.comment
sha256sum pointer.o ordinary.so packed.so
