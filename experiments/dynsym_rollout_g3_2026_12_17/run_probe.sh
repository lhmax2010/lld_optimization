#!/usr/bin/env bash
set -euo pipefail
if (( $# != 7 )); then
    printf '%s\n' 'usage: run_probe.sh QEMU TARGET_ROOT IMAGE_ROOT RPM_EXTRACT PROBE WORK MODE [bind model via MODEL]' >&2
    exit 64
fi
qemu=$(realpath "$1")
target=$(realpath "$2")
image=$(realpath "$3")
variant=$(realpath "$4")
probe=$(realpath "$5")
work=$(realpath "$6")
mode=$7
test "$(sha256sum "$qemu" | cut -d' ' -f1)" = 3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636
bind_model=()
model_arg=()
if [[ -n ${MODEL:-} ]]; then
    bind_model=(--ro-bind "$(realpath "$MODEL")" /model.tflite)
    model_arg=(/model.tflite)
fi
status=0
timeout -k 2 90 bwrap --unshare-net --unshare-pid --die-with-parent \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --symlink usr/bin /bin --dev /dev --proc /proc --tmpfs /tmp \
    --ro-bind "$target" /target --ro-bind "$image" /image --ro-bind "$variant" /variant \
    --ro-bind "$qemu" /qemu-arm --ro-bind "$probe" /probe --bind "$work" /work \
    "${bind_model[@]}" --chdir /work --clearenv /bin/bash -c '
        ulimit -c 0
        paths=/variant/usr/lib:/target/usr/lib:/target/lib:/image/usr/lib:/image/lib
        exec /qemu-arm -cpu max -L /target -E LD_DEBUG=bindings \
            /target/lib/ld-linux.so.3 --library-path "$paths" /probe "$@"
    ' _ "$mode" "${model_arg[@]}" > "$work/stdout" 2> "$work/loader.log" || status=$?
printf '%s\n' "$status" > "$work/exit-code"
exit "$status"
