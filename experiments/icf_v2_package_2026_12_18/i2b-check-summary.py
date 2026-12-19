#!/usr/bin/env python3
"""Verify the test-only patch boundary and summarize full check-lld."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
LINES = {'arm-bl-v6.s': [3, 10, 16], 'arm-thunk-multipass-plt.s': [3, 9]}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def test_boundary(work):
    old = work/'i2/stock/llvm-22.1.8/lld/test'
    new = work/'llvm-source/llvm-22.1.8/lld/test'
    diff = subprocess.run(['diff','-qr',old,new],capture_output=True,text=True)
    expected = {f'Files {old}/ELF/{test} and {new}/ELF/{test} differ' for test in LINES}
    if diff.returncode != 1 or set(diff.stdout.splitlines()) != expected or diff.stderr:
        raise ValueError('unexpected change in the LLD test tree')
    details = []
    for test, wanted in LINES.items():
        before, after = old/'ELF'/test, new/'ELF'/test
        original = before.read_bytes().splitlines(keepends=True)
        edited = after.read_bytes().splitlines(keepends=True)
        if len(original) != len(edited):
            raise ValueError(f'{test}: line count changed')
        changed = [i for i,(x,y) in enumerate(zip(original,edited),1) if x!=y]
        if changed != wanted or any(not original[i-1].startswith(b'// RUN: ld.lld ') or
                                    edited[i-1] != original[i-1].removesuffix(b'\n')+b' --icf=none\n'
                                    for i in changed):
            raise ValueError(f'{test}: change is not the expected RUN suffix')
        details.append(dict(test=test,lines=changed,original_sha256=sha(before),patched_sha256=sha(after)))
    return details


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a = p.parse_args()
    work = a.work.resolve()
    raw = work/'i2b'
    baseline = json.loads((HERE/'i2-build-summary.json').read_text())
    status = int((raw/'check-lld.exit').read_text())
    log = raw/'check-lld.log'
    text = log.read_text(errors='replace')
    total = re.search(r'Total Discovered Tests:\s*(\d+)',text)
    discovered = int(total[1]) if total else None
    counts = {k:int(n) for k,n in re.findall(
        r'^\s*(Passed|Failed|Unsupported|Excluded|Unresolved|Timed Out|Unexpectedly Passed|Expectedly Failed)\s*:\s*(\d+)',text,re.M)}
    linker_sha = sha(work/'lld-build/bin/lld')
    base = baseline['check-lld']
    same_counts = discovered==base['discovered'] and counts.get('Unsupported')==base['lit_counts']['Unsupported']
    identical = linker_sha==baseline['linker']['sha256']
    zero = status==0 and bool(counts.get('Passed')) and not any(
        counts.get(k) for k in ('Failed','Excluded','Unresolved','Timed Out','Unexpectedly Passed'))
    passed = zero and sum(counts.values())==discovered and same_counts and identical
    result = dict(status='PASS' if passed else 'FAIL',exit=status,discovered=discovered,
                  counts={**counts,'Failed':counts.get('Failed',0)},same_discovery_and_unsupported_as_i2=same_counts,
                  same_linker_as_i2=identical,linker_sha256=linker_sha,
                  changed_tests=test_boundary(work),patch_sha256=sha(HERE.parent.parent/'patches/03a-tizen-default-icf-pin-layout-tests.patch'),
                  check_lld_log_sha256=sha(log))
    (a.output/'i2b-check-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,sort_keys=True))
    if status:
        lines = text.splitlines()
        first = next((i for i,line in enumerate(lines) if re.search(r'FAIL:|FAILED:|error:',line)),None)
        if first is not None:
            (raw/'first-error.private.txt').write_text('\n'.join(lines[max(0,first-30):first+31])+'\n')
    raise SystemExit(not passed)


if __name__=='__main__':
    main()
