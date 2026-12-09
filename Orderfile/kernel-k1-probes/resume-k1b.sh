#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

package=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
base="${K1_PROBE_BASE:-$HOME/orderfile-kernel-k1}"
rpm=orderfile-k1-module-6.12.80-0.armv7l.rpm
roots=()
for root in "$base" "$base"/* "$base"/*/*; do
    if [[ ! -L "$root" && -f "$root/STATE.json" && -f "$root/k1-probe/publish/$rpm" && ! -e "$root/result" ]]; then
        roots+=("$root")
    fi
done
if (( ${#roots[@]} != 1 )); then
    printf 'Expected one unpublished K1-B archive under %s, found %s. Use --build-root for the exact original root.\n' \
        "$base" "${#roots[@]}" >&2
    exit 1
fi

exec "$package/build-module.sh" "$@" --build-root "${roots[0]}" --resume-artifacts-only \
    --sdk-host-sudo --host-archive-sudo
