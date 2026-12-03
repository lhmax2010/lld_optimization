#!/usr/bin/env bash
# Path bindings point to the retained experiment inputs and the approved Tizen runtime.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --public ]]; then
  python3 -B -m unittest -v test_workflow
  output=$(mktemp -d)
  sdk=()
  if [[ -n ${TEMPORAL_SDK:-} ]]; then sdk=(--sdk "$TEMPORAL_SDK"); fi
  for source in T C; do
    for generator in llvm-bp chromium; do
      artifact="$source-$generator"
      python3 -B workflow.py generate --backend "$generator" --trace "evidence/matrix/$source.json" \
        "${sdk[@]}" --out "$output/$artifact.order"
      cmp "evidence/matrix/$artifact.order" "$output/$artifact.order"
    done
  done
  printf 'Four frozen generator outputs reproduced: %s\n' "$output"
  exit
fi
: "${ALIGNED_TRAINING:?Phase 3.2b-1R training directory}"
: "${TEMPORAL_SDK:?Phase 3.2a ARM runtime SDK}"
: "${TIZEN_RECORDER:?Hash-locked Tizen recorder source}"
: "${RETAINED_EVIDENCE:?Retained Phase 3 release evidence}"
: "${E1_BASELINE:?Original E1 directory with all three runs}"
: "${HELD_OUT:?Directory with the original CABAC fixture}"
: "${DECODE_RELEASE:?Existing frozen ARM decoder oracle launcher}"
work=$(mktemp -d)
profile="$ALIGNED_TRAINING/collection/canonical.profdata"
expected=$(python3 -B -c 'import json; print(json.load(open("evidence/g0.json"))["temporal_index_sha256"])')
test "$(sha256sum "$profile" | cut -d' ' -f1)" = "$expected"
sysroot="$TEMPORAL_SDK/sysroot"
qemu-arm-static -cpu cortex-a15 -L "$sysroot" "$sysroot/usr/bin/llvm-profdata" show \
  --binary-ids --temporal-profile-traces "$profile" > "$work/llvm.trace"
cmp "$ALIGNED_TRAINING/collection/canonical.trace" "$work/llvm.trace"
python3 -B capture.py --training "$ALIGNED_TRAINING" --sdk "$TEMPORAL_SDK" --runtime "$TIZEN_RECORDER" --output "$work"
python3 -B workflow.py adapt-temporal --trace "$work/llvm.trace" \
  --scenes AUD_MW_E.264 SVA_BA1_B.264 --out "$work/temporal.json"
dso="$work/build/libavcodec/libavcodec.so.62"
digest=$(sha256sum "$dso" | cut -d' ' -f1)
recordings=()
for scene in AUD_MW_E.264 SVA_BA1_B.264; do
  for repeat in 1 2; do
    recordings+=(--recording "$scene:$repeat:0:$work/$scene.$repeat.orderdump")
  done
done
python3 -B workflow.py adapt-offsets --format tizen --elf "$dso" --elf-sha256 "$digest" \
  "${recordings[@]}" --out "$work/chromium.json"
python3 -B workflow.py matrix-inputs --temporal "$work/temporal.json" --chromium "$work/chromium.json" \
  --release "$E1_BASELINE/r1/result.elf" --out "$work/matrix"
for source in T C; do
  for generator in llvm-bp chromium; do
    python3 -B workflow.py generate --backend "$generator" --trace "$work/matrix/$source.json" \
      --sdk "$TEMPORAL_SDK" --out "$work/matrix/$source-$generator.order"
  done
done
python3 -B release.py --retained "$RETAINED_EVIDENCE" --baseline "$E1_BASELINE" --matrix "$work/matrix" \
  --work "$work/release" --training "$ALIGNED_TRAINING/collection" --held-out "$HELD_OUT" --harness "$DECODE_RELEASE"
python3 -B report.py --work "$work" --out "$work/report"
printf 'Retained output: %s\n' "$work"
