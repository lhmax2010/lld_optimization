#!/usr/bin/env python3
"""QEMU/target-loader dlopen smoke in a private user/net/pid namespace."""
import hashlib,json,subprocess,sys
from pathlib import Path
E=Path(__file__).resolve().parent
W=E.parents[1]
HARNESS=W/'experiments/relr_expansion/lwe/runtime/loader_smoke'
sha=lambda p:hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
assert HARNESS.is_file()
results=[]
for stage in ('baseline','candidate'):
 C=E/(stage+'_run');D=C/stage;root=(C/'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0').resolve();out=E/'results/runtime'/stage;out.mkdir(parents=True,exist_ok=True)
 rpms=list((D/'RPMS').rglob('lightweight-web-engine-profile_common-*.rpm'));assert len(rpms)==1
 payload=out/'payload';payload.mkdir(exist_ok=True)
 first=subprocess.Popen(['rpm2cpio',str(rpms[0])],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 extract=subprocess.run(['cpio','-id','--quiet','--no-absolute-filenames'],cwd=payload,stdin=first.stdout,capture_output=True,timeout=120)
 first.stdout.close();first.wait(timeout=30)
 assert first.returncode==0 and extract.returncode==0,(first.returncode,extract.returncode,extract.stderr[-300:])
 libdir=payload/'usr/lib/lwe/common';target=libdir/'liblightweight-web-engine.common-impl.so';assert target.is_file()
 assert sha(target)==sha(D/target.name)
 identities={'target_sha256':sha(target),'rpm_sha256':sha(rpms[0]),'harness_sha256':sha(HARNESS),'qemu_sha256':sha(root/'usr/bin/qemu-arm'),'loader_sha256':sha(root/'lib/ld-linux.so.3'),'libc_sha256':sha(root/'lib/libc.so.6')}
 runs=[]
 for i in range(3):
  argv=['bwrap','--unshare-user','--uid','0','--gid','0','--unshare-net','--unshare-pid','--ro-bind',str(root),'/', '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--ro-bind',str(libdir),'/tmp/payload','--ro-bind',str(HARNESS),'/tmp/loader_smoke','--setenv','LD_LIBRARY_PATH','/tmp/payload','/usr/bin/qemu-arm','-L','/','/lib/ld-linux.so.3','/tmp/loader_smoke','/tmp/payload/'+target.name]
  try:r=subprocess.run(argv,capture_output=True,timeout=30);code=r.returncode;data=r.stdout+r.stderr
  except subprocess.TimeoutExpired as exc:code='TIMEOUT';data=(exc.stdout or b'')+(exc.stderr or b'')
  (out/f'run-{i}.log').write_bytes(data)
  passed=code==0 and data.count(b'PASS round=')==3 and b'PASS missing_library=expected_error' in data
  runs.append({'argv':argv,'exit':code,'passed':passed,'output_sha256':hashlib.sha256(data).hexdigest()})
  if not passed:break
 results.append({'stage':stage,'identity':identities,'runs':runs,'status':'PASS' if len(runs)==3 and all(r['passed'] for r in runs) else 'FAIL'})
 if results[-1]['status']!='PASS':break
(E/'results/runtime/result.json').write_text(json.dumps({'scope':'Isolated QEMU/target loader dlopen/dlinfo/missing-symbol/dlclose only; no UI, page rendering, real device, EHABI runtime or performance claim','results':results},indent=2)+'\n')
print(json.dumps([{'stage':x['stage'],'status':x['status']} for x in results]))
sys.exit(0 if len(results)==2 and all(x['status']=='PASS' for x in results) else 1)
