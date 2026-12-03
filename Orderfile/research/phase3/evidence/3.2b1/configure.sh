#!/bin/bash
set -euo pipefail
: "${TEMPORAL_WORK:?Set to the isolated run directory}"
cd "$TEMPORAL_WORK/build"
exec "$TEMPORAL_WORK/src/configure" \
  --arch=arm --cpu=armv7-a --target-os=linux --enable-cross-compile \
  --cc="$TEMPORAL_WORK/bin/cc" --cxx="$TEMPORAL_WORK/bin/cc" --ld="$TEMPORAL_WORK/bin/cc" \
  --host-cc=/usr/bin/gcc --host-ld=/usr/bin/gcc \
  --ar=/usr/bin/ar --nm=/usr/bin/nm --ranlib=/usr/bin/ranlib \
  --disable-autodetect --disable-everything --disable-programs --disable-doc \
  --disable-avformat --disable-avdevice --disable-avfilter --disable-swscale --disable-swresample \
  --disable-network --disable-stripping --enable-shared --disable-static \
  --enable-decoder=h264 --enable-parser=h264 --enable-pthreads \
  --extra-cflags=-ffunction-sections --extra-ldflags=-Wl,--build-id=sha1
