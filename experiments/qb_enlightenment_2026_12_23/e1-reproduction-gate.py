#!/usr/bin/env python3
"""Require the exact 47 B failure names before any local relinks."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('e1_test_summary',HERE/'e1-test-summary.py')
summary=importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)

def build_evidence(attempt, trace):
    root=attempt/'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
    counts=Counter()
    tests=[]
    trace_parser=runpy.run_path(str(HERE.parent/'dynsym_rollout_g6_2026_12_17/baseline.py'))['trace']
    for path,argv in trace_parser(trace):
        if Path(path).name not in {'lld','ld.lld','ld','ld.bfd','ld.gold'} or '-o' not in argv:
            continue
        path=re.sub(r'/+','/',path)
        counts[path]+=1
        if Path(argv[argv.index('-o')+1]).name=='enlightenment-tests':
            tests.append(dict(executable=path,explicit_icf=[x for x in argv if x.startswith('--icf=')]))
    result=dict(linker_execve_counts=dict(sorted(counts.items())),enlightenment_tests_links=tests,
                build_is_retained=(root/'home/abuild/rpmbuild/BUILD/enlightenment-0.20.0/builddir/build.ninja').is_file())
    exe=root/'emul/usr/bin/lld'
    if exe.is_file():
        with exe.open('rb') as stream:
            result['accelerated_lld_sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
    for name,label in [('llvm-22.1.8-2.1.armv7l.rpm','llvm_rpm'),
                       ('clang-accel-x86_64-armv7l-0.4-1.3.armv7l.rpm','accel_clang_rpm')]:
        matches=list((attempt.parent/'repositories').glob('*/'+name))
        if matches:
            result[label+'_vcs']=subprocess.check_output(['rpm','-qp','--qf','%{VCS}',matches[0]],
                                                         text=True,stderr=subprocess.PIPE).strip()
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--attempt',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    a_log=a.attempt/'logs/build.log'
    ref=json.loads((HERE/'e1-log-baseline.json').read_text())
    data=summary.inspect(a_log)
    expected=set(ref['user']['failed_tests'])
    actual=set(data['failed_tests'])
    build=a_log.read_text(errors='replace')
    deps={int(i):name for i,name in re.findall(
        r'\[\s*(\d+)/265\]\s+(?:keeping|cumulate|installing)\s+(\S+)',build)}
    status_file=a.attempt/'logs/exit-code.txt'
    exit_status=int(status_file.read_text()) if status_file.is_file() else None
    check_reached='Executing(%check)' in build
    gate=(len(expected)==47 and expected==set(ref['b_published']['failed_tests'])==actual
          and data['pass_count']==1570 and data['declared_test_counts']==[1617])
    data.update(
        gate_pass=gate, gbs_exit=exit_status, ran_package_check=check_reached, logged_dependencies=len(deps),
        missing_failures=sorted(expected-actual), additional_failures=sorted(actual-expected),
        signature_status='MATCH' if gate else 'DIFFERENT' if data['declared_test_counts'] else 'NOT_RUN')
    trace=a.attempt/'logs/execve.log'
    if trace.is_file():
        with trace.open('rb') as stream:
            data['execve_sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
        data.update(build_evidence(a.attempt,trace))
    if not data['declared_test_counts']:
        error=re.search(r'(?im)^[^\n]*(?:error:|failed to|not found|not permitted|permission denied)[^\n]*$',build)
        if error:
            # Keep the actual bounded diagnostic local in case it contains a host path.
            window=build[:error.start()].splitlines()[-30:]+build[error.start():].splitlines()[:31]
            (a.attempt/'logs/first-error.private.txt').write_text('\n'.join(window)+'\n')
    a.output.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:v for k,v in data.items() if k not in {'failed_tests','missing_failures','additional_failures'}},
                     sort_keys=True))
    raise SystemExit(not gate)

if __name__=='__main__':
    main()
