#!/usr/bin/env bash
set -euo pipefail
umask 077
work=$(realpath -m "$1")
local=$(realpath -m "$2")
tools=$(realpath "$3")
out=$(realpath -m "$4")
src=$(cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$work/images" "$local" "$out"
snapshot=tizen-unified-toolchain_20261214.135307
profile=tizen-headed-armv7l
stem="${snapshot}_${profile}"
base="https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/$snapshot/images/standard/$profile"
for name in SHA256SUMS "$stem.packages" "$stem.files" "$stem.ks" "$stem.tar.gz"; do
    if [[ ! -f $work/images/$name ]]; then
        curl --fail --silent --show-error --max-time 900 "$base/$name" -o "$work/images/$name.part"
        mv -- "$work/images/$name.part" "$work/images/$name"
    fi
done
(cd "$work/images" && sha256sum --check --ignore-missing SHA256SUMS)
args=(--work "$work" --local "$local" --image-tools "$tools")
python3 -B "$src/k1-inputs.py" metadata "${args[@]}"
python3 -B "$src/k1-elf.py" "${args[@]}"
python3 -B "$src/k1-overlays.py" --work "$work" --local "$local"
python3 -B "$src/k1-inputs.py" logs "${args[@]}"
python3 -B "$src/k1-census.py" "${args[@]}" --output "$out"
python3 -B "$src/k1-shortlist.py" "$out/k1-packages.csv" "$out/k1-top10.csv"
