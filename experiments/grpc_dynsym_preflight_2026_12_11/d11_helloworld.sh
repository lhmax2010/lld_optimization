#!/usr/bin/env bash
set -euo pipefail

# Usage: d11_helloworld.sh TARGET_ROOT GRPC_SOURCE BASELINE_EXTRACT CANDIDATE_EXTRACT EMPTY_WORKDIR
target=$(realpath "$1")
source=$(realpath "$2")
baseline=$(realpath "$3")
candidate=$(realpath "$4")
work=$(realpath "$5")
probe=$(dirname "$(realpath "$0")")/d11_helloworld.cc
[[ -z $(ls -A "$work") ]]

cp "$source/examples/protos/helloworld.proto" "$probe" "$work/"
cat > "$work/grpc-plugin" <<'WRAPPER'
#!/usr/bin/env bash
exec /usr/bin/qemu-arm-static -cpu max -L /target /target/lib/ld-linux.so.3 \
    --library-path /candidate/usr/lib:/grpc-source/cmake/build:/target/usr/lib:/target/lib \
    /grpc-source/cmake/build/grpc_cpp_plugin "$@"
WRAPPER
chmod +x "$work/grpc-plugin"

timeout 150 bwrap --unshare-net --unshare-pid --die-with-parent \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --symlink usr/bin /bin --dev /dev --proc /proc --tmpfs /tmp \
    --ro-bind "$target" /target --ro-bind "$target/emul" /emul \
    --ro-bind "$source" /grpc-source --ro-bind "$baseline" /baseline \
    --ro-bind "$candidate" /candidate --bind "$work" /work --chdir /work \
    --clearenv --setenv PATH /emul/usr/bin:/usr/bin /bin/bash -euo pipefail -c '
    ulimit -c 0
    qemu=(/usr/bin/qemu-arm-static -cpu max -L /target /target/lib/ld-linux.so.3)
    runtime=/target/usr/lib:/target/lib
    "${qemu[@]}" --library-path "$runtime" /target/usr/bin/protoc --version > protoc.version
    "${qemu[@]}" --library-path "$runtime" /target/usr/bin/protoc -I . \
        --cpp_out=. --grpc_out=. --plugin=protoc-gen-grpc=/work/grpc-plugin helloworld.proto
    for side in baseline candidate; do
        /emul/usr/bin/clang++ --target=armv7l-tizen-linux-gnueabi --sysroot=/target \
            --gcc-install-dir=/target/usr/lib/gcc/armv7l-tizen-linux-gnueabi/14.2.0 \
            -resource-dir=/target/usr/lib/clang/22 --ld-path=/emul/usr/bin/ld.lld -march=armv7-a -mthumb -mfpu=neon -mfloat-abi=softfp \
            -std=c++17 -Os -pthread -I/grpc-source/include -I. \
            helloworld.pb.cc helloworld.grpc.pb.cc d11_helloworld.cc \
            -Wl,--as-needed -Wl,-rpath-link,/"$side"/usr/lib -Wl,-rpath-link,/target/usr/lib \
            /"$side"/usr/lib/libgrpc++.so.1.76.0 /"$side"/usr/lib/libgrpc.so.51.0.0 \
            /"$side"/usr/lib/libgpr.so.51.0.0 -lprotobuf /target/usr/lib/libabsl_*.so \
            -o "$side"
        "${qemu[@]}" --library-path /"$side"/usr/lib:"$runtime" --list "./$side" > "$side.maps"
        grep -F "=> /$side/usr/lib/libgrpc++.so.1.76" "$side.maps" > /dev/null
        grep -F "=> /$side/usr/lib/libgrpc.so.51" "$side.maps" > /dev/null
        result=0
        /usr/bin/qemu-arm-static -cpu max -L /target -strace \
            -E LD_LIBRARY_PATH=/"$side"/usr/lib:"$runtime" "./$side" \
            > "$side.stdout" 2> "$side.qemu.log" || result=$?
        printf "%s\n" "$result" > "$side.exit"
    done
    test "$(cat baseline.exit)" = 0
    test "$(cat candidate.exit)" = 0
    cmp baseline.stdout candidate.stdout
    sha256sum baseline.stdout candidate.stdout
'
