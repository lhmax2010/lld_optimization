#!/usr/bin/env python3
"""Push the validated linear I-3 series to its single authorized Gerrit ref."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

REF = 'refs/heads/sandbox/liushanshan/lld-qb-icf'
START = '96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90'


def git(work, *args):
    return subprocess.check_output(['git','-C',work,*args],text=True)


def remote_head(work):
    lines=git(work,'ls-remote','--exit-code','gerrit',REF).splitlines()
    (line,) = lines
    digest, ref=line.split('\t')
    if ref!=REF:
        raise ValueError('unexpected Gerrit ref in ls-remote')
    return digest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scratch',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    work=a.scratch/'source'
    commits=json.loads((a.output/'i3-commits.json').read_text())
    build=json.loads((a.output/'i3-build-summary.json').read_text())
    replay=json.loads((a.output/'i3-replay-summary.json').read_text())
    head=git(work,'rev-parse','HEAD').strip()
    series=git(work,'rev-list','--reverse',f'{START}..HEAD').splitlines()
    if not (head==commits['local_head']==build['source_commit'] and build['gate_pass']
            and replay['status'] in {'PASS','NOT_TESTED'} and len(series)==6
            and series==[x['commit'] for x in commits['commits']]
            and not git(work,'status','--porcelain')):
        raise ValueError('sandbox validation or commit-series gate did not pass')
    remote=urlsplit(git(work,'remote','get-url','--push','gerrit').strip())
    if remote.hostname!='review.tizen.org' or remote.path.strip('/').removesuffix('.git')!='platform/upstream/llvm':
        raise ValueError('push remote is outside the authorized Gerrit project')

    before=remote_head(work)
    outcome=dict(branch=REF,remote_head_before=before,local_head=head)
    destination=a.output/'i3-push-result.json'
    if before!=START:
        outcome.update(status='STOP_REMOTE_MOVED',remote_head_after=before)
        destination.write_text(json.dumps(outcome,indent=2)+'\n')
        print(json.dumps(outcome,sort_keys=True))
        raise SystemExit(1)

    raw=a.scratch/'gerrit-push.private.log'
    with raw.open('xb') as log:
        pushed=subprocess.run(['git','-C',work,'push','gerrit',f'HEAD:{REF}'],stdout=log,stderr=subprocess.STDOUT)
    transcript=raw.read_bytes()
    outcome.update(push_exit=pushed.returncode,push_log_sha256=hashlib.sha256(transcript).hexdigest())
    if pushed.returncode:
        outcome.update(status='REJECTED',remote_head_after='NOT_VERIFIED')
        destination.write_text(json.dumps(outcome,indent=2)+'\n')
        print(transcript.decode(errors='replace'),end='')
        raise SystemExit(pushed.returncode)

    try:
        after=remote_head(work)
    except (OSError,ValueError,subprocess.SubprocessError):
        outcome['status']='PUSHED_UNVERIFIED'
        destination.write_text(json.dumps(outcome,indent=2)+'\n')
        raise
    outcome.update(remote_head_after=after,status='PASS' if after==head else 'PUSHED_HEAD_MISMATCH')
    destination.write_text(json.dumps(outcome,indent=2)+'\n')
    print(transcript.decode(errors='replace'),end='')
    print(json.dumps(outcome,sort_keys=True))
    raise SystemExit(after!=head)


if __name__=='__main__':
    main()
