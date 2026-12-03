#!/usr/bin/python3
"""Run one bounded package build using the prior LWE GBS isolation adapter."""
import hashlib, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
OLD = W / 'experiments/relr_expansion/lwe'
assert os.geteuid() == 0, 'requires authenticated isolated build entry'
assert len(sys.argv) == 2 and sys.argv[1] in ('baseline', 'candidate')
stage = sys.argv[1]
C = E / (stage + '_run')
GBS = C / 'GBS-ROOT'
assert C.is_dir()
assert (W/'gbs_lld.conf').is_file()
source_tar = C/'sources/lightweight-web-engine/packaging/lightweight-web-engine-1.5.11.tar.gz'
assert source_tar.is_file()
preflight = {'stage':stage,'source_tar_sha256':hashlib.sha256(source_tar.read_bytes()).hexdigest(), 'original_gbs_conf_sha256':hashlib.sha256((W/'gbs_lld.conf').read_bytes()).hexdigest(), 'old_root':str(OLD/'GBS-ROOT'), 'started':time.time()}
(C/'preflight.json').write_text(json.dumps(preflight,indent=2)+'\n')
t0=time.monotonic()
if not GBS.exists():
    print('Cloning prior verified GBS root into',GBS,flush=True)
    with (C/'logs/clone.log').open('wb') as log:
        r=subprocess.run(['cp','-a','--reflink=auto',str(OLD/'GBS-ROOT'),str(GBS)],stdout=log,stderr=subprocess.STDOUT)
    assert r.returncode==0, 'root clone failed; see clone.log'
cache=GBS/'local/cache'
if cache.is_symlink():
    cache.unlink()
    print('Copying cached RPMs into workspace',flush=True)
    with (C/'logs/cache-copy.log').open('wb') as log:
        r=subprocess.run(['cp','-a','--reflink=auto',str((OLD/'GBS-ROOT/local/cache').resolve()),str(cache)],stdout=log,stderr=subprocess.STDOUT)
    assert r.returncode==0, 'cache copy failed; see cache-copy.log'
assert cache.is_dir() and not cache.is_symlink()
print('GBS root ready in',round(time.monotonic()-t0,2),'seconds',flush=True)
argv=['/usr/bin/build','--experiment-gbs','-c',str(W/'gbs_lld.conf'),'build','-A','armv7l','-P','tizen_unified_standard','-B',str(GBS),'--threads=1','--style','tar','--define','__make /usr/bin/make -j1 VERBOSE=1','--define','_smp_mflags -j1','--overwrite','--noinit',str(C/'sources/lightweight-web-engine')]
(C/'gbs-command.json').write_text(json.dumps({'argv':argv,'BUILD_DIR':str(C/'host-build'),'stage':stage},indent=2)+'\n')
env=os.environ.copy();env['BUILD_DIR']=str(C/'host-build')
print('Starting GBS',stage,flush=True)
t1=time.monotonic()
with (C/'logs/build.log').open('wb') as log:
    p=subprocess.Popen(argv,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    try:rc=p.wait(timeout=7200)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
        rc=124
result={'stage':stage,'exit_code':rc,'elapsed_seconds':time.monotonic()-t1,'finished':time.time()}
(C/'build-exit.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result),flush=True)
if rc == 0:
    collect_argv=['/usr/bin/build','--experiment-collect']
    with (C/'logs/collect.log').open('wb') as log:
        collect=subprocess.run(collect_argv,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=1800)
    (C/'collect-exit.json').write_text(json.dumps({'argv':collect_argv,'exit_code':collect.returncode},indent=2)+'\n')
    print('Collector exit:',collect.returncode,flush=True)
    if collect.returncode != 0:
        sys.exit(collect.returncode)
if rc == 0 and stage == 'baseline':
    prior=OLD/'baseline'
    for name in ('installed-packages.txt','tool-identities.json'):
        actual=C/stage/name
        reference=prior/name
        assert actual.read_bytes()==reference.read_bytes(), 'Baseline input identity differs: '+name
    print('Baseline package and tool identities match prior verified build',flush=True)
    following=subprocess.run(['/usr/bin/python3',str(E/'run_gbs_stage.py'),'candidate'])
    sys.exit(following.returncode)
sys.exit(0 if rc==0 else rc)
