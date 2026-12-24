#!/usr/bin/env bash
set -euo pipefail

mode=$1
scratch=$(realpath "$2")
attempt="$scratch/armv7l"
repos="$scratch/repositories"
gbspath="$attempt/GBS-ROOT"
package=enlightenment-0.20.0-tz11_5.1.1
if [[ $mode == prepare ]]; then
    precedent=$(realpath "$3")
    mkdir -p "$attempt"/{evidence,root-home,run,tmp,var-tmp,work,logs,source-repo}
    cp -a "$precedent/scripts" "$attempt/scripts"
    cp -p "$precedent/container-marker" "$attempt/container-marker"
    for role in base unified; do test -f "$repos/$role/repodata/repomd.xml"; done
    for rpm in "$repos"/{base,unified}/qemu-linux-user-{x86_64-cross,cross}-*.armv7l.rpm; do
        if [[ -f $rpm ]]; then
            rpm -qp --scripts "$rpm" > "$attempt/evidence/qemu-cross-package-scripts.txt"
            break
        fi
    done
    grep -q "^setbinfmt 'arm' " "$attempt/evidence/qemu-cross-package-scripts.txt"
    cat > "$attempt/gbs-matched.conf" <<CONF
[general]
profile = profile.tizen_unified_standard
buildroot = $gbspath
tmpdir = $attempt/var-tmp
[profile.tizen_unified_standard]
repos = repo.base, repo.unified
[repo.base]
url = $repos/base
[repo.unified]
url = $repos/unified
CONF
    cp -a "$scratch/source" "$attempt/source-repo/packaging"
    git -C "$attempt/source-repo" init -q
    git -C "$attempt/source-repo" add -- packaging
    git -C "$attempt/source-repo" -c user.name='E-1b source import' -c user.email='e1b@example.invalid' \
        -c commit.gpgsign=false commit -qm 'Import exact E-1 source RPM'
    stage="$gbspath/local/sources/tizen_unified_standard/$package"
    mkdir -p "$stage"
    cp -a "$attempt/source-repo/packaging/." "$stage/"
    /usr/lib/build/createrepomddeps "$repos/base/" "$repos/unified/" > "$attempt/repositories.deps"
    /usr/lib/build/expanddeps --dist "$scratch/project.conf" --archpath armv7l \
        --depfile "$attempt/repositories.deps" "$stage/enlightenment.spec" \
        > "$attempt/solve.txt" 2> "$attempt/solve.stderr"
    python3 -B - "$attempt/solve.txt" "$scratch/mixed-armv7l.stdout" <<'PY'
from collections import Counter
from pathlib import Path
import sys

def rpms(path):
    return Counter(Path(line.split(' ', 1)[1]).name
                   for line in Path(path).read_text().splitlines() if line.endswith('.rpm'))

frozen, full = map(rpms, sys.argv[1:])
if frozen != full:
    print('Frozen closure only:', sorted((frozen - full).elements()))
    print('Full repositories only:', sorted((full - frozen).elements()))
    raise SystemExit('frozen resolution differs from the full published repositories')
print(f'PASS: frozen resolution matches all {sum(full.values())} published-metadata selections')
PY
elif [[ $mode == run ]]; then
    test -s "$attempt/solve.txt"
    printf '%s\n' 'E-1b armv7l isolated GBS. Enter the sudo password in this terminal if prompted.'
    rc=0
    sudo -p '[E-1b isolated GBS] Password for %p: ' /usr/bin/python3 "$attempt/scripts/isolate-root.py" \
      --experiment-gbs -c "$attempt/gbs-matched.conf" build -A armv7l -P tizen_unified_standard \
      -B "$gbspath" --skip-conf-repos -R "$repos/base" -R "$repos/unified" -D "$scratch/project.conf" \
      --threads=1 --style tar --overwrite "$attempt/source-repo" \
      2>&1 | tee "$attempt/logs/build.log" || rc=${PIPESTATUS[0]}
    printf '%s\n' "$rc" > "$attempt/logs/exit-code.txt"
    printf 'GBS exit code: %s\n' "$rc"
    exit "$rc"
else
    exit 2
fi
