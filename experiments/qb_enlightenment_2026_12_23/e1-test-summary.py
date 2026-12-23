#!/usr/bin/env python3
"""Summarize retained E-1 GTest evidence without exposing raw build logs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

RESULT = re.compile(r'^\s*(?:\[\s*\d+(?:\.\d+)?s\]\s*)?\[\s*(OK|FAILED)\s*\]\s+([A-Za-z0-9_./-]+\.[A-Za-z0-9_./-]+)(?:\s+\(.*\))?\s*$')
TOTAL = re.compile(r'\[==========\]\s+(\d+) tests? from .* ran\.')
START = re.compile(r'\[==========\]\s+Running 1617 tests? from \d+ test suites?\.')
NEXT = re.compile(r'\[==========\]\s+Running \d+ tests? from \d+ test suites?\.')
FAILURE = re.compile(r'(tests/tc-[A-Za-z0-9_./-]+:\d+): Failure')
LINKER = re.compile(r'\[\s*\d+s\].*?\b((?:clang-accel-x86_64-armv7l|llvm|clang|libllvm)-22\.1\.8-[\d.]+|clang-accel-x86_64-armv7l-0\.4-[\d.]+)(?:\.|\b)')

def inspect(path):
    blob=path.read_bytes()
    text=re.sub(r'\x1b\[[0-9;]*m','',blob.decode(errors='replace'))
    start=START.search(text)
    end=NEXT.search(text,start.end()) if start else None
    suite=text[start.start():end.start() if end else len(text)] if start else ''
    seen={}
    for line in suite.splitlines():
        if match:=RESULT.match(line):
            status,test=match.groups()
            seen[test]=status
    failed=sorted(test for test,status in seen.items() if status=='FAILED')
    failure=FAILURE.search(suite)
    details=[]
    if failure:
        tail=suite[failure.end():].splitlines()[1:7]
        for line in tail:
            line=re.sub(r'^\s*\[\s*\d+s\]\s*','',line).strip()
            if line and re.fullmatch(r'Expected equality of these values:|(?:Which is: )?\d+|status\.count',line):
                details.append(line)
    totals=[int(n) for n in TOTAL.findall(suite)]
    return dict(sha256=hashlib.sha256(blob).hexdigest(),pass_count=sum(v=='OK' for v in seen.values()),
                fail_count=len(failed),failed_tests=failed,declared_test_counts=totals,
                first_failure_location=failure[1] if failure else None,
                first_failure_values=details, failed_suites=dict(Counter(x.split('.')[0] for x in failed)),
                observed_toolchain=sorted(set(LINKER.findall(text))))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--log',required=True,nargs=2,action='append',metavar=('LABEL','FILE'))
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    results={label:inspect(Path(path)) for label,path in a.log}
    reference=results.get('user')
    if reference:
        for label,data in results.items():
            if label!='user':
                data['same_failed_names_as_user']=bool(reference['failed_tests']) and data['failed_tests']==reference['failed_tests']
    a.output.write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    for label,result in results.items():
        print(label,{k:v for k,v in result.items() if k!='failed_tests'})
if __name__=='__main__':
    main()
