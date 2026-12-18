#!/usr/bin/env bash
set -euo pipefail
qemu=$(realpath "$1")
target=$(realpath "$2")
variant=$(realpath "$3")
probe=$(realpath "$4")
desc=$(realpath "$5")
leaves=$(realpath "$6")
work=$(realpath "$7")
test "$(sha256sum "$qemu" | cut -d' ' -f1)" = 3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636
modules=/variant/usr/lib/tizen-extensions-crosswalk/common
paths=$modules:/usr/lib:/lib:/usr/lib/hal
sandbox=(--unshare-net --unshare-pid --die-with-parent
    --ro-bind "$target/usr/lib" /usr/lib --symlink usr/lib /lib
    --ro-bind "$target/etc" /etc --ro-bind "$target/usr/share" /usr/share
    --dev /dev --proc /proc --tmpfs /tmp
    --ro-bind "$variant" /variant --ro-bind "$qemu" /qemu-arm
    --ro-bind "$probe" /probe --ro-bind "$desc" /desc_gentool
    --ro-bind "$leaves" /leaf-targets.txt --bind "$work" /work
    --chdir /work --clearenv)
ulimit -c 0
status=0
timeout -k 2 60 bwrap "${sandbox[@]}" -- /qemu-arm -cpu max -L / \
    -E LD_LIBRARY_PATH="$paths" /probe > "$work/dlopen.stdout" 2> "$work/dlopen.stderr" || status=$?
printf '%s\n' "$status" > "$work/dlopen.exit"
status=0
timeout -k 2 60 bwrap "${sandbox[@]}" -- /qemu-arm -cpu max -L / \
    -E LD_LIBRARY_PATH="$paths" -E LD_PRELOAD=libcapi-media-image-util.so \
    /desc_gentool /usr/lib/tizen-extensions-crosswalk/common "$modules" \
    > "$work/descriptor.stdout" 2> "$work/descriptor.stderr" || status=$?
printf '%s\n' "$status" > "$work/descriptor.exit"
