#!/usr/bin/env bash
set -euo pipefail

qemu=$(realpath "$1")
target=$(realpath "$2")
work=$(realpath "$3")
out=$(realpath "$4")
suite=/usr/lib/nnstreamer/bin/unittest-nnstreamer
filter=/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so
qemu_sha=3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636
test "$(sha256sum "$qemu" | cut -d' ' -f1)" = "$qemu_sha"
"$qemu" --version | head -1 > "$out/qemu-version.txt"
fixtures="$work/baseline$suite/tests/test_models"
test -f "$fixtures/models/add.tflite"
ulimit -c 0

for repeat in 1 2; do
    sides=(baseline candidate)
    if [[ $repeat == 2 ]]; then sides=(candidate baseline); fi
    for side in "${sides[@]}"; do
        (
            cd "$fixtures"
            find . -type f -print0 | sort -z | xargs -0 sha256sum
        ) > "$out/fixtures-$repeat-$side.sha256"
        for tool in unittest_tizen_tensorflow2_lite unittest_tizen_tensorflow2_lite-set unittest_filter_tensorflow2_lite; do
            trial="$out/$repeat/$side/$tool"
            mkdir -p "$trial"
            sha256sum "$work/$side$filter" | cut -d' ' -f1 > "$trial/filter-before.sha256"
            sha256sum "$work/$side$suite/tests/$tool" | cut -d' ' -f1 > "$trial/test.sha256"
            status=0
            timeout -k 3 240 bwrap --unshare-net --unshare-pid --die-with-parent \
                --ro-bind "$work/$side/usr/lib" /usr/lib --symlink usr/lib /lib \
                --ro-bind "$target/etc" /etc --ro-bind "$target/usr/share" /usr/share \
                --ro-bind "$qemu" /qemu-arm --ro-bind "$work/nnstreamer-test.ini" /nnstreamer-test.ini \
                --ro-bind "$fixtures" /fixtures/tests/test_models \
                --dev /dev --proc /proc --tmpfs /tmp --tmpfs /run \
                --bind "$trial" /results --chdir /results --clearenv \
                -- /qemu-arm -cpu max -L / \
                    -E HOME=/tmp -E LD_DEBUG=files -E LD_DEBUG_OUTPUT=/results/loader \
                    -E LD_LIBRARY_PATH=/usr/lib:/usr/lib/gstreamer-1.0:/usr/lib/hal \
                    -E NNSTREAMER_CONF=/nnstreamer-test.ini -E NNSTREAMER_SOURCE_ROOT_PATH=/fixtures \
                    -E GST_REGISTRY_FORK=no -E GST_REGISTRY=/results/registry.bin \
                    -E GST_PLUGIN_SYSTEM_PATH_1_0=/usr/lib/gstreamer-1.0 \
                    "$suite/tests/$tool" --gtest_output=xml:/results/gtest.xml \
                >"$trial/stdout.log" 2>"$trial/stderr.log" || status=$?
            printf '%s\n' "$status" > "$trial/exit-code"
            sha256sum "$work/$side$filter" | cut -d' ' -f1 > "$trial/filter-after.sha256"
            printf 'repeat=%s side=%s test=%s exit=%s\n' "$repeat" "$side" "$tool" "$status"
        done
    done
done
