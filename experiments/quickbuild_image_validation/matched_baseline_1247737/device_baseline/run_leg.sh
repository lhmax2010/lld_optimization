#!/usr/bin/env bash
# One read-only memory leg on an already booted image and already READY process.
set -euo pipefail
if [[ $# != 8 ]]; then
  echo "usage: $0 VARIANT SCENARIO BUILD_ID PID EXACT_ELF_PATH REPEATS OUTPUT_DIR idle|business" >&2
  exit 2
fi
variant=$1
scenario=$2
build_id=$3
pid=$4
elf=$5
repeats=$6
out=$7
mode=$8
if [[ "$mode" != idle && "$mode" != business ]]; then
  echo "mode must be idle or business" >&2
  exit 2
fi
business_arg=()
if [[ "$mode" == business ]]; then business_arg=(--business); fi
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
workspace=$(cd -- "$script_dir/../../../.." && pwd)
resolved_out=$(realpath -m -- "$out")
if [[ "$resolved_out" != "$workspace"/* ]]; then
  echo "output must remain inside workspace: $out" >&2
  exit 2
fi
if [[ -e "$out" ]]; then
  echo "output directory already exists: $out" >&2
  exit 2
fi
mkdir -p -- "$out"
on_exit() {
  rc=$?
  trap - EXIT
  if [[ -f "$out/identity-before.json" ]]; then
    python3 "$script_dir/check_identity.py" --out "$out/identity-after.json" \
      --compare "$out/identity-before.json" || rc=1
  fi
  exit "$rc"
}
trap on_exit EXIT
python3 "$script_dir/check_identity.py" --out "$out/identity-before.json"
python3 "$script_dir/measure.py" \
  --pid "$pid" --elf "$elf" --variant "$variant" --scenario "$scenario" \
  --expected-build-id "$build_id" --repeat "$repeats" --interval 3 \
  --mode full --debug-root "${business_arg[@]}" --output "$out/capture"
python3 "$script_dir/summarize.py" "$out/capture" --out "$out/summary"
