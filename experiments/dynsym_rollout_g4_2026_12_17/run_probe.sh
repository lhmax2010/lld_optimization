#!/usr/bin/env bash
set -euo pipefail
if (( $# != 7 )); then
    printf '%s\n' 'usage: run_probe.sh QEMU TARGET_ROOT NNFW_RPM_EXTRACT PROBE WORK BACKEND NNPACKAGE' >&2
    exit 64
fi
qemu=$(realpath "$1")
target=$(realpath "$2")
variant=$(realpath "$3")
probe=$(realpath "$4")
work=$(realpath "$5")
mode=$6
package=$(realpath "$7")
test "$(sha256sum "$qemu" | cut -d' ' -f1)" = 3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636
status=0
timeout -k 2 60 bwrap --unshare-net --unshare-pid --die-with-parent \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --symlink usr/bin /bin --dev /dev --proc /proc --tmpfs /tmp \
    --ro-bind "$target" /target --ro-bind "$variant" /variant --ro-bind "$package" /nnpackage \
    --ro-bind "$qemu" /qemu-arm --ro-bind "$probe" /probe --bind "$work" /work \
    --chdir /work --clearenv /bin/bash -c '
        ulimit -c 0
        paths=/variant/usr/lib:/variant/usr/lib/nnfw/backend:/target/usr/lib:/target/lib
        exec /qemu-arm -cpu max -L /target -E LD_DEBUG=bindings -E LD_BIND_NOW=1 \
            /target/lib/ld-linux.so.3 --library-path "$paths" /probe "$@"
    ' _ "$mode" /nnpackage > "$work/stdout" 2> "$work/loader.log" || status=$?
printf '%s\n' "$status" > "$work/exit-code"
exit "$status"
