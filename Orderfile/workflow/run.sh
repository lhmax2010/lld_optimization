#!/usr/bin/env bash
# The active FFmpeg LLVM-only experiment.
set -euo pipefail
if [[ $# != 1 || ${1:-} == --help ]]; then
  printf '%s\n' 'Usage: bash run.sh /path/to/inputs.env' 'See README.md for the retained Phase 3 inputs.'
  [[ ${1:-} == --help ]] && exit 0
  exit 2
fi
inputs=$(realpath -- "$1")
cd "$(dirname "$0")"
# shellcheck disable=SC1090
source "$inputs"
: "${TEMPORAL_BASELINE:?Set the retained Phase 3.2b-1 training source/build directory}"
: "${TEMPORAL_SDK:?Set the retained ARMv7l LLVM/Compiler-RT SDK}"
: "${RELEASE_EVIDENCE:?Set the original Phase 3 evidence directory}"
: "${E1_BASELINE:?Set the original E1 directory with r1-r3}"
: "${HELD_OUT_COLLECTION:?Set the directory containing the independent CABAC fixture}"
: "${DECODE_RELEASE:?Set the original ARM Release oracle launcher}"
TEMPORAL_WORK=$(mktemp -d)
export TEMPORAL_WORK TEMPORAL_BASELINE TEMPORAL_SDK RELEASE_EVIDENCE E1_BASELINE
printf 'Run directory: %s\n' "$TEMPORAL_WORK"
bash llvm/train.sh
python3 -B llvm/release.py --retained "$RELEASE_EVIDENCE" --baseline "$E1_BASELINE" --work "$TEMPORAL_WORK" \
  --training "$TEMPORAL_WORK/collection" --held-out "$HELD_OUT_COLLECTION" --harness "$DECODE_RELEASE"
python3 -B llvm/report.py --work "$TEMPORAL_WORK" --out "$TEMPORAL_WORK"
printf 'Generated Orderfile and TSV: %s/{ffmpeg.order,LLVM_ORDERFILE_COMPARISON.tsv}\n' "$TEMPORAL_WORK"
