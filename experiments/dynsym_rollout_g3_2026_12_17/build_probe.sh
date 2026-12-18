#!/usr/bin/env bash
set -euo pipefail
if (( $# != 3 )); then
    printf '%s\n' 'usage: build_probe.sh BASELINE_BUILD_ROOT INTERFACE_HEADERS WORK' >&2
    exit 64
fi
target=$(realpath "$1")
headers=$(realpath "$2")
work=$(realpath "$3")
dir=$(cd -- "$(dirname -- "$0")" && pwd)
bwrap --unshare-net --unshare-pid --die-with-parent \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
    --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$target/emul" /emul --ro-bind "$target" /target \
    --ro-bind "$headers" /headers --ro-bind "$dir/loader_probe.cpp" /source.cpp --bind "$work" /output \
    --clearenv --setenv PATH /emul/usr/bin:/usr/bin --setenv LD_LIBRARY_PATH /emul/usr/lib64 -- \
    /emul/usr/bin/clang++ --target=armv7l-tizen-linux-gnueabi --sysroot=/target \
    --gcc-install-dir=/target/usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0 \
    -resource-dir /target/usr/lib/clang/22 --ld-path=/emul/usr/bin/ld.lld \
    -mthumb -mfpu=neon-vfpv4 -mfloat-abi=softfp -std=c++17 -O2 \
    -I/headers /source.cpp -ldl -o /output/loader-probe
