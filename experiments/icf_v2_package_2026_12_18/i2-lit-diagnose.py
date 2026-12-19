#!/usr/bin/env python3
"""Replay the unchanged assertions in the two failing ARM layout tests."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess

TESTS = ('arm-bl-v6.s', 'arm-thunk-multipass-plt.s')
TOOLS = {'llvm-mc','llvm-objdump','FileCheck','ld.lld'}


def check(source, bin_dir, linker, directory, option):
    directory.mkdir(parents=True)
    prefix = str(directory/'fixture')
    folded = []
    for line_no,line in enumerate(source.read_text().splitlines(),1):
        if not line.startswith('// RUN: '):
            continue
        commands = line.removeprefix('// RUN: ').replace('%s',str(source)).replace('%t',prefix).split(' | ')
        input_bytes = None
        for command in commands:
            tool,*args = shlex.split(command)
            if tool not in TOOLS:
                raise ValueError(f'unexpected RUN tool {tool}')
            executable = linker if tool=='ld.lld' else bin_dir/tool
            if tool=='ld.lld':
                args.extend(['--print-icf-sections',*option])
            result = subprocess.run([executable,*args],input=input_bytes,capture_output=True,timeout=30)
            if tool=='ld.lld':
                folded.extend(re.findall(r'removing identical section .*?:\(([^)]+)\)',
                                         result.stdout.decode(errors='replace')))
            if result.returncode:
                (directory/'failure.private.log').write_bytes(result.stderr)
                return dict(status='FAIL',run_line=line_no,tool=tool,exit=result.returncode,folded_sections=folded)
            input_bytes = result.stdout
    return dict(status='PASS',folded_sections=folded)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    w=a.work.resolve()
    suite=w/'llvm-source/llvm-22.1.8/lld/test/ELF'
    candidate=w/'i2/linker/ld.lld'
    rows=[]
    for test in TESTS:
        for name,binary,option in (('stock-L0',w/'linkers/L0/ld.lld',()),
                                   ('I2-default',candidate,()),
                                   ('I2-icf-none-control',candidate,('--icf=none',))):
            source=suite/test
            row=check(source,w/'lld-build/bin',binary,w/'i2/diagnose'/test/name,option)
            rows.append(dict(test=test,variant=name,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                             **row))
    (a.output/'i2-lit-diagnostics.json').write_text(json.dumps(rows,indent=2)+'\n')
    print(json.dumps(rows,sort_keys=True))


if __name__=='__main__':
    main()
