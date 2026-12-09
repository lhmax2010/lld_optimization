#!/bin/bash
# Functional smoke only; QEMU elapsed time is never an ARM performance result.
set -euo pipefail
side=${1:?usage: run_qemu_pipeline.sh baseline|candidate}
case "$side" in
  baseline) root_name=GBS-ROOT ;;
  candidate) root_name=candidate-GBS-ROOT ;;
  *) exit 2 ;;
esac
here=$(cd -- "$(dirname -- "$0")/.." && pwd)
root="$here/$root_name/local/BUILD-ROOTS/scratch.armv7l.0"
payload="$here/runtime/$side"
out="$here/smoke/$side"
input="$here/bench/pcm_12s_48k_stereo.wav"
test -x "$payload/usr/bin/gst-launch-1.0"
test -f "$root/lib/ld-linux.so.3"
test "$(sha256sum "$input" | cut -d ' ' -f 1)" = 96037a8f05c6d1ffc6fe786480e705a08f6352b4eea66a811b22f8bebcbb7178
mkdir -p "$out"
timeout 120 bwrap --unshare-user --uid 0 --gid 0 --unshare-net \
  --ro-bind "$root" / --ro-bind "$payload" /opt \
  --tmpfs /tmp --ro-bind "$input" /tmp/input.wav --bind "$out" /var/tmp \
  --ro-bind /usr/bin/qemu-arm-static /usr/bin/qemu-arm-static --proc /proc --dev /dev \
  --setenv LD_LIBRARY_PATH /opt/usr/lib \
  --setenv LD_DEBUG libs \
  --setenv GST_PLUGIN_PATH_1_0 /opt/usr/lib/gstreamer-1.0 \
  --setenv GST_PLUGIN_SYSTEM_PATH_1_0 '' \
  --setenv GST_REGISTRY_1_0 /tmp/registry.bin \
  --setenv GST_REGISTRY_FORK no \
  /usr/bin/qemu-arm-static -L / /opt/usr/bin/gst-launch-1.0 -q \
  filesrc location=/tmp/input.wav '!' wavparse '!' audioconvert '!' audioresample '!' \
  'audio/x-raw,format=S16LE,rate=44100,channels=1' '!' \
  filesink sync=false location=/var/tmp/audio-44100-mono.s16le \
  > "$out/stdout.log" 2> "$out/loader-stderr.log"
sha256sum "$out/audio-44100-mono.s16le" > "$out/output.sha256"
printf '%s\n' "side=$side" "exit=0" "$(cat "$out/output.sha256")" > "$out/result.txt"
