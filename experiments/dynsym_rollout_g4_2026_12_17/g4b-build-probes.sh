#!/usr/bin/env bash
set -euo pipefail
target=$(realpath "$1")
headers=$(realpath "$2")
variant=$(realpath "$3")
work=$(realpath "$4")
dir=$(cd -- "$(dirname -- "$0")" && pwd)
bwrap --unshare-net --unshare-pid --die-with-parent \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
    --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$target/emul" /emul --ro-bind "$target" /target \
    --ro-bind "$headers" /headers --ro-bind "$variant" /nnfw --ro-bind "$dir" /sources \
    --bind "$work" /output --clearenv --setenv PATH /emul/usr/bin:/usr/bin \
    -- /bin/bash -euc '
        flags=(--target=armv7l-tizen-linux-gnueabi --sysroot=/target
            --gcc-install-dir=/target/usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0
            -resource-dir /target/usr/lib/clang/22 --ld-path=/emul/usr/bin/ld.lld
            -mthumb -mfpu=neon-vfpv4 -mfloat-abi=softfp -std=c++17 -O2)
        LD_LIBRARY_PATH=/emul/usr/lib64 /emul/usr/bin/clang++ "${flags[@]}" -I/headers /sources/g4b-inference-probe.cpp \
            -L/nnfw/usr/lib -Wl,-rpath-link,/nnfw/usr/lib -lnnfw-dev -o /output/inference-probe
        LD_LIBRARY_PATH=/emul/usr/lib64 /emul/usr/bin/clang++ "${flags[@]}" /sources/g4b-train-factory.cpp -ldl -o /output/train-factory
    '
