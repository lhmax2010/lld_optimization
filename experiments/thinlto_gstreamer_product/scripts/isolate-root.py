import ctypes,os,sys,json
from pathlib import Path
attempt=Path(__file__).resolve().parents[1]
if os.geteuid()!=0:raise SystemExit('Isolation requires the normal GBS privileged build entry')
print('Isolation parent IDs:',os.getresuid(),os.getresgid(),flush=True)
print('\n'.join(s for s in Path('/proc/self/status').read_text().splitlines() if s.startswith(('Cap','NoNewPrivs'))),flush=True)
if sys.argv[1:]==['--experiment-stop']:
 import subprocess,signal,time
 rows=[line.split(None,2) for line in subprocess.check_output(['ps','-eo','pid,ppid,args'],text=True).splitlines()[1:]]
 roots={int(r[0]) for r in rows if len(r)==3 and str(attempt/'scripts/isolate-root.py')+' --experiment-gbs ' in r[2] and r[2].startswith('/usr/bin/python3 ')}
 if len(roots)!=1:raise SystemExit('Expected exactly one experiment build root process: '+str(roots))
 ids=set(roots)
 for _ in range(60):ids|={int(r[0]) for r in rows if int(r[1]) in ids}
 print('Stopping only experiment process descendants:',sorted(ids),flush=True)
 for pid in sorted(ids,reverse=True):
  try:os.kill(pid,signal.SIGTERM)
  except ProcessLookupError:pass
 sys.exit(0)
ready_r,ready_w=os.pipe();go_r,go_w=os.pipe()
pid=os.fork()
if pid==0:
 os.close(ready_r);os.close(go_w)
 libc=ctypes.CDLL(None,use_errno=True)
 if libc.unshare(0x10000000)!=0:raise OSError(ctypes.get_errno(),'unshare(CLONE_NEWUSER)')
 os.write(ready_w,b'1');os.close(ready_w)
 if os.read(go_r,1)!=b'1':os._exit(1)
 os.close(go_r);os.setresgid(0,0,0);os.setresuid(0,0,0)
 os.execv('/bin/bash',['/bin/bash',str(attempt/'scripts/enter-build-sandbox.sh'),*sys.argv[1:]])
os.close(ready_w);os.close(go_r)
try:
 if os.read(ready_r,1)!=b'1':raise RuntimeError('child namespace setup failed')
 Path(f'/proc/{pid}/uid_map').write_text('0 0 65536\n')
 Path(f'/proc/{pid}/gid_map').write_text('0 0 65536\n')
 os.write(go_w,b'1')
finally:os.close(ready_r);os.close(go_w)
_,status=os.waitpid(pid,0);sys.exit(os.waitstatus_to_exitcode(status))
