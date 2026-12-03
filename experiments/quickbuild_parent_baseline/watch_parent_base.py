"""Bounded read-only watcher; never triggers or modifies QuickBuild jobs."""
import datetime
import json
import pathlib
import subprocess
import sys
import time

O = pathlib.Path(__file__).resolve().parent
END = time.monotonic() + 12 * 3600
while time.monotonic() < END:
    attempt = subprocess.run([sys.executable, str(O / 'check_base_status.py')],
                             text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, timeout=90)
    if attempt.returncode:
        record = {'checked_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'status': 'CHECK_ERROR', 'error_type': attempt.stderr.splitlines()[-1][:180] if attempt.stderr else 'UNKNOWN'}
    else:
        record = json.loads(attempt.stdout)
    with (O / 'watch-history.jsonl').open('a') as out:
        out.write(json.dumps({k: record.get(k) for k in ('checked_utc','build_id','snapshot','status',
                                                        'llvm_vcs','parent_vcs_matches','ready_for_unified_precheck','error_type')}) + '\n')
    if record.get('status') in ('Successful','Failed','Cancelled'):
        break
    time.sleep(300)
