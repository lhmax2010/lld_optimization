#!/usr/bin/env bash
# Build either actual profiling lane against one common, sealed H.264 Release.
set -euo pipefail
test "$#" = 3
lane=$1
case "$lane" in g|n) ;; *) exit 2;; esac
action=$2
run=$(realpath -m "$3")
source=$(cd "$(dirname "$0")" && pwd)
suite=$(cd "$source/../.." && pwd)
: "${GBS_CONF:?Set a locked GBS configuration}"
: "${LLVM_ROOT:?Set the verified LLVM 22.1.8 directory}"
source_args=()
if [[ -n ${FFMPEG_SOURCE_TAR:-} ]]; then
  source_args=(--source-tar "$(realpath -e "$FFMPEG_SOURCE_TAR")")
fi
mkdir -p "$run"
profile_tool="$LLVM_ROOT/bin/llvm-profdata"
wf="$suite/workflow/arm-workflow.py"
case "$action" in
  baseline)
    python3 -B "$wf" prepare ffmpeg --work "$run/base" --llvm "$LLVM_ROOT" "${source_args[@]}"
    GBS_OF_H264=1 GBS_OF_PHASE=0 GBS_OF_ENTRY=0 python3 -B "$wf" build-release ffmpeg --work "$run/base"
    mkdir -p "$run/a"
    cp -a "$run/base/gbs/ffmpeg-baseline/extracted" "$run/a/"
    ;;
  train)
    python3 -B "$wf" prepare ffmpeg --work "$run/$lane" --llvm "$LLVM_ROOT" "${source_args[@]}"
    entry=0; if [[ $lane == g ]]; then entry=1; fi
    GBS_OF_H264=1 GBS_OF_PHASE=1 GBS_OF_ENTRY=$entry python3 -B "$wf" build-training ffmpeg --work "$run/$lane"
    ;;
  collect|collect-dev)
    sysroot=${COMMON_SYSROOT:-$(realpath "$run/$lane"/gbs/ffmpeg-training/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.*)}
    extra=()
    output="$run/$lane-capture"
    if [[ $action == collect-dev ]]; then
        test "$lane" = n
        extra+=(--dev)
        output="$run/dev-capture"
    fi
    python3 -B "$source/collect_workflow.py" "$run/$lane/gbs/ffmpeg-training/extracted" "$sysroot" "$run/media" \
       "$output" "$profile_tool" --mode "$lane" "${extra[@]}"
    ;;
  generate)
    python3 -B "$source/flow.py" generate --collector "$lane" --training "$run/$lane/gbs/ffmpeg-training/extracted" \
        --release "$run/a/extracted" --capture "$run/$lane-capture/CAPTURE.json" --tool-config "$run/$lane/prepare.json" \
        --output "$run/orders-$lane"
    ;;
  link|validate)
    selection=${ORDERFILE_CANDIDATE:-n0}
    if [[ $lane == g ]]; then selection=g; fi
    mkdir -p "$run/lanes"
    evidence="$run/a/extracted/usr/share/ffmpeg-evidence"
    order=$(python3 -B "$source/flow.py" verify --root "$run/orders-$lane" --candidate "$selection")
    if [[ $action == link ]]; then
      "$source/../performance-sprint/build-layout.sh" "$run/lanes/$selection" "$evidence/link-inputs.tar" \
           "$order" "$evidence/libavcodec.so.62" "$(sha256sum "$evidence/link-inputs.tar"|cut -d' ' -f1)"
    else
      sysroot=${COMMON_SYSROOT:-$(realpath "$run/$lane"/gbs/ffmpeg-training/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.*)}
      mkdir -p "$run/verified"
      extra=()
      if [[ -n ${DUAL_DEV_CAPTURE:-} ]]; then extra+=(--dev "$DUAL_DEV_CAPTURE"); fi
      python3 -B "$source/verify.py" --lane "$run/lanes/$selection" --orders "$run/orders-$lane" \
        --baseline "$run/a/extracted" --media "$run/media" --sysroot "$sysroot" --output "$run/verified/$selection" \
        --candidate "$selection" "${extra[@]}"
    fi
    ;;
  *) exit 2 ;;
esac
