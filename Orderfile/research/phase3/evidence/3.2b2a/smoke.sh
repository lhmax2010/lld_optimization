#!/bin/bash
set -euo pipefail
: "${E0_RUN:?Set E0 run directory}"
: "${RELEASE_EVIDENCE:?Set original Release evidence directory}"
: "${TRAINING_COLLECTION:?Set retained directory with the two FATE clips}"
b=$(jq -r .cwd "$RELEASE_EVIDENCE/g0/experiment.json")
s=$(jq -r .sysroot "$RELEASE_EVIDENCE/g0/experiment.json")
out="$E0_RUN/null-smoke"
mkdir "$out"
for group in R-A1 R-E0; do
  case "$group" in
    R-A1) elf="$RELEASE_EVIDENCE/links/R-A1/r1/result.elf" ;;
    R-E0) elf="$E0_RUN/r1/result.elf" ;;
  esac
  dest="$out/$group"
  mkdir "$dest"
  ln -s "$elf" "$dest/libavcodec.so.62"
  roots="$dest:$b/libavfilter:$b/libavformat:$b/libswresample:$b/libswscale:$b/libavutil"
  env -i PATH=/usr/bin:/bin LC_ALL=C QEMU_SET_ENV="LD_LIBRARY_PATH=$roots,LD_TRACE_LOADED_OBJECTS=1" \
    timeout 45 qemu-arm-static -cpu cortex-a15 -L "$s" "$b/ffmpeg" > "$dest/loader.txt"
  rg -F "libavcodec.so.62 => $dest/libavcodec.so.62" "$dest/loader.txt"
  for entry in AUD_MW_E.264:100 SVA_BA1_B.264:17; do
    sample=${entry%:*}
    expected=${entry#*:}
    strace -f -qq -e trace=openat -o "$dest/$sample.opens" \
      env -i PATH=/usr/bin:/bin LC_ALL=C QEMU_SET_ENV="LD_LIBRARY_PATH=$roots" \
      timeout 45 qemu-arm-static -cpu cortex-a15 -L "$s" "$b/ffmpeg" -nostdin -hide_banner \
      -loglevel info -xerror -threads 1 -i "$TRAINING_COLLECTION/$sample" -map 0:v:0 -threads:v 1 \
      -progress "$dest/$sample.progress" -nostats -f null - > "$dest/$sample.stdout" 2> "$dest/$sample.stderr"
    grep -Fqx "frame=$expected" "$dest/$sample.progress"
    grep -Fqx 'progress=end' "$dest/$sample.progress"
    rg -F "$dest/libavcodec.so.62" "$dest/$sample.opens" | rg -q ' = [0-9]+$'
    rg -q 'yuv420p.*176x144' "$dest/$sample.stderr"
    printf '%s %s PASS %s frames\n' "$group" "$sample" "$expected"
  done
done
