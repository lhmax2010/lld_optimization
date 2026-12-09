#!/usr/bin/env bash
# Exact-SRPM RPi4 6.12.80 Kernel GBS build. Run baseline, dce, size separately.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
variant=${1:-}
case "$variant" in baseline|dce|size) ;; *) echo 'usage: build_on_machine.sh baseline|dce|size' >&2; exit 2;; esac
: "${SRPM:?Set SRPM to the official 6.12.80 source RPM path}"
: "${GBS_CONF:?Set GBS_CONF to the matched Dec 3 GBS config path}"
work=${WORK:-"$here/local_runs"}
jobs=${JOBS:-2}
[[ "$jobs" =~ ^[1-9][0-9]*$ ]] || { echo 'JOBS must be positive integer' >&2; exit 2; }
mkdir -p "$work" "$work/tmp" "$work/import"
work=$(cd -- "$work" && pwd)
srpm=$(realpath -- "$SRPM")
conf=$(realpath -- "$GBS_CONF")
expected_srpm=b67cdcac268025c6578ed59a679e204536d05c4a361d89aabc2925e3dacdb7e9
[[ $(sha256sum "$srpm" | cut -d' ' -f1) == "$expected_srpm" ]] || { echo 'BLOCKED: SRPM hash mismatch' >&2; exit 3; }
rg -q '20261203\.022926' "$conf" && rg -q '20261203\.094314' "$conf" || {
  echo 'BLOCKED: GBS config does not show both matched snapshots' >&2; exit 3;
}
command -v bwrap >/dev/null && command -v gbs >/dev/null || {
  echo 'BLOCKED: bwrap and gbs are required' >&2; exit 3;
}
if [[ ! -f "$work/source-repo.path" ]]; then
  # Constrain gbp's hardcoded /var/tmp scratch to this experiment directory.
  (cd "$work/import" && \
    bwrap --unshare-user --uid 0 --gid 0 --unshare-net --ro-bind / / \
      --bind "$work" "$work" --bind "$work/tmp" /tmp \
      --bind "$work/tmp" /var/tmp --dev /dev --proc /proc \
      --chdir "$work/import" \
      /usr/bin/env GIT_AUTHOR_NAME='Kernel Experiment' \
        GIT_AUTHOR_EMAIL='kernel@example.invalid' \
        GIT_COMMITTER_NAME='Kernel Experiment' \
        GIT_COMMITTER_EMAIL='kernel@example.invalid' \
        gbs import --no-pristine-tar "$srpm" \
    > "$work/import.log" 2>&1)
  shopt -s nullglob
  specs=("$work"/import/*/packaging/linux-rpi.spec)
  ((${#specs[@]} == 1)) || { echo 'BLOCKED: imported source repo ambiguous' >&2; exit 3; }
  source_repo=$(dirname -- "$(dirname -- "${specs[0]}")")
  echo "$source_repo" > "$work/source-repo.path"
fi
source_repo=$(cat "$work/source-repo.path")
[[ "$source_repo" == "$work"/import/* && -d "$source_repo/.git" ]] || {
  echo 'BLOCKED: source repo outside isolated import' >&2; exit 3;
}
original_spec="$source_repo/packaging/linux-rpi.spec"
expected_spec=bc39a41bdf0def353a4d5ba2ffcb6eb6eb3200b4c665db2638bd26c0a7925812
[[ $(sha256sum "$original_spec" | cut -d' ' -f1) == "$expected_spec" ]] || {
  echo 'BLOCKED: imported spec hash mismatch' >&2; exit 3;
}
mkdir -p "$work/generated-specs"
python3 "$here/prepare.py" "$original_spec" "$work/generated-specs" > "$work/prepare.log"
if [[ "$variant" == baseline ]]; then
  build_repo="$source_repo"
else
  build_repo="$work/repo-$variant"
  if [[ ! -d "$build_repo/.git" ]]; then
    git clone --quiet --shared "$source_repo" "$build_repo"
    cp "$work/generated-specs/$variant.spec" "$build_repo/packaging/linux-rpi.spec"
    git -C "$build_repo" add packaging/linux-rpi.spec
    git -C "$build_repo" -c user.name='Kernel Experiment' \
      -c user.email='kernel@example.invalid' commit -qm "Candidate: $variant only"
  fi
fi
output="$work/result-$variant"
[[ ! -e "$output/finished" ]] || { echo "Already built: $output"; exit 0; }
mkdir -p "$output"
export TMPDIR="$work/tmp"
echo "source=$(git -C "$build_repo" rev-parse HEAD)" > "$output/identity.txt"
echo "spec=$(sha256sum "$build_repo/packaging/linux-rpi.spec" | cut -d' ' -f1)" >> "$output/identity.txt"
echo "jobs=$jobs" >> "$output/identity.txt"
set -o pipefail
/usr/bin/time -v -o "$output/resources.txt" \
  gbs -c "$conf" build -A armv7l -P tizen_unified_standard \
    -B "$work/GBS-ROOT" --spec linux-rpi.spec --threads=1 \
    --define "_smp_mflags -j$jobs" --fail-fast --overwrite "$build_repo" \
    > "$output/build.log" 2>&1
rpm_dir="$work/GBS-ROOT/local/repos/tizen_unified_standard/armv7l/RPMS"
[[ -d "$rpm_dir" ]] || { echo 'FAIL: no RPM output directory' >&2; exit 4; }
[[ ! -e "$output/RPMS" ]] || { echo 'BLOCKED: existing saved RPM directory' >&2; exit 4; }
cp -a "$rpm_dir" "$output/RPMS"
(cd "$output/RPMS" && sha256sum -- *.rpm > "$output/rpm-sha256.txt")
touch "$output/finished"
echo "PASS: $variant build; artifacts in $output"
