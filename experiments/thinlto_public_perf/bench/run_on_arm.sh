#!/bin/sh
# Execute only after the bundle is placed in an authorized private ARM directory.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
[ "$(uname -m)" = armv7l ] || { echo 'ARMv7l device required' >&2; exit 2; }
[ "$#" -eq 2 ] || { echo "usage: $0 harfbuzz|ffmpeg blocks(1..5)" >&2; exit 2; }
component=$1
blocks=$2
case "$component" in harfbuzz|ffmpeg) ;; *) exit 2;; esac
case "$blocks" in 1|2|3|4|5) ;; *) exit 2;; esac
out="$here/output/$component"
mkdir -p "$out"
printf 'component,block,position,variant,exit,frequency_khz,temperature_mC,log\n' > "$out/trials.csv"
read_optional() { [ -r "$1" ] && cat "$1" || printf 'NA'; }
block=1
while [ "$block" -le "$blocks" ]; do
  if [ $((block % 2)) -eq 1 ]; then order='baseline thinlto thinlto baseline';
  else order='thinlto baseline baseline thinlto'; fi
  position=1
  for variant in $order; do
    lib="$here/$component/$variant/usr/lib"
    bin="$here/$component/$variant/usr/bin"
    [ -d "$lib" ] || exit 2
    log="$out/${block}_${position}_${variant}.log"
    freq=$(read_optional /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq)
    temp=$(read_optional /sys/class/thermal/thermal_zone0/temp)
    status=0
    if [ "$component" = harfbuzz ]; then
      LD_LIBRARY_PATH="$lib" "$here/bench_exec" \
        "$here/hb_shape_bench" "$here/Estedad-VF.ttf" 5000 >"$log" 2>&1 || status=$?
    else
      LD_LIBRARY_PATH="$lib" "$here/bench_exec" \
        "$bin/ffmpeg" -hide_banner -nostdin -loglevel error -benchmark \
        -i "$here/pcm_12s_48k_stereo.wav" -c:a aac -b:a 128k \
        -f null - >"$log" 2>&1 || status=$?
    fi
    printf '%s,%s,%s,%s,%s,%s,%s,%s\n' "$component" "$block" "$position" \
      "$variant" "$status" "$freq" "$temp" "$log" >> "$out/trials.csv"
    [ "$status" -eq 0 ] || { echo "trial failed: $log" >&2; exit "$status"; }
    position=$((position + 1))
  done
  block=$((block + 1))
done
