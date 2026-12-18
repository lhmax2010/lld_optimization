#!/usr/bin/env python3
"""Compare G-6 original payload to the publication and archive desc_gentool evidence."""
import argparse
import ast
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
BUILD = 'home/abuild/rpmbuild/BUILD/webapi-plugins-2.92'
MODULES = 'usr/lib/tizen-extensions-crosswalk/common'
EXEC = re.compile(r'execve\(("(?:[^"\\]|\\.)*"), (\[.*?\]), .*\) += 0$')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def trace(path):
    pending={}
    for line in path.open(errors='replace'):
        pid,text=line.rstrip().split(maxsplit=1)
        if 'execve(' in text and text.endswith('<unfinished ...>'):
            pending[pid]=text.removesuffix(' <unfinished ...>')
            continue
        if text.startswith('<... execve resumed>') and pid in pending:
            text=pending.pop(pid)+text.removeprefix('<... execve resumed>')
        m=EXEC.search(text)
        if m:
            yield ast.literal_eval(m[1]),ast.literal_eval(m[2])


def elf_inventory(root):
    result={}
    for f in root.rglob('*'):
        if f.is_symlink() or not f.is_file():
            continue
        with f.open('rb') as stream:
            if stream.read(4)==b'\x7fELF':
                result[str(f.relative_to(root))]=f
    return result


def section_hashes(path):
    t=subprocess.check_output(['readelf','-SW',path],text=True)
    blob=path.read_bytes()
    result={}
    for m in re.finditer(r'^\s*\[\s*\d+\]\s+(\.\S+)\s+(\S+)\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)',t,re.M):
        if m[2]!='NOBITS':
            start,size=int(m[3],16),int(m[4],16)
            result[m[1]]=hashlib.sha256(blob[start:start+size]).hexdigest()
    return result


def write_csv(path,rows):
    with path.open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def main():
    p=argparse.ArgumentParser()
    for key in ('published','built','attempt','archive','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    original,created=elf_inventory(a.published),elf_inventory(a.built)
    compared=[]
    for name in sorted(original.keys()|created.keys()):
        x,y=original.get(name),created.get(name)
        b,c=sha(x) if x else '',sha(y) if y else ''
        delta=[]
        if x and y and b!=c:
            before,after=section_hashes(x),section_hashes(y)
            delta=[s for s in sorted(before.keys()|after.keys()) if before.get(s)!=after.get(s)]
        compared.append(dict(elf=name,published_sha256=b,baseline_sha256=c,
                             equal=bool(b) and b==c,changed_sections=';'.join(delta)))
    write_csv(a.output/'baseline-elf.csv',compared)
    a.archive.mkdir(parents=True,exist_ok=True)
    logs=a.attempt/'logs'
    root=a.attempt/ROOT
    actual=Counter()
    toolchains=Counter()
    desc_calls=[]
    for path,args in trace(logs/'execve.log'):
        exe=Path(path).name
        if exe in {'ld.lld','lld','ld','ld.bfd','ld.gold'} or 'clang' in exe:
            # Keep guest command names without exporting the private trace.
            toolchains[path]+=1
        if exe in {'ld.lld','lld','ld','ld.bfd','ld.gold'} and '-o' in args:
            out=Path(args[args.index('-o')+1]).name
            if out in {Path(key).name for key in original}:
                actual[exe,out]+=1
        if exe=='desc_gentool':
            desc_calls.append(args)
    tooling={x:sha(root/x) for x in ('usr/bin/clang-22','emul/usr/bin/clang-22','usr/bin/lld','emul/usr/bin/lld')}
    description=a.built/MODULES/'plugins.json'
    staged=root/BUILD/'plugins.json'
    tool=root/BUILD/'out/bin_common/desc_gentool'
    descriptions=dict(
        input_count=len(created),map_args=desc_calls,tool_sha256=sha(tool),
        build_desc_sha256=sha(staged),packaged_desc_sha256=sha(description),
        placed_desc_matches_generated=sha(staged)==sha(description))
    shutil.copy2(tool,a.archive/'desc_gentool')
    shutil.copy2(staged,a.archive/'plugins.json')
    (a.archive/'desc-argv.json').write_text(json.dumps(desc_calls,indent=2)+'\n')
    # Archive the exact unmodified DSO inputs without creating new copies.
    modules=a.archive/'generated-descriptor-inputs'
    modules.mkdir(exist_ok=True)
    for name,path in created.items():
        dest=modules/Path(name).name
        if not dest.exists():
            dest.hardlink_to(path)
    summary=dict(exit=int((logs/'exit-code.txt').read_text()),published_elf=len(original),built_elf=len(created),
                 byte_matches=sum(r['equal'] for r in compared),
                 tracked_solink_invocations=dict((f'{k[0]}:{k[1]}',v) for k,v in actual.items()),
                 trace_sha256=sha(logs/'execve.log'),build_log_sha256=sha(logs/'build.log'),
                 linker_binary_sha256=tooling,tool_exec_counts=dict(toolchains),desc_gentool=descriptions)
    (a.output/'baseline-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k not in ('tracked_solink_invocations','tool_exec_counts')},
                     sort_keys=True))
    for row in compared:
        if not row['equal']:
            print(row['elf'],row['changed_sections'])


if __name__=='__main__':
    main()
