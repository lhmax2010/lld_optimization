#!/usr/bin/env bash
set -euo pipefail
umask 077
export LC_ALL=C GIT_NO_LAZY_FETCH=1 GIT_TERMINAL_PROMPT=0

expected_k1=62fce01892b842ee76c8f53b2c086e3e502061cb
identity_archive_sha=fbd5a64386d1600b20a0275684e45ffa4fc57c4f70b2fb0edf2507ce2055b237
kit=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
base=$HOME/orderfile-kernel-k1
repo=https://github.com/lhmax2010/lld_optimization.git
common_commit=
identity_archive=

usage() {
    cat <<'USAGE'
Usage: setup-k1-intranet.sh --common-commit SHA [--workspace DIR]
                            [--identity-archive ARCHIVE] [--repo URL]
Prepare a read-only K1 delivery and its Common dependency without running GBS.
An approved existing Common checkout or the exact approved internal identity
archive is required. The archive defaults to inputs/ under the workspace.
USAGE
}
fail() { printf '%s\n' "$*" >&2; exit 1; }

while (($#)); do
    case $1 in
        -h|--help) usage; exit 0 ;;
        --common-commit|--workspace|--identity-archive|--repo)
            (($# >= 2)) || fail "Missing value for $1"
            case $1 in
                --common-commit) common_commit=$2 ;;
                --workspace) base=$2 ;;
                --identity-archive) identity_archive=$2 ;;
                --repo) repo=$2 ;;
            esac
            shift 2 ;;
        *) fail "Unknown argument: $1" ;;
    esac
done
[[ $common_commit =~ ^[0-9a-f]{40}$ ]] || fail 'Supply the approved Common delivery commit'
[[ $(git -C "$kit" rev-parse HEAD) == "$common_commit" ]] || fail 'Wrong Common delivery commit'

verify_kit() {
    local path=$1
    git -C "$path" diff --no-ext-diff --exit-code --quiet HEAD -- . || fail 'Tracked delivery files changed'
    (cd "$path" && diff -u FILE_WHITELIST.txt <(find . -type f -printf '%P\n' | sort) &&
        sha256sum --check --strict --quiet SHA256SUMS)
}
verify_kit "$kit"
mkdir -p -- "$base"/{inputs,results,gbs-roots}
base=$(cd -- "$base" && pwd -P)
[[ $base =~ ^/[A-Za-z0-9_./+@-]+$ ]] || fail 'Workspace path is incompatible with GBS and Kbuild'
temp=$(mktemp -d -- "$base/.k1-setup.XXXXXXXX")
trap 'rm -rf -- "$temp"' EXIT

delivery=$base/delivery
if [[ -e $delivery || -L $delivery ]]; then
    [[ -d $delivery && ! -L $delivery ]] || fail 'Existing delivery path is not a directory'
    checkout=$delivery
else
    checkout=$temp/delivery
    git -c credential.helper= -c core.hooksPath=/dev/null clone --no-local --no-tags --single-branch \
        --branch delivery/kernel-k1-intranet -- "$repo" "$checkout"
    git -C "$checkout" config remote.origin.pushurl /dev/null
fi
[[ $(git -C "$checkout" rev-parse HEAD) == "$expected_k1" ]] || fail 'Wrong K1 delivery commit'
k1=$checkout/Orderfile/kernel-k1-intranet
verify_kit "$k1"

config=$base/handoff.json
common=$(python3 -B - "$config" <<'PY'
import json
from pathlib import Path
import sys
config=Path(sys.argv[1])
if config.is_symlink():
    raise SystemExit("handoff.json must be a local regular file")
value=json.loads(config.read_text())["common_checkout"] if config.exists() else "inputs/common-git"
print((config.parent / value).resolve())
PY
)
staged_common=$common
if [[ ! -e $common && ! -L $common ]]; then
    [[ $common == "$base/inputs/common-git" ]] || fail 'Existing configuration points to a missing custom Common checkout'
    identity_archive=${identity_archive:-$base/inputs/kernel-k1-common-dependency-internal.tar.gz}
    [[ -f $identity_archive ]] || fail 'Approved Common identity archive or original checkout is required'
    printf '%s  %s\n' "$identity_archive_sha" "$identity_archive" | sha256sum --check --strict --quiet
    mkdir -- "$temp/proof"
    tar --extract --gzip --file "$identity_archive" --directory "$temp/proof"
    staged_common=$temp/common-git
    "$temp/proof/kernel-k1-common-dependency/materialize.sh" "$staged_common"
fi
PYTHONPATH="$k1/tools" python3 -B - "$staged_common" "$kit" <<'PY'
import hashlib
from pathlib import Path
import subprocess
import sys
from handoff import PINS, confirm_git
from kernel_adapter import attach

common, published = map(Path, sys.argv[1:])
commit = PINS["common_commit"]
confirm_git(common, commit, PINS["common_files"])
for name, digest in PINS["common_files"].items():
    committed = subprocess.check_output(["git", "-C", common, "show", f"{commit}:{name}"])
    if (hashlib.sha256(committed).hexdigest() != digest or
            (published / name).read_bytes() != committed):
        raise SystemExit(f"Common published bytes or original Git identity differ: {name}")
attach(common)
from elf import ELF
from layout import parse_map
from provenance import need
if not all(map(callable, [ELF, parse_map, need])):
    raise SystemExit("Common dependency imports failed")
PY
python3 -B "$k1/tests/offline.py"
if [[ $staged_common != "$common" ]]; then
    mv -T --no-clobber -- "$staged_common" "$common"
    [[ ! -d $staged_common ]] || fail 'Common destination appeared during setup'
fi
if [[ $checkout != "$delivery" ]]; then
    mv -T --no-clobber -- "$checkout" "$delivery"
    [[ ! -d $checkout ]] || fail 'K1 destination appeared during setup'
fi
if [[ ! -e $config ]]; then
    # Link into the destination only after a complete configuration is available.
    cp -- "$delivery/Orderfile/kernel-k1-intranet/pins/handoff.example.json" "$temp/handoff.json"
    chmod 600 "$temp/handoff.json"
    ln -- "$temp/handoff.json" "$config"
fi
printf 'K1: %s\nCommon: %s\nConfig: %s\n' "$delivery/Orderfile/kernel-k1-intranet" "$common" "$config"
