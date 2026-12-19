#!/usr/bin/env python3
"""Summarize I-2 build and lit logs without publishing raw commands or paths."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scratch',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    s=a.scratch.resolve()
    result={}
    for name in ('patch-application.tsv','source-gate.json','compile-gate.json'):
        path=s/name
        if path.exists():
            destination=a.output/f'i2-{name}'
            if name=='compile-gate.json':
                details=json.loads(path.read_text())
                version=details['clang_version']
                revision=re.search(r'\b[0-9a-f]{40}\b',version)
                details['clang_version']=version.split(' (',1)[0]
                if 'clang_revision' not in details:
                    details['clang_revision']=revision[0] if revision else None
                destination.write_text(json.dumps(details,indent=2)+'\n')
            else:
                shutil.copyfile(path,destination)
    for stage in ('lld','check-lld'):
        status=s/f'{stage}.exit'
        if not status.exists():
            print(f'{stage}: NOT_TESTED')
            result[stage]={'status':'NOT_TESTED'}
            continue
        log=s/f'{stage}.log'
        resource=s/f'{stage}.resources'
        text=log.read_text(errors='replace')
        entry=dict(exit=int(status.read_text()),log_sha256=sha(log))
        if resource.is_file():
            resources=resource.read_text()
            peak=re.search(r'Maximum resident set size \(kbytes\): (\d+)',resources)
            elapsed=re.search(r'Elapsed .*\): (\S+)',resources)
            if peak:
                entry['ninja_peak_rss_kib']=int(peak[1])
            if elapsed:
                entry['elapsed']=elapsed[1]
        if stage=='check-lld':
            total=re.search(r'Total Discovered Tests:\s*(\d+)',text)
            entry['discovered']=int(total[1]) if total else None
            counts={label:int(num) for label,num in re.findall(
                r'^\s*(Passed|Failed|Unsupported|Excluded|Unresolved|Timed Out|Unexpectedly Passed|Expectedly Failed)\s*:\s*(\d+)',text,re.M)}
            entry['lit_counts']=counts
            entry['full_suite_zero_failures']=(entry['exit']==0 and entry['discovered'] is not None
                  and sum(counts.values())==entry['discovered'] and bool(counts.get('Passed'))
                  and not any(counts.get(k) for k in ('Failed','Excluded','Unresolved','Timed Out','Unexpectedly Passed')))
        print(f'{stage}: '+json.dumps(entry,sort_keys=True))
        if entry['exit']:
            lines=text.splitlines()
            hit=next((i for i,line in enumerate(lines) if re.search(r'error:|FAIL:|FAILED:|fatal',line,re.I)),None)
            if hit is not None:
                snippet=s/f'{stage}-first-error.private.txt'
                snippet.write_text('\n'.join(lines[max(0,hit-30):hit+31])+'\n')
                concise=[line for line in lines[hit:hit+31]
                         if re.search(r'error:|FAIL:|FAILED:|fatal',line,re.I)][:6]
                for line in concise:
                    print(line.replace(str(s),'$scratch')[:300])
        result[stage]=entry
    linker=s/'linker/ld.lld'
    if linker.is_file():
        result['linker']=dict(sha256=sha(linker),bytes=linker.stat().st_size,
                              version=(s/'linker-version.log').read_text().strip())
    (a.output/'i2-build-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    raise SystemExit(not result['check-lld'].get('full_suite_zero_failures'))


if __name__=='__main__':
    main()
