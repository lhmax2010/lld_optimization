#!/usr/bin/env bash
# Compatibility entry point for the active LLVM-only workflow.
set -euo pipefail
exec bash "$(dirname "$0")/run.sh" "$@"
