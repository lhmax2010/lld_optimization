#!/usr/bin/env bash
set -euo pipefail
payload=$1 role=$2 jobs=$3 llvm=$4 sdk=$5
source "$payload/environment.sh" "$llvm"
export K1_LOCK=$payload/guest-lock.json
here=$PWD
mkdir -p evidence
bind_tools "$here/evidence/tools"
test -f "$sdk/Makefile"
test "$(rpm -qf --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}' "$sdk/Makefile")" = arm-rpi4-linux-kernel-devel-6.12.80-0.armv7l
rpm -V --nodeps --noscripts arm-rpi4-linux-kernel-devel
test -s "$sdk/Module.symvers"
sha256sum "$sdk/Makefile" "$sdk/Module.symvers" "$sdk/include/config/auto.conf" > evidence/sdk.sha256
mkdir -p module
cp "$payload/"{Kbuild,left.c,right.c,workload.h} module/
(cd module && patch --fuzz=0 --batch -p1 -i "$payload/module-unique.patch")
m=$here/module
kbuild=(make -C "$sdk" "M=$m" "LLVM=$LLVM" ARCH=arm "-j$jobs" V=1)
if [[ $role == module ]]; then
    cp "$m/"{left.c,right.c,workload.h,Kbuild} evidence/
    for arm in unordered AB BA; do
        out=$here/evidence/$arm
        mkdir "$out"
        flags="-Map=$out/module.map"
        if [[ $arm != unordered ]]; then
            cp "$payload/module-$arm.order" "$out/requested.order"
            flags="$flags --symbol-ordering-file=$out/requested.order"
            unlink "$m/orderfile_k1.ko"
        fi
        "${kbuild[@]}" "LDFLAGS_MODULE=$flags" modules 2>&1 | tee "$out/kbuild.log"
        for f in left.o right.o orderfile_k1.mod orderfile_k1.o orderfile_k1.mod.o orderfile_k1.ko .left.o.cmd \
                 .right.o.cmd .orderfile_k1.o.cmd .orderfile_k1.ko.cmd; do
            cp "$m/$f" "$out/"
        done
        if [[ -f "$m/.module-common.o" ]]; then cp "$m/.module-common.o" "$out/"; fi
        "$K1_READELF" --sections --relocations --symbols --unwind --wide "$m/orderfile_k1.ko" > "$out/readelf.txt"
    done
else
    for lane in control temporal; do
        src=$here/$lane
        mkdir "$src"
        cp "$m/"{right.c,workload.h,Kbuild} "$src/"
        out=$here/evidence/$lane
        mkdir "$out"
        mode=0
        if [[ $lane == temporal ]]; then mode=1; fi
        for target in right.o right.s right.ll; do
            "${kbuild[@]/M=$m/M=$src}" "K1_TEMPORAL_PROBE=$mode" "$target" 2>&1 | tee -a "$out/kbuild.log"
        done
        cp "$src/"{right.c,workload.h,Kbuild,right.o,right.ll,right.s,.right.o.cmd,.right.s.cmd,.right.ll.cmd} "$out/"
        "$K1_READELF" --file-header --sections --relocations --symbols --unwind --wide "$out/right.o" > "$out/readelf.txt"
    done
fi
