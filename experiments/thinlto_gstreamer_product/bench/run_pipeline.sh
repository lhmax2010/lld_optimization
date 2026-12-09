#!/bin/sh
# Private GStreamer runtime only. The caller provides the variant payload root.
set -eu
if [ "$#" -ne 3 ]; then
    echo "usage: $0 VARIANT_ROOT INPUT_WAV OUTPUT_DIR" >&2
    exit 2
fi
variant=$1
input=$2
output=$3
expected=96037a8f05c6d1ffc6fe786480e705a08f6352b4eea66a811b22f8bebcbb7178
actual=$(sha256sum "$input" | cut -d ' ' -f 1)
[ "$actual" = "$expected" ] || { echo "input hash mismatch" >&2; exit 3; }
[ -x "$variant/usr/bin/gst-launch-1.0" ] || { echo "private gst-launch missing" >&2; exit 4; }
mkdir -p "$output"
export LD_LIBRARY_PATH="$variant/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export GST_PLUGIN_PATH_1_0="$variant/usr/lib/gstreamer-1.0"
export GST_PLUGIN_SYSTEM_PATH_1_0=
export GST_REGISTRY_1_0="$output/registry.bin"
export GST_DEBUG_NO_COLOR=1
"$variant/usr/bin/gst-launch-1.0" -q \
    filesrc location="$input" ! wavparse ! audioconvert ! audioresample ! \
    'audio/x-raw,format=S16LE,rate=44100,channels=1' ! \
    filesink sync=false location="$output/audio-44100-mono.s16le"
sha256sum "$output/audio-44100-mono.s16le"
