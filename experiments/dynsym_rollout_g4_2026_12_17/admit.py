#!/usr/bin/env python3
"""Compare all installed nnfw runtime ELF against the pinned publication."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

FINALS = re.compile(r'lib(?:backend_(?:cpu|ruy|train)|onert_core|neuralnetworks|nnfw-dev)\.so')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def elf_files(root):
    result={}
    for folder in root.iterdir():
        if not folder.is_dir():
            continue
        for obj in folder.rglob('*'):
            if obj.is_symlink() or not obj.is_file():
                continue
            with obj.open('rb') as f:
                if f.read(4)==b'\x7fELF':
                    result[str(obj.relative_to(root))]=obj
    return result


def sections(path):
    output=subprocess.check_output(['readelf','-SW',path],text=True)
    result={}
    for line in output.splitlines():
        m=re.match(r'^\s*\[\s*\d+\]\s+(\.\S+)\s+(\S+)\s+[0-9a-f]+\s+([0-9a-f]+)\s+([0-9a-f]+)',line)
        if m and m[2]!='NOBITS':
            with path.open('rb') as stream:
                stream.seek(int(m[3],16))
                result[m[1]]=hashlib.sha256(stream.read(int(m[4],16))).hexdigest()
    return result


def main():
    p=argparse.ArgumentParser()
    for key in ('published','baseline','attempt','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    published,built=elf_files(a.published),elf_files(a.baseline)
    rows=[]
    for name in sorted(published.keys() | built.keys()):
        x,y=published.get(name),built.get(name)
        left,right=(sha(z) if z else '' for z in (x,y))
        changes=[]
        if left!=right and x and y:
            xsec,ysec=sections(x),sections(y)
            changes=[k for k in sorted(xsec.keys() | ysec.keys()) if xsec.get(k)!=ysec.get(k)]
        rows.append(dict(elf=name,published_bytes=x.stat().st_size if x else '',
                         baseline_bytes=y.stat().st_size if y else '',
                         published_sha256=left,baseline_sha256=right,
                         identical=bool(left) and left==right,changed_section_contents=';'.join(changes)))
    with (a.output/'baseline-elf-admission.csv').open('w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    logs=a.attempt/'logs'
    tools=Counter()
    final=Counter()
    for line in (logs/'execve.log').open(errors='replace'):
        match=re.search(r'\bexecve\("([^"]+)"',line)
        if not match or not line.rstrip().endswith('= 0'):
            continue
        tool=match[1]
        if re.fullmatch(r'(?:.*-)?(?:ld(?:\.lld|\.bfd|\.gold)?|lld|clang(?:\+\+|-\d+)?)',
                        tool.rsplit('/',1)[-1]):
            tools[tool]+=1
            if tool.endswith('/ld.lld'):
                out=re.search(r'"-o", "([^"]+)"',line)
                if out and FINALS.fullmatch(Path(out[1]).name):
                    final[Path(out[1]).name]+=1
    root=a.attempt/'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
    hashes={k:sha(root/k) for k in ('usr/bin/lld','usr/bin/clang-22','emul/usr/bin/lld','emul/usr/bin/clang-22')}
    result=dict(exit_code=int((logs/'exit-code.txt').read_text()),published_elf=len(published),baseline_elf=len(built),
                elf_byte_matches=sum(row['identical'] for row in rows),tools=dict(tools),
                final_lld_targets=dict(final),tool_sha256=hashes,
                trace_sha256=sha(logs/'execve.log'),build_log_sha256=sha(logs/'build.log'))
    (a.output/'baseline-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))
    for row in rows:
        if not row['identical']:
            print(row['elf'],row['published_bytes'],row['baseline_bytes'],row['changed_section_contents'])

if __name__=='__main__':
    main()
