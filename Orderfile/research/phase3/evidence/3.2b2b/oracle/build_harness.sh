#!/bin/bash
set -euo pipefail
: "${ORACLE_DIR:?Set harness directory}"
: "${RELEASE_BUILD:?Set retained header and library directory}"
: "${HARNESS_CC:?Set the retained 3.2b1 ARM Clang wrapper}"
cd "$ORACLE_DIR"
set -x
"$HARNESS_CC" -O2 "-I$RELEASE_BUILD" decode_release.c \
  "-L$RELEASE_BUILD/libavcodec" "-L$RELEASE_BUILD/libavutil" \
  "-Wl,-rpath-link,$RELEASE_BUILD/libavcodec:$RELEASE_BUILD/libavutil" \
  -Wl,--build-id=sha1 -lavcodec -lavutil -ldl -o decode_release
