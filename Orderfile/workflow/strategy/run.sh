#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 3 && $# != 4 ]]; then
  printf '%s\n' 'Usage: bash run.sh auto INPUTS.env NEW_OUTPUT_DIR [balanced|startup|distance]' >&2
  exit 2
fi
[[ $1 == auto ]]
config=$(realpath -- "$2")
scope=$(dirname -- "$(realpath -- "$0")")
out=$(realpath -m -- "$3")
objective=balanced
if [[ $# == 4 ]]; then objective=$4; fi
# shellcheck disable=SC1090
source "$config"
exec python3 -B "$scope/compare.py" --v01 "$WORKFLOW_V01" --sdk "$TEMPORAL_SDK" \
  --retained "$RELEASE_EVIDENCE" --e1 "$E1_BASELINE" --h1 "$H1_BASELINE" \
  --held-out "$HELD_OUT_COLLECTION" --harness "$DECODE_RELEASE" --out "$out" --objective "$objective"
