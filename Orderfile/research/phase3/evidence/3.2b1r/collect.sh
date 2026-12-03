#!/bin/bash
set -euo pipefail
: "${TEMPORAL_WORK:?Set isolated work directory}"
: "${TEMPORAL_SDK:?Set pinned ARM SDK}"
cd "$TEMPORAL_WORK/collection"
sysroot="$TEMPORAL_SDK/sysroot"
guest=(qemu-arm-static -cpu cortex-a15 -L "$sysroot")
prof=("${guest[@]}" "$sysroot/usr/bin/llvm-profdata")
bin="$TEMPORAL_WORK/build"
set -x
readelf -Wdn "$bin/libavcodec/libavcodec.so.62" > libavcodec.identity.txt
for case in AUD1 AUD2 SVA1 SVA2; do
  case "$case" in
    AUD*) sample=AUD_MW_E.264 ;;
    SVA*) sample=SVA_BA1_B.264 ;;
  esac
  test ! -e "$case.profraw"
  LLVM_PROFILE_FILE="$case.profraw" timeout 45 "${guest[@]}" \
    -E "LD_LIBRARY_PATH=$bin/libavcodec:$bin/libavutil" \
    ./decode_poc "$sample" "$case.yuv" 1 > "$case.stdout" 2> "$case.stderr"
  cmp "$sample.yuv" "$case.yuv"
  test -s "$case.profraw"
  "${prof[@]}" show --temporal-profile-traces --binary-ids "$case.profraw" > "$case.trace"
done
for group in canonical repeat; do
  case "$group" in canonical) cases=(AUD1.profraw SVA1.profraw);; repeat) cases=(AUD2.profraw SVA2.profraw);; esac
  "${prof[@]}" merge --num-threads=1 --temporal-profile-trace-reservoir-size=8 \
    --temporal-profile-max-trace-length=4096 "${cases[@]}" -o "$group.profdata"
  "${prof[@]}" show --temporal-profile-traces --binary-ids "$group.profdata" > "$group.trace"
  "${prof[@]}" order "$group.profdata" -o "$group.order"
done
cmp canonical.profdata repeat.profdata
cmp canonical.order repeat.order
