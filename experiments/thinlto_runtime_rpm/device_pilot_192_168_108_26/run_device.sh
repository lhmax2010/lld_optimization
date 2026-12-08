#!/bin/sh
# 192.168.108.26 pilot. Run only on the verified 20261203.094314 image.
set -eu
grep -q 'BUILD_ID=tizen-unified-toolchain_20261203.094314_tizen-headed-armv7l' /etc/os-release
test "$(uname -m)" = armv7l
test "$(getconf PAGESIZE)" = 4096
CPU_AFFINITY=${CPU_AFFINITY:-0}
command -v taskset >/dev/null
run_bench() { exec taskset -c "$CPU_AFFINITY" "$@"; }
if [ "$#" -ne 4 ]; then
  echo "usage: $0 PACKAGE BUNDLE_ROOT OUTPUT_DIR timing|memory" >&2
  exit 2
fi
package=$1 bundle_root=$2 out=$3 mode=$4
case "$package" in
  libpng) loops=10 ;;
  json-c) loops=50 ;;
  libwebp) loops=5 ;;
  *) echo "unknown package" >&2; exit 2 ;;
esac
case "$mode" in timing|memory) ;; *) exit 2 ;; esac
for variant in baseline thinlto; do
  bundle="$bundle_root/$package/$variant"
  test -x "$bundle/bench"
  (cd "$bundle" && sha256sum -c SHA256SUMS) >/dev/null
done
mkdir -p "$out"
printf 'package=%s\nmode=%s\nloops=%s\ncpu_affinity=%s\n' "$package" "$mode" "$loops" "$CPU_AFFINITY" >"$out/measurement-config.txt"
cat /proc/cpuinfo >"$out/cpuinfo.txt"
cat /proc/meminfo >"$out/meminfo-before.txt"
uname -a >"$out/uname.txt"

run_timing() {
  variant=$1 block=$2 slot=$3
  bundle="$bundle_root/$package/$variant"
  cat /proc/loadavg >"$out/load-$block-$slot.txt"
  if [ -r /sys/class/thermal/thermal_zone0/temp ]; then
    cat /sys/class/thermal/thermal_zone0/temp >"$out/temp-$block-$slot.txt"
  fi
  if [ -r /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq ]; then
    cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq >"$out/freq-$block-$slot.txt"
  fi
  result=$(LD_LIBRARY_PATH="$bundle/libs" run_bench "$bundle/bench" "$loops")
  printf '{"package":"%s","block":%s,"slot":%s,"variant":"%s","result":%s}\n' \
    "$package" "$block" "$slot" "$variant" "$result" >>"$out/timing.jsonl"
}

run_memory() {
  variant=$1 round=$2
  bundle="$bundle_root/$package/$variant"
  sample="$out/memory-$round-$variant"
  mkdir -p "$sample"
  LD_LIBRARY_PATH="$bundle/libs" run_bench "$bundle/bench" 2 3 >"$sample/result.json" 2>"$sample/stderr.log" &
  pid=$!
  n=0
  while [ ! -s "$sample/result.json" ] && [ "$n" -lt 100 ]; do
    sleep 0.05
    n=$((n+1))
  done
  if [ ! -s "$sample/result.json" ] || [ ! -r "/proc/$pid/smaps_rollup" ]; then
    wait "$pid" || true
    echo "memory sample unavailable: $variant $round" >&2
    exit 3
  fi
  cat "/proc/$pid/stat" >"$sample/stat-before.txt"
  cat "/proc/$pid/smaps_rollup" >"$sample/smaps_rollup.txt"
  cat "/proc/$pid/smaps" >"$sample/smaps.txt"
  cat "/proc/$pid/maps" >"$sample/maps.txt"
  cat "/proc/$pid/status" >"$sample/status.txt"
  cat "/proc/$pid/stat" >"$sample/stat-after.txt"
  wait "$pid"
  cat /proc/meminfo >"$sample/meminfo.txt"
}

if [ "$mode" = timing ]; then
  # Ten balanced blocks give 20 independent process executions per variant.
  block=1
  while [ "$block" -le 10 ]; do
    if [ $((block % 2)) -eq 1 ]; then order="baseline thinlto thinlto baseline";
    else order="thinlto baseline baseline thinlto"; fi
    slot=1
    for variant in $order; do run_timing "$variant" "$block" "$slot"; slot=$((slot+1)); done
    block=$((block+1))
  done
else
  round=1
  while [ "$round" -le 3 ]; do
    if [ $((round % 2)) -eq 1 ]; then order="baseline thinlto"; else order="thinlto baseline"; fi
    for variant in $order; do run_memory "$variant" "$round"; done
    round=$((round+1))
  done
fi
cat /proc/meminfo >"$out/meminfo-after.txt"
