#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
if (( $# < 3 || $# > 4 )); then
  printf 'Usage: %s {orderfile-demo|ffmpeg} {training|baseline|llvm-bp|google} WORK [RELEASE_ORDER]\n' "$0" >&2
  exit 2
fi
package=$1
mode=$2
work=$(realpath -m "$3")
: "${GBS_CONF:?Set GBS_CONF to an approved Tizen GBS configuration file}"
GBS_CONF=$(realpath -e "$GBS_CONF")
case "$package" in orderfile-demo|ffmpeg) ;; *) exit 2 ;; esac
case "$mode" in
  training|baseline) test "$#" = 3 ;;
  llvm-bp|google) test "$#" = 4 && test -s "$4" ;;
  *) exit 2 ;;
esac
mkdir -p "$work"
lane="$work/$package-$mode"
reuse=()
if [[ -e $lane ]]; then
  test "${GBS_REUSE_INITIALIZED:-0}" = 1
  test ! -s "$lane/rpms.txt"
  test "$(cut -d' ' -f1 "$lane/config.sha256")" = "$(sha256sum "$GBS_CONF" | cut -d' ' -f1)"
  cp "$lane/build.log" "$lane/build-before-retry-$(date -u +%s).log"
  reuse=(--noinit)
else
  mkdir "$lane"
fi
stage="$lane/source"
mkdir -p "$stage/packaging"
cp "$root/packages/$package/packaging/$package.spec" "$stage/packaging/"
if [[ $package == orderfile-demo ]]; then
  mkdir -p "$lane/orderfile-demo-0.1.0"
  cp -r "$root/packages/$package/src" "$lane/orderfile-demo-0.1.0/"
  tar -C "$lane" -czf "$stage/packaging/orderfile-demo-0.1.0.tar.gz" orderfile-demo-0.1.0
else
  : "${FFMPEG_SOURCE_TAR:?Set FFMPEG_SOURCE_TAR to the verified FFmpeg 8.0.1 source tarball}"
  printf '%s  %s\n' 05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41 "$FFMPEG_SOURCE_TAR" | sha256sum -c
  cp "$FFMPEG_SOURCE_TAR" "$stage/packaging/ffmpeg-8.0.1.tar.xz"
  if [[ ${GBS_OF_PHASE:-0} == 1 ]]; then
    test "$mode" = training
    cp "$root/packages/ffmpeg/packaging/startup-phase.patch" "$stage/packaging/"
    if [[ ${GBS_OF_ENTRY:-0} == 1 ]]; then
      cp "$root/packages/ffmpeg/packaging/entry-recorder.c" "$stage/packaging/"
    fi
  fi
fi
if [[ $mode == llvm-bp || $mode == google ]]; then
  cp "$4" "$stage/packaging/release.order"
else
  touch "$stage/packaging/release.order"
fi
git -C "$stage" init -q
git -C "$stage" add packaging
git -C "$stage" diff --cached --quiet || git -C "$stage" -c user.name='Orderfile Build' -c user.email='build@localhost' commit -qm 'Stage package sources'
# GBS tar mode takes an already exported package tree under local/sources.
profile=$(python3 - "$GBS_CONF" <<'PYCONF'
import configparser
import re
import sys

config = configparser.ConfigParser(interpolation=None)
with open(sys.argv[1]) as stream:
    config.read_file(stream)
profile = config["general"]["profile"].removeprefix("profile.")
if not re.fullmatch(r"[A-Za-z0-9_-]+", profile):
    raise ValueError("GBS profile name must be a portable directory name")
print(profile)
PYCONF
)
package_nvr=$(rpmspec --target armv7l -q --srpm --qf '%{NAME}-%{VERSION}-%{RELEASE}' "$stage/packaging/$package.spec")
test -n "$package_nvr"
build_root="$lane/GBS-ROOT"
if [[ ${GBS_REUSE_BASELINE_ROOT:-0} = 1 && ( $mode == llvm-bp || $mode == google ) ]]; then
  baseline="$work/$package-baseline"
  build_root="$baseline/GBS-ROOT"
  test -s "$baseline/rpms.txt"
  exec 9>"$baseline/.candidate-build.lock"
  flock 9
  mkdir -p "$baseline/isolated-rpms"
  while IFS= read -r rpm_file; do
    copy="$baseline/isolated-rpms/$(basename "$rpm_file")"
    if [[ $rpm_file != "$copy" ]]; then
      test ! -e "$copy"
      cp "$rpm_file" "$copy"
    fi
    printf '%s\n' "$copy"
  done < "$baseline/rpms.txt" > "$baseline/rpms.txt.part"
  mv "$baseline/rpms.txt.part" "$baseline/rpms.txt"
  reuse=(--noinit --overwrite --nocumulate)
fi
exported="$build_root/local/sources/$profile/$package_nvr"
mkdir -p "$exported"
cp -a "$stage/packaging/." "$exported/"
if [[ -n ${GBS_REFERENCE_CACHE:-} && ${#reuse[@]} = 0 ]]; then
  cache=$(realpath -e "$GBS_REFERENCE_CACHE")
  # Reuse downloaded RPMs from this delivery's pinned repositories only.
  test -s "$cache/SHA256SUMS"
  (cd "$cache" && sha256sum -c --quiet SHA256SUMS)
  mkdir -p "$lane/GBS-ROOT/local/cache"
  while IFS= read -r path; do
    rpm -K --nosignature "$cache/$path" >/dev/null
    install -D -m644 "$cache/$path" "$lane/GBS-ROOT/local/cache/$path"
  done < <(find "$cache" -maxdepth 2 -name '*.rpm' -type f -printf '%P\n' | sort)
fi
sha256sum "$GBS_CONF" > "$lane/config.sha256"
gbs --version > "$lane/gbs-version.txt"
args=(gbs -c "$GBS_CONF" build -A armv7l --include-all -B "$build_root"
      --style tar --define "of_mode $mode" --disable-debuginfo --threads 1 "${reuse[@]}")
if [[ ${GBS_OF_H264:-0} == 1 ]]; then
  test "$package" = ffmpeg
  args+=(--define 'of_h264 1')
fi
if [[ ${GBS_OF_PHASE:-0} == 1 ]]; then
  args+=(--define 'of_phase 1')
fi
if [[ ${GBS_OF_ENTRY:-0} == 1 ]]; then
  test "$package" = ffmpeg && test "$mode" = training && test "${GBS_OF_PHASE:-0}" = 1
  args+=(--define 'of_entry 1')
fi
printf '%q ' "${args[@]}" > "$lane/command.sh"
printf '\n' >> "$lane/command.sh"
(cd "$stage" && "${args[@]}") 2>&1 | tee "$lane/build.log"
output="$build_root/local/repos/$profile/armv7l/RPMS"
mkdir "$lane/artifact-rpms"
for name in "$package" "$package-evidence"; do
  arch_rpm="$output/$name-${package_nvr#"$package-"}".armv7l.rpm
  test -f "$arch_rpm"
  cp "$arch_rpm" "$lane/artifact-rpms/"
done
find "$lane/artifact-rpms" -maxdepth 1 -name '*.armv7l.rpm' -type f -print | sort > "$lane/rpms.txt"
test -s "$lane/rpms.txt"
cat "$lane/rpms.txt"
