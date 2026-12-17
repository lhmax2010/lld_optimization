#!/usr/bin/env bash
set -euo pipefail

# QEMU 8.2.2, frozen target root, Candidate RPM extract, saved D-12 probe, output.
qemu=$(realpath "$1")
target=$(realpath "$2")
candidate=$(realpath "$3")
probe=$(realpath "$4")
work=$(realpath "$5")

test "$(sha256sum "$qemu" | cut -d' ' -f1)" = 3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636
status=0
timeout 45 bwrap --unshare-net --unshare-pid --die-with-parent \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --symlink usr/bin /bin --dev /dev --proc /proc --tmpfs /tmp \
    --ro-bind "$target" /target --ro-bind "$candidate" /variant --ro-bind "$qemu" /qemu-arm \
    --ro-bind "$probe" /probe --bind "$work" /work --chdir /work --clearenv /bin/bash -c '
        ulimit -c 0
        paths=/variant/usr/lib:/target/usr/lib:/target/lib
        /qemu-arm -cpu max -L /target /target/lib/ld-linux.so.3 --library-path "$paths" --list /probe > loader-list.txt
        grep -Fq "=> /variant/usr/lib/libgrpc.so.51" loader-list.txt || exit 125
        grep -Fq "=> /variant/usr/lib/libgrpc++.so.1.76" loader-list.txt || exit 125
        exec /qemu-arm -cpu max -L /target -strace -E LD_LIBRARY_PATH="$paths" /probe
    ' > "$work/stdout" 2> "$work/qemu.log" || status=$?
printf '%s\n' "$status" > "$work/exit-code"
