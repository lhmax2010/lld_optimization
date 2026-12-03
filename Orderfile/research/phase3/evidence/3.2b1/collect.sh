#!/bin/bash
set -euo pipefail
: "${TEMPORAL_WORK:?Set to the isolated run directory}"
: "${TEMPORAL_SDK:?Set to the staged SDK directory}"
cd "$TEMPORAL_WORK/collection"
sdk="$TEMPORAL_SDK/sysroot"
build="$TEMPORAL_WORK/build"
guest=(qemu-arm-static -cpu cortex-a15 -L "$sdk")
profdata=("${guest[@]}" "$sdk/usr/bin/llvm-profdata")
ld_path="$build/libavcodec:$build/libavutil"
codec="$build/libavcodec/libavcodec.so.62"
util="$build/libavutil/libavutil.so.60"
set -x
"$TEMPORAL_WORK/bin/cc" -O2 "-I$build" "-I$TEMPORAL_WORK/src" \
  "$TEMPORAL_WORK/decode_poc.c" "-L$build/libavcodec" "-L$build/libavutil" \
  "-Wl,-rpath-link,$ld_path" -Wl,--build-id=sha1 -lavcodec -lavutil -ldl -o decode_poc
readelf -WhldnAS "$codec" > codec.elf.txt
readelf -WhldnAS "$util" > util.elf.txt
readelf -WhldnAS decode_poc > launcher.elf.txt
readelf -Ws "$codec" > codec.sym.txt
if rg -q '__llvm_prf_' util.elf.txt launcher.elf.txt; then
  echo 'Unexpected profile runtime in the control DSO or launcher' >&2
  exit 1
fi
rg -q '__llvm_prf_cnts' codec.elf.txt
rg -q '__llvm_prf_data' codec.elf.txt
rg -q '__llvm_profile_set_timestamp' codec.sym.txt
rg -q '__llvm_profile_write_file' codec.sym.txt
for case in AUD1 AUD2 SVA1 SVA2 MTB1 MTB2; do
  case "$case" in
    AUD*) input=AUD_MW_E.264; threads=1 ;;
    SVA*) input=SVA_BA1_B.264; threads=1 ;;
    MTB*) input=AUD_MW_E.264; threads=2 ;;
  esac
  test ! -e "$case.profraw"
  LLVM_PROFILE_FILE="$case.profraw" timeout 45 "${guest[@]}" \
    -E "LD_LIBRARY_PATH=$ld_path" ./decode_poc "$input" "$case.yuv" "$threads" \
    > "$case.stdout" 2> "$case.stderr"
  cmp "$input.yuv" "$case.yuv"
  test -s "$case.profraw"
  "${profdata[@]}" show --temporal-profile-traces --binary-ids "$case.profraw" > "$case.trace"
done
merge() {
  local name=$1 reservoir=$2 max=$3
  shift 3
  "${profdata[@]}" merge --num-threads=1 "--temporal-profile-trace-reservoir-size=$reservoir" \
    "--temporal-profile-max-trace-length=$max" "$@" -o "$name.profdata"
  "${profdata[@]}" show --temporal-profile-traces --binary-ids "$name.profdata" > "$name.trace"
  "${profdata[@]}" order "$name.profdata" -o "$name.order"
}
merge canonical 8 4096 AUD1.profraw SVA1.profraw
merge identical 8 4096 AUD1.profraw SVA1.profraw
merge rerun 8 4096 AUD2.profraw SVA2.profraw
merge reverse 8 4096 SVA1.profraw AUD1.profraw
merge truncated 8 32 AUD1.profraw SVA1.profraw
merge reservoir 1 4096 AUD1.profraw SVA1.profraw
merge reservoir_repeat 1 4096 AUD1.profraw SVA1.profraw
cmp canonical.profdata identical.profdata
cmp canonical.order identical.order
cmp reservoir.profdata reservoir_repeat.profdata
cmp reservoir.order reservoir_repeat.order
