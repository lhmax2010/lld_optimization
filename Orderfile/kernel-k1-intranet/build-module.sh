#!/usr/bin/env bash
set -euo pipefail
base=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
entry=$(basename -- "${BASH_SOURCE[0]}" .sh)
exec python3 -B "$base/tools/handoff.py" "$entry" "$@"
