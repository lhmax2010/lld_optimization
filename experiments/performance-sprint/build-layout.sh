#!/usr/bin/env bash
set -euo pipefail
test "$#" = 5
: "${GBS_CONF:?Set the approved GBS configuration}"
spec=$(realpath "$(dirname "$0")/orderfile-layout.spec")
lane=$(realpath -m "$1")
closure=$(realpath -e "$2")
ordering=$(realpath -e "$3")
baseline=$(realpath -e "$4")
expected_closure=$5
conf=$(realpath -e "$GBS_CONF")
mkdir "$lane"
profile=$(python3 - "$conf" <<'PY'
import configparser
import re
import sys
config = configparser.ConfigParser(interpolation=None)
with open(sys.argv[1]) as fd:
    config.read_file(fd)
value = config["general"]["profile"].removeprefix("profile.")
if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
    raise SystemExit("Invalid GBS profile")
print(value)
PY
)
test "$expected_closure" = "$(sha256sum "$closure" | cut -d' ' -f1)"
root="$lane/GBS-ROOT"
source="$lane/source"
nvr=orderfile-layout-0.1.0-1
exported="$root/local/sources/$profile/$nvr"
mkdir -p "$source/packaging" "$exported" "$root/local/cache"
cp "$spec" "$source/packaging/"
cp "$closure" "$source/packaging/release-inputs.tar"
cp "$ordering" "$source/packaging/startup.order"
printf '%s  libavcodec.so.62\n' "$(sha256sum "$baseline" | cut -d' ' -f1)" >"$source/packaging/BASELINE_ELF.sha256"
(cd "$source/packaging" && sha256sum release-inputs.tar startup.order BASELINE_ELF.sha256 >INPUTS.sha256)
cp "$source"/packaging/* "$exported/"
git -C "$source" init -q
git -C "$source" add packaging
git -C "$source" -c user.name='Orderfile Build' -c user.email='build@localhost' commit -qm 'Stage sealed experimental link inputs'
if [[ -n ${GBS_REFERENCE_CACHE:-} ]]; then
  cache=$(realpath -e "$GBS_REFERENCE_CACHE")
  (cd "$cache" && sha256sum -c --quiet SHA256SUMS)
  while IFS= read -r -d '' path; do
    rpm -K --nosignature "$path" >/dev/null
    install -D -m644 "$path" "$root/local/cache/${path#"$cache"/}"
  done < <(find "$cache" -maxdepth 2 -type f -name '*.rpm' -print0)
fi
args=(gbs -c "$conf" build -A armv7l --include-all -B "$root" --style tar --disable-debuginfo --threads 1)
printf '%q ' "${args[@]}" >"$lane/command.sh"
printf '\n' >>"$lane/command.sh"
(cd "$source" && "${args[@]}") 2>&1 | tee "$lane/build.log"
mkdir "$lane/rpms"
for flavor in '' -baseline -candidate; do
  rpm="$root/local/repos/$profile/armv7l/RPMS/orderfile-layout$flavor-0.1.0-1.armv7l.rpm"
  cp "$rpm" "$lane/rpms/"
done
(cd "$lane/rpms" && sha256sum ./*.rpm >SHA256SUMS)
