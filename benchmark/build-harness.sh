#!/usr/bin/env bash
set -euo pipefail
: "${GBS_CONF:?Set GBS_CONF to the approved Tizen GBS config}"
test "$#" = 1
base=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
conf=$(realpath -e "$GBS_CONF")
work=$(realpath -m "$1")
reuse=()
if [[ -d $work ]]; then
  test "${GBS_REUSE_INITIALIZED:-0}" = 1
  test ! -e "$work/RPM.sha256"
  test "$(sha256sum "$conf" | cut -d' ' -f1)" = "$(cut -d' ' -f1 "$work/GBS_CONFIG.sha256")"
  mv "$work/build.log" "$work/build-failed-$(date -u +%s).log"
  reuse=(--noinit --overwrite)
else
  mkdir "$work"
fi
sha256sum "$conf" > "$work/GBS_CONFIG.sha256"
profile=$(python3 - "$conf" <<'PY'
import configparser
import re
import sys
config = configparser.ConfigParser(interpolation=None)
with open(sys.argv[1]) as stream:
    config.read_file(stream)
name = config["general"]["profile"].removeprefix("profile.")
if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
    raise SystemExit("GBS profile is not a portable directory name")
print(name)
PY
)
nvr=orderfile-bench-0.1.0-1
build_root="$work/GBS-ROOT"
source="$work/source"
export_tree="$build_root/local/sources/$profile/$nvr"
mkdir -p "$export_tree" "$source/packaging" "$work/orderfile-bench-0.1.0"
cp "$base/packages/orderfile-bench/measure.c" "$work/orderfile-bench-0.1.0/"
cp "$base/packages/orderfile-bench/frame-clock.c" "$work/orderfile-bench-0.1.0/"
cp "$base/packages/orderfile-bench/packaging/orderfile-bench.spec" "$source/packaging/"
tar -C "$work" -czf "$source/packaging/orderfile-bench-0.1.0.tar.gz" orderfile-bench-0.1.0
cp "$source"/packaging/* "$export_tree/"
if [[ -n ${GBS_REFERENCE_CACHE:-} && ${#reuse[@]} == 0 ]]; then
  cache=$(realpath -e "$GBS_REFERENCE_CACHE")
  (cd "$cache" && sha256sum -c --quiet SHA256SUMS)
  mkdir -p "$build_root/local/cache"
  while IFS= read -r -d '' path; do
    rpm -K --nosignature "$path" >/dev/null
    install -D -m644 "$path" "$build_root/local/cache/${path#"$cache"/}"
  done < <(find "$cache" -maxdepth 2 -type f -name '*.rpm' -print0)
fi
git -C "$source" init -q
git -C "$source" add packaging
git -C "$source" -c user.name='Orderfile Build' -c user.email='build@localhost' commit -qm 'Stage benchmark harness'
args=(gbs -c "$conf" build -A armv7l --include-all -B "$build_root"
      --style tar --disable-debuginfo --threads 1)
args+=("${reuse[@]}")
printf '%q ' "${args[@]}" > "$work/command.sh"
printf '\n' >> "$work/command.sh"
(cd "$source" && "${args[@]}") 2>&1 | tee "$work/build.log"
rpm="$build_root/local/repos/$profile/armv7l/RPMS/$nvr.armv7l.rpm"
cp "$rpm" "$work/"
sha256sum "$work/$nvr.armv7l.rpm" > "$work/RPM.sha256"
