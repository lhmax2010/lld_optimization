#!/usr/bin/env bash
set -euo pipefail
task_dir=$(cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$task_dir/../lib/runner.py" "$task_dir" candidate "${1:?pass reviewed Candidate name}"
