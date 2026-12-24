#!/usr/bin/env bash
set -euo pipefail
umask 077
scratch=$(realpath "$1")
script=$(cd -- "$(dirname "$0")" && pwd)/w1-stream.py
source_url=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["url"])' "$scratch/source-rpm.json")
expected=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["sha256"])' "$scratch/source-rpm.json")
case "$source_url" in
    https://download.tizen.org/*/source/chromium-efl-1.1.144-1.src.rpm) ;;
    *) printf 'Unexpected SRPM URL\n' >&2; exit 2 ;;
esac
stream_dir=$(mktemp -d "$scratch/stream.XXXXXXXX")
pipe=$stream_dir/digest.fifo
mkfifo "$pipe"
trap 'rm -- "$pipe"; rmdir -- "$stream_dir"' EXIT
sha256sum < "$pipe" > "$scratch/srpm.sha256" &
digest=$!
curl --fail --silent --show-error --max-time 10800 "$source_url" |
    tee "$pipe" |
    rpm2archive -n - |
    python3 -B "$script" "$scratch/source"
wait "$digest"
test "$(cut -d' ' -f1 "$scratch/srpm.sha256")" = "$expected"
