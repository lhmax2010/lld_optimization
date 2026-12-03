#!/usr/bin/env bash
# Reuse the Phase 3.2b-1R source build and trace capture scripts in fresh scratch.
set -euo pipefail
: "${TEMPORAL_BASELINE:?Retained Phase 3.2b-1 training directory required}"
: "${TEMPORAL_SDK:?Matched ARMv7l SDK required}"
: "${TEMPORAL_WORK:?New writable scratch required}"
: "${RELEASE_EVIDENCE:?Retained Release evidence directory required}"
: "${E1_BASELINE:?Retained original E1 r1-r3 required}"
here=$(cd "$(dirname "$0")" && pwd)
phase3="$here/../../research/phase3"
stage="$phase3/evidence/3.2b1r"
test -d "$TEMPORAL_WORK"
test -z "$(ls -A "$TEMPORAL_WORK")"
python3 -B "$here/preflight.py" --training "$TEMPORAL_BASELINE" --sdk "$TEMPORAL_SDK" \
  --retained "$RELEASE_EVIDENCE" --baseline "$E1_BASELINE" --out "$TEMPORAL_WORK/g0.json"
mkdir "$TEMPORAL_WORK/bin" "$TEMPORAL_WORK/collection"
cp -a --reflink=auto "$TEMPORAL_BASELINE/build" "$TEMPORAL_WORK/build"
cp "$phase3/evidence/3.2b1/bin/cc" "$TEMPORAL_WORK/bin/"
for asset in AUD_MW_E.264 SVA_BA1_B.264 AUD_MW_E.264.yuv SVA_BA1_B.264.yuv decode_poc; do
  cp "$TEMPORAL_BASELINE/collection/$asset" "$TEMPORAL_WORK/collection/"
done
timeout 600 /usr/bin/time -v -o "$TEMPORAL_WORK/training.resources" python3 -B "$stage/rebuild.py"
test "$(awk '/Maximum resident set size/ { print $NF }' "$TEMPORAL_WORK/training.resources")" -le 1048576
bash "$stage/collect.sh" > "$TEMPORAL_WORK/collect.stdout" 2> "$TEMPORAL_WORK/collect.stderr"
python3 -B "$stage/verify_trace.py" "$TEMPORAL_WORK" "$TEMPORAL_BASELINE" "$phase3/evidence/3.2b1"
printf 'Fresh Temporal collection verified: %s\n' "$TEMPORAL_WORK/profile-receipt.json"
