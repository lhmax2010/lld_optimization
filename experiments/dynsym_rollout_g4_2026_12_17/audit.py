#!/usr/bin/env python3
"""Audit the three scoped link changes, all other tool argv, and on-disk CMake link recipes."""
import argparse
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import shlex
import subprocess

from admit import sha

ROOT = 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
BUILD = 'home/abuild/rpmbuild/BUILD/nnfw-1.28.0/build'
PROGRAM = re.compile(r'(?:.*-)?(?:ld(?:\.lld|\.bfd|\.gold)?|lld|clang(?:\+\+|-\d+)?)\Z')
CALL = re.compile(r'execve\(("(?:[^"\\]|\\.)*"), (\[.*?\]), .*\) += 0$')
MAP = re.compile(r'(?:-Wl,)?--version-script=.*?/g4-exports\.map\Z')
UNDEFINED = {'--undefined-version','-Wl,--undefined-version'}
EXPECTED = {f'libbackend_{s}.so' for s in ('cpu','ruy','train')}


def elf_out(argv):
    return Path(argv[argv.index('-o')+1]).name if '-o' in argv else ''


def normalized(arg):
    arg=re.sub(r'(?<=CMakeScratch/TryCompile-)[A-Za-z0-9]{6}(?=/)', 'TEMP',arg)
    arg=re.sub(r'(?<=cmTC_)[0-9a-f]{5}', 'TEMP',arg)
    return re.sub(r'(?<=CompilerId-)[0-9a-f]{6}(?=\.o$)', 'TEMP',arg)


def strip(argv):
    maps=[i for i,x in enumerate(argv) if MAP.fullmatch(x)]
    versions=[i for i,x in enumerate(argv) if x in UNDEFINED]
    offsets=set(maps+versions)
    offsets.update(i-1 for i in tuple(offsets) if i and argv[i-1]=='-Xlinker')
    return tuple(normalized(x) for i,x in enumerate(argv) if i not in offsets), len(maps),len(versions)


def trace(attempt):
    pending={}
    ledger=defaultdict(Counter)
    flags=[]
    for line in (attempt/'logs/execve.log').open(errors='replace'):
        pid,text=line.strip().split(maxsplit=1)
        if 'execve(' in text and text.endswith('<unfinished ...>'):
            pending[pid]=text.removesuffix(' <unfinished ...>')
            continue
        if text.startswith('<... execve resumed>') and pid in pending:
            text=pending.pop(pid)+text.removeprefix('<... execve resumed>')
        m=CALL.search(text)
        if not m:
            continue
        path=ast.literal_eval(m[1])
        if not PROGRAM.fullmatch(Path(path).name):
            continue
        argv=ast.literal_eval(m[2])
        kind='compile' if '-c' in argv or '-cc1' in argv else 'other'
        if elf_out(argv) in EXPECTED:
            kind='backend-link'
        elif kind=='other' and (Path(path).name in ('ld.lld','lld') or '-o' in argv):
            kind='other-link'
        if argv[1:]==['--version']:
            continue
        norm,x,y=strip(argv)
        ledger[kind][path,norm]+=1
        if x or y:
            flags.append((path,elf_out(argv),x,y))
    return ledger,flags


def cmake(attempt):
    root=attempt/ROOT/BUILD/'obj'
    result={}
    flags=[]
    for path in root.rglob('link.txt'):
        commands=[]
        for line in path.read_text().splitlines():
            argv=shlex.split(line)
            normal,x,y=strip(argv)
            commands.append(normal)
            if x or y:
                flags.append((elf_out(argv),x,y))
        result[str(path.relative_to(root))]=commands
    return result,flags


def rpm(attempt):
    query='%{NEVRA}|%{SHA1HEADER}|%{PAYLOADDIGEST}\n'
    cmd=['rpm','--root',str(attempt/ROOT),'--dbpath','/var/lib/rpm','-qa','--qf',query]
    return Counter(subprocess.check_output(cmd,text=True,stderr=subprocess.PIPE).splitlines())


def main():
    p=argparse.ArgumentParser()
    for name in ('baseline','candidate','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    b,bflags=trace(a.baseline)
    c,cflags=trace(a.candidate)
    all_kinds=b.keys() | c.keys()
    argv={k:dict(baseline=b[k].total(),candidate=c[k].total(),match=b[k]==c[k]) for k in sorted(all_kinds)}
    before,b_cmake=cmake(a.baseline)
    after,c_cmake=cmake(a.candidate)
    x,y=rpm(a.baseline),rpm(a.candidate)
    deps=(x==y and x.total()==117)
    tools={k:sha(a.baseline/ROOT/k)==sha(a.candidate/ROOT/k) for k in
           ('usr/bin/lld','usr/bin/clang-22','emul/usr/bin/lld','emul/usr/bin/clang-22')}
    lld_flags=Counter(o for t,o,x,y in cflags if t=='/usr/bin/ld.lld' and x==y==1)
    expected=Counter(EXPECTED)
    clean=not bflags and not b_cmake and all(
        o in EXPECTED and x==y==1 for _,o,x,y in cflags) and lld_flags==expected
    correct_cmake=before==after and Counter(c_cmake)==Counter((s,1,1) for s in EXPECTED)
    spec_dirs=[d/'source-repo/packaging' for d in (a.baseline,a.candidate)]
    hashes=[{p.name:sha(p) for p in d.iterdir() if p.name!='nnfw.spec'} for d in spec_dirs]
    same_source=hashes[0]==hashes[1]
    result=dict(pass_gate=all((deps,all(tools.values()),clean,correct_cmake,same_source,
                all(v['match'] for v in argv.values()))),argv=argv,
                installed_count=x.total(),installed_nevra_payload_identical=deps,
                exact_tool_sha_match=tools,modified_ld_lld_outputs=dict(lld_flags),
                injection_trace=cflags,cmake_link_recipe_count=len(before),
                normalized_cmake_link_recipes_match=correct_cmake,non_spec_input_hashes_match=same_source)
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='injection_trace'},sort_keys=True))

if __name__=='__main__':
    main()
