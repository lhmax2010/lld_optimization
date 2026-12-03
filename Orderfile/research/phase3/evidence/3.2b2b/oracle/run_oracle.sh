#!/bin/bash
set -euo pipefail
: "${ORACLE_DIR:?Set harness directory}"
: "${RELEASE_EVIDENCE:?Set Phase 3 evidence directory}"
: "${E0_RUN:?Set E0 retention directory}"
: "${E1_RUN:?Set E1 run directory}"
: "${TRAINING_COLLECTION:?Set directory for the two frozen training clips}"
: "${HELD_OUT_COLLECTION:?Set frozen CABAC clip/oracle directory}"
b=$(jq -r .cwd "$RELEASE_EVIDENCE/g0/experiment.json")
s=$(jq -r .sysroot "$RELEASE_EVIDENCE/g0/experiment.json")
for group in R-A1 R-A2 R-E0 R-E1; do
  case "$group" in
    R-A1|R-A2) elf="$RELEASE_EVIDENCE/links/$group/r1/result.elf" ;;
    R-E0) elf="$E0_RUN/r1/result.elf" ;;
    R-E1) elf="$E1_RUN/r1/result.elf" ;;
  esac
  out="$ORACLE_DIR/$group"
  mkdir "$out"
  ln -s "$elf" "$out/libavcodec.so.62"
  for sample in AUD_MW_E.264 SVA_BA1_B.264 CABASTBR3_Sony_B.jsv; do
    case "$sample" in
      AUD*) count=100; width=176; height=144; delay=0; fixture="$TRAINING_COLLECTION/$sample" ;;
      SVA*) count=17; width=176; height=144; delay=0; fixture="$TRAINING_COLLECTION/$sample" ;;
      CAB*) count=25; width=352; height=288; delay=2; fixture="$HELD_OUT_COLLECTION/$sample" ;;
    esac
    strace -f -qq -e trace=openat -o "$out/$sample.opens" \
      env -i PATH=/usr/bin:/bin LC_ALL=C QEMU_SET_ENV="LD_LIBRARY_PATH=$out:$b/libavutil" \
      timeout 45 qemu-arm-static -cpu cortex-a15 -L "$s" "$ORACLE_DIR/decode_release" \
      "$fixture" "$out/$sample.yuv" 1 "$width" "$height" "$delay" > "$out/$sample.stdout" 2> "$out/$sample.stderr"
    grep -Fqx "libavcodec=$out/libavcodec.so.62" "$out/$sample.stdout"
    grep -Fqx "frames=$count requested_threads=1 active_thread_type=0" "$out/$sample.stdout"
    rg -F "$out/libavcodec.so.62" "$out/$sample.opens" | rg -q ' = [0-9]+$'
    rg -F "$b/libavutil/libavutil.so.60" "$out/$sample.opens" | rg -q ' = [0-9]+$'
    if [[ "$sample" != CAB* ]]; then
      cmp "$TRAINING_COLLECTION/$sample.yuv" "$out/$sample.yuv"
    fi
    printf '%s %s %s frames\n' "$group" "$sample" "$count"
  done
done
