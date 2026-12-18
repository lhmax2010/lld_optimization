#!/usr/bin/env python3
"""Reduce isolated GBS logs without publishing raw command traces."""
import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

EXECUTE = re.compile(r'\bexecve\(("(?:[^"\\]|\\.)*"), (\[.*?\]), .*\) += 0$')
TOOL = re.compile(r'(?:.*-)?(?:clang(?:\+\+|-\d+)?|ld(?:\.lld|\.bfd|\.gold)?|lld)\Z')
LIB = 'libinference-engine-tflite.so'

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def package(root, cmd):
    return subprocess.check_output(['rpm','--root',str(root),'--dbpath','/var/lib/rpm',*cmd],text=True,stderr=subprocess.PIPE).strip()

def read_trace(path):
    trace=[]
    for line in path.read_text(errors='replace').splitlines():
        match = EXECUTE.search(line)
        if match and TOOL.fullmatch(ast.literal_eval(match[1]).rsplit('/',1)[-1]):
            try:
                trace.append((ast.literal_eval(match[1]), ast.literal_eval(match[2])))
            except (SyntaxError, ValueError):
                continue
    return trace

def main():
    p=argparse.ArgumentParser()
    for k in ('attempt','elf','published','output'):
        p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    root=a.attempt/'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
    logs=a.attempt/'logs'
    trace=read_trace(logs/'execve.log')
    if not trace:
        raise SystemExit('missing tool execve evidence')
    final=[(path,argv) for path,argv in trace if any(arg.endswith(LIB) for arg in argv[1:])]
    final_ld=[r for r in final if r[0].endswith('/ld.lld')]
    if len(final_ld)!=1:
        raise SystemExit(f'expected one final LLD invocation, found {len(final_ld)}')
    ld_path=Path(final_ld[0][0])
    lld=root/str(ld_path).lstrip('/')
    clang=root/'emul/usr/bin/clang-22'
    if not clang.is_file():
        raise SystemExit('accelerator Clang missing in isolated root')
    raw=(logs/'build-resources.txt').read_text()
    resources={}
    for line in raw.splitlines():
        if line.strip().startswith(('Elapsed','Maximum resident set size')):
            key,value=line.strip().split(': ',1)
            resources[key]=value
    rv=dict(
        exit_code=int((logs/'exit-code.txt').read_text()),
        elf=dict(sha256=digest(a.elf),bytes=a.elf.stat().st_size),
        published=dict(sha256=digest(a.published),bytes=a.published.stat().st_size),
        actual_tool_execve=dict(Counter(k for k,_ in trace)),
        actual_final_tools=[k for k,_ in final],
        lld=dict(path=str(ld_path),sha256=digest(lld),
                 rpm=package(root,['-qf','--qf','%{NEVRA}','/usr/bin/lld'])),
        accelerator_clang=dict(path='/emul/usr/bin/clang-22',sha256=digest(clang)),
        accelerator_lld=dict(path='/emul/usr/bin/lld',sha256=digest(root/'emul/usr/bin/lld')),
        target_clang=dict(path='/usr/bin/clang-22',sha256=digest(root/'usr/bin/clang-22'),
                          rpm=package(root,['-qf','--qf','%{NEVRA}','/usr/bin/clang-22'])),
        resources=resources,trace_sha256=digest(logs/'execve.log'),log_sha256=digest(logs/'build.log'),
    )
    rv['same_elf_as_published']=rv['elf']==rv['published']
    a.output.write_text(json.dumps(rv,indent=2,sort_keys=True)+'\n')
    print(json.dumps(rv,sort_keys=True))

if __name__=='__main__':
    main()
