#!/usr/bin/env bash
set -euo pipefail

scratch=$(realpath "$1")
i1b_work=$(realpath "$2")
here=$(cd -- "$(dirname -- "$0")" && pwd)
logs="$scratch/validation"
rc=0
python3 -B "$here/i2-build-summary.py" --scratch "$logs" --output "$logs" || rc=$?

python3 -B - "$scratch" "$here" <<'PY'
import hashlib, json, re, subprocess, sys
from pathlib import Path
scratch, out=map(Path, sys.argv[1:]); logs=scratch/'validation'
source=scratch/'source'
build_summary=json.loads((logs/'i2-build-summary.json').read_text())
prior=json.loads((out/'i2b-check-summary.json').read_text())
prior_compiler=json.loads((out/'i2-compile-gate.json').read_text())
commits=json.loads((out/'i3-commits.json').read_text())
actual=subprocess.check_output(['git','-C',source,'rev-parse','HEAD'],text=True).strip()
origin=(logs/'source-commit.txt').read_text().strip()
current_status=subprocess.check_output(['git','-C',source,'status','--porcelain'],text=True)
build_summary['source_commit']=actual
build_summary['source_commit_verified']=actual==origin==commits['local_head'] and not current_status
cache=scratch/'build/CMakeCache.txt'
cfg=cache.read_text() if cache.is_file() else ''
build_summary['append_vcs_revision_off']='LLVM_APPEND_VC_REV:BOOL=OFF' in cfg.splitlines()
compiler=re.search(r'^CMAKE_CXX_COMPILER:[^=]*=(.+)$',cfg,re.M)
if compiler:
    with open(compiler[1],'rb') as f:
        compiler_sha=hashlib.file_digest(f,'sha256').hexdigest()
    build_summary['host_clang_sha256']=compiler_sha
    build_summary['same_host_clang_as_i2']=compiler_sha==prior_compiler['clang_sha256']
build_summary['first_compile_interrupted_to_match_release_version']=int((logs/'initial-lld.exit').read_text()) if (logs/'initial-lld.exit').is_file() else None
same_artifact=False
linker=scratch/'linker/ld.lld'
if linker.is_file():
    with linker.open('rb') as f:
        linker_sha=hashlib.file_digest(f,'sha256').hexdigest()
    with (scratch/'build/bin/lld').open('rb') as f:
        same_artifact=hashlib.file_digest(f,'sha256').hexdigest()==linker_sha
    version=(logs/'linker-version.log').read_text().strip()
    match=re.match(r'LLD\s+[\w.\-]+',version)
    build_summary['linker']=dict(sha256=linker_sha,bytes=linker.stat().st_size,
        version=match[0] if match else 'UNKNOWN',
        version_matches_release=version=='LLD 22.1.8 (compatible with GNU linkers)')
build_summary['linker_matches_tested_binary']=same_artifact
regression=build_summary['check-lld']
build_summary['same_test_coverage_as_i2b']=(regression.get('discovered')==prior['discovered']==3184 and
    regression.get('lit_counts',{}).get('Unsupported')==prior['counts']['Unsupported']==625)
build_summary['gate_pass']=(build_summary['source_commit_verified'] and same_artifact and
    build_summary.get('same_host_clang_as_i2',False) and
    build_summary['same_test_coverage_as_i2b'] and regression.get('full_suite_zero_failures',False))
(out/'i3-build-summary.json').write_text(json.dumps(build_summary,indent=2)+'\n')
print(json.dumps({k:build_summary[k] for k in ('source_commit','check-lld','gate_pass')},sort_keys=True))
raise SystemExit(not build_summary['gate_pass'])
PY
test "$rc" = 0

root="$i1b_work/i1b/baseline/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0"
if [[ ! -d $root ]]; then
    printf '%s\n' '{"status":"NOT_TESTED","reason":"saved I-1b Dali build root absent"}' > "$here/i3-replay-summary.json"
    exit 0
fi

# Expose the new linker to the existing replay script without changing any I-1b inputs.
mkdir "$scratch/replay-layout" "$scratch/replay-layout/i2"
ln -s "$i1b_work/i1b" "$scratch/replay-layout/i1b"
ln -s "$scratch/linker" "$scratch/replay-layout/i2/linker"
replay_rc=0
python3 -B "$here/i2-replay.py" --work "$scratch/replay-layout" --output "$logs" || replay_rc=$?
python3 -B - "$logs" "$here" <<'PY'
import csv,json,sys
from pathlib import Path
raw, out = map(Path,sys.argv[1:]); summary_path=raw/'i2-replay-summary.json'
if not summary_path.is_file():
    (out/'i3-replay-summary.json').write_text('{"status":"FAIL","reason":"replay did not complete"}\n')
    raise SystemExit(1)
summary=json.loads(summary_path.read_text())
summary['status']='PASS' if summary['byte_equal']==summary['linked']==summary['expected']==14 else 'FAIL'
with (raw/'i2-replay.csv').open() as f:
    rows=list(csv.DictReader(f))
for r in rows:
    r['i3_sha256']=r.pop('i2_sha256')
with (out/'i3-replay.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
(out/'i3-replay-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
raise SystemExit(summary['status']!='PASS')
PY
test "$replay_rc" = 0
