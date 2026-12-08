#!/usr/bin/env bash
set -euo pipefail
payload=$1 role=$2 jobs=$3 llvm=$4
source "$payload/environment.sh" "$llvm"
export K1_LOCK=$payload/guest-lock.json K1_RECORD=$payload/record.py K1_CAPTURE_MAP=1
here=$PWD
mkdir -p "$here/evidence" "$here/o"
bind_tools "$here/evidence/tools"
(cd "$here" && sha256sum -c "$payload/published-source.sha256")
patch --fuzz=0 --batch -p1 -i "$payload/VMLINUX_BCD_POC.patch"
python3 "$K1_RECORD" --inject scripts/link-vmlinux.sh
sha256sum scripts/link-vmlinux.sh > evidence/instrumented-link-script.sha256
printf '%s\n' '-arm-rpi4' > localversion-tizen
o=$here/o
cp "$payload/published.config" "$o/.config"
set -x
make "O=$o" "LLVM=$LLVM" ARCH=arm "-j$jobs" V=1 olddefconfig
set +x
# Permit only tool identification strings to be recalculated by olddefconfig.
python3 - "$payload/published.config" "$o/.config" <<'PY'
import re, sys
def config(path):
    values = {}
    for line in open(path):
        match = re.match(r"(CONFIG_\w+)=(.*)$|# (CONFIG_\w+) is not set$", line)
        if match:
            values[match[1] or match[3]] = match[2] if match[1] else "n"
    return values
old, new = map(config, sys.argv[1:])
for key in sorted(old.keys() | new.keys()):
    a, b = old.get(key, "n"), new.get(key, "n")
    if a != b:
        print(f"olddefconfig: {key}: {a} -> {b}")
        if key not in {"CONFIG_CC_VERSION_TEXT", "CONFIG_CC_VERSION", "CONFIG_CLANG_VERSION",
                       "CONFIG_LD_VERSION", "CONFIG_LLD_VERSION", "CONFIG_AS_VERSION"}:
            raise SystemExit("published config changed outside compiler version fields")
for key, wanted in {"CONFIG_ARM":"y", "CONFIG_CC_IS_CLANG":"y", "CONFIG_LD_IS_LLD":"y",
                    "CONFIG_LD_DEAD_CODE_DATA_ELIMINATION":"n", "CONFIG_LTO_CLANG":"n",
                    "CONFIG_KALLSYMS":"y"}.items():
    if new.get(key, "n") != wanted:
        raise SystemExit(f"configuration gate failed: {key}={wanted}")
PY
diff -u "$payload/published.config" "$o/.config" > evidence/published-config.diff || [[ $? == 1 ]]
if [[ $role == A0 ]]; then modes=(A0); else modes=(A1 AB BA); fi
for arm in "${modes[@]}"; do
    export K1_LINK_LOG_DIR=$here/evidence/$arm/links
    mkdir -p "$K1_LINK_LOG_DIR"
    out=${K1_LINK_LOG_DIR%/links}
    settings=(K1_BCD_SECTIONS=1 K1_ORDERFILE=)
    case $arm in
        A0) settings=(K1_BCD_SECTIONS=0 K1_ORDERFILE=);;
        AB|BA)
            cp "$payload/K-$arm.order" "$out/requested.order"
            settings[1]="K1_ORDERFILE=$out/requested.order";;
    esac
    if [[ $arm == AB || $arm == BA ]]; then
        # Owned worker path. Clear only the previously archived final link target.
        test -s "$o/vmlinux" && test -s "$here/evidence/$previous/vmlinux"
        unlink "$o/vmlinux"
    fi
    cmd=(make "O=$o" "LLVM=$LLVM" ARCH=arm "-j$jobs" V=1 "${settings[@]}" zImage)
    printf '%q ' "${cmd[@]}" > "$out/kbuild-command.sh"
    printf '\n' >> "$out/kbuild-command.sh"
    "${cmd[@]}" 2>&1 | tee "$out/kbuild.log"
    for f in vmlinux System.map .config arch/arm/kernel/vmlinux.lds lib/bcd.o \
             lib/.bcd.o.cmd arch/arm/boot/Image arch/arm/boot/zImage; do
        cp "$o/$f" "$out/"
    done
    find "$o" -maxdepth 1 -type f -name "*.map" -exec cp -t "$out/links/" {} +
    for f in Module.symvers .vmlinux.cmd .vmlinux.o.cmd .btf.vmlinux.bin.o .vmlinux.export.o \
             init/version-timestamp.o .tmp_vmlinux1.kallsyms.o .tmp_vmlinux2.kallsyms.o .tmp_vmlinux3.kallsyms.o; do
        if [[ -f "$o/$f" ]]; then cp "$o/$f" "$out/"; fi
    done
    compressed_cmd=$o/arch/arm/boot/compressed/.vmlinux.cmd
    if [[ -s $compressed_cmd ]]; then cp "$compressed_cmd" "$out/compressed-vmlinux.cmd"; fi
    # The intermediate ET_REL can be large. Keep actual section/symbol evidence and its digest.
    (cd "$o" && sha256sum vmlinux.o vmlinux.a) > "$out/intermediate.sha256"
    "$K1_READELF" --sections --wide "$o/vmlinux.o" > "$out/intermediate-sections.txt"
    "$K1_READELF" --symbols --wide "$o/vmlinux.o" | awk '/_bcd2bin|_bin2bcd/' > "$out/intermediate-bcd.txt"
    "$K1_READELF" --sections --program-headers --notes --unwind --wide "$out/vmlinux" > "$out/readelf.txt"
    previous=$arm
done
