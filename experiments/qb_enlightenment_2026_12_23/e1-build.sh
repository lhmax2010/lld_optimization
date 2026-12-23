#!/usr/bin/env bash
set -euo pipefail

mode=$1
scratch=$(realpath "$2")
attempt="$scratch/b"
repos="$scratch/repositories"
gbspath="$attempt/GBS-ROOT"
if [[ $mode == prepare ]]; then
    precedent=$(realpath "$3")
    mkdir "$attempt"
    mkdir -p "$attempt"/{evidence,root-home,run,tmp,var-tmp,work,logs,source-repo/packaging}
    cp -a "$precedent/scripts" "$attempt/scripts"
    cp -p "$precedent/container-marker" "$attempt/container-marker"
    for role in base unified; do test -f "$repos/$role/repodata/repomd.xml"; done
    qemu_rpm=("$repos"/{base,unified}/qemu-linux-user-{x86_64-cross,cross}-*.armv7l.rpm)
    for p in "${qemu_rpm[@]}"; do
        if [[ -f $p ]]; then
            rpm -qp --scripts "$p" > "$attempt/evidence/qemu-cross-package-scripts.txt"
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
    package=enlightenment-0.20.0-tz11_5.1.1
    rpm2cpio "$scratch/$package.src.rpm" |
        (cd "$attempt/source-repo/packaging" && cpio --extract --make-directories --quiet --no-absolute-filenames)
    git -C "$attempt/source-repo" init -q
    git -C "$attempt/source-repo" add -- packaging
    git -C "$attempt/source-repo" -c user.name='E-1 source import' -c user.email='e1@example.invalid' \
        -c commit.gpgsign=false commit -qm 'Import exact B snapshot source RPM'
    stage="$gbspath/local/sources/tizen_unified_standard/$package"
    mkdir -p "$stage"
    cp -a "$attempt/source-repo/packaging/." "$stage/"
    /usr/lib/build/createrepomddeps "$repos/base/" "$repos/unified/" > "$attempt/repositories.deps"
    /usr/lib/build/expanddeps --dist "$repos/project.conf" --archpath armv7l \
        --depfile "$attempt/repositories.deps" "$stage/enlightenment.spec" > "$attempt/solve.txt" 2> "$attempt/solve.stderr"
    python3 -B - "$attempt/solve.txt" "$scratch/public/b-unified-log.txt" <<'PY'
from collections import Counter
from pathlib import Path
import re,sys
solve,pub = (Path(x).read_text(errors='replace') for x in sys.argv[1:])
picked=Counter(Path(x.split(' ',1)[1]).name.rsplit('.',2)[0] for x in solve.splitlines() if x.endswith('.rpm'))
published={int(i):name for i,name in re.findall(
    r'\[\s*(\d+)/265\]\s+(?:keeping|cumulate|installing)\s+(\S+)',pub)}
if len(published)!=265 or picked!=Counter(published.values()):
    print('Missing NEVR:',sorted((Counter(published.values())-picked).elements()))
    print('Extra NEVR:',sorted((picked-Counter(published.values())).elements()))
    raise SystemExit('frozen local GBS resolver does not match historical B packages')
print('265/265 B ARMv7l dependency NVRs match the published log')
PY
elif [[ $mode == run ]]; then
    test -f "$attempt/solve.txt"
    printf '%s\n' 'E-1 B Baseline isolated GBS. Enter the sudo password in this terminal if prompted.'
    rc=0
    sudo -p '[E-1 isolated GBS] Password for %p: ' /usr/bin/python3 "$attempt/scripts/isolate-root.py" \
      --experiment-gbs -c "$attempt/gbs-matched.conf" build -A armv7l -P tizen_unified_standard \
      -B "$gbspath" --skip-conf-repos -R "$repos/base" -R "$repos/unified" -D "$repos/project.conf" \
      --threads=1 --style tar --overwrite "$attempt/source-repo" \
      2>&1 | tee "$attempt/logs/build.log" || rc=${PIPESTATUS[0]}
    printf '%s\n' "$rc" > "$attempt/logs/exit-code.txt"
    printf 'GBS exit code: %s\n' "$rc"
    exit "$rc"
else
    exit 2
fi
