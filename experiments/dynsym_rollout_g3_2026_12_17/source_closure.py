#!/usr/bin/env python3
"""Check the shipped interface loader calls against the G-2 allowlist."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re

DLOPEN = re.compile(r'\bdlopen\s*\(')
DLSYM = re.compile(r'\b(?:dlsym|dlvsym)\s*\(')
LITERAL = re.compile(r'\s*mBackendModule\s*,\s*"([^"\\]+)"\s*\)')
POLICY = re.compile(r'version.script|fvisibility|visibility_preset|visibility_inlines_hidden',re.I)
TARGETS = re.compile(r'\b(add_library|add_executable|add_test|add_subdirectory|include)\s*\(([^\n]*)',re.I)
PILOT = '/usr/lib/libinference-engine-tflite.so'

def main():
    p=argparse.ArgumentParser()
    for key in ('interface','backend','index','g2-allowlist','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    allow={r['name'] for r in csv.DictReader(a.g2_allowlist.open()) if r['decision']=='RETAIN'}
    index=json.load(gzip.open(a.index,'rt'))
    exports={x[0] for x in index[PILOT]['exports']}
    lookups=[]
    open_calls=[]
    for path in sorted(a.interface.rglob('*')):
        if path.suffix not in {'.cpp','.cc','.c','.h','.hpp'} or not path.is_file():
            continue
        src=path.read_text()
        stripped=re.sub(r'/\*.*?\*/|//[^\n]*',lambda match:re.sub(r'[^\n]',' ',match[0]),src,flags=re.S)
        for m in DLSYM.finditer(stripped):
            name=LITERAL.match(stripped,m.end())
            literal=name[1] if name else 'UNRESOLVED'
            lookups.append(dict(file=str(path.relative_to(a.interface)),line=src.count('\n',0,m.start())+1,
                                name=literal,in_g2_allowlist=literal in allow,in_image_exports=literal in exports))
        for m in DLOPEN.finditer(stripped):
            open_calls.append(dict(file=str(path.relative_to(a.interface)),line=src.count('\n',0,m.start())+1))
    recipes={}
    backend_lookup=[]
    for path in sorted(a.backend.rglob('*')):
        if path.is_file() and path.suffix in {'.cpp','.cc','.c','.h','.hpp'}:
            text=path.read_text()
            backend_lookup.extend(dict(file=str(path.relative_to(a.backend)), line=text.count('\n',0,m.start())+1)
                                  for m in DLSYM.finditer(text))
        if path.is_file() and (path.name=='CMakeLists.txt' or path.suffix in {'.cmake','.spec'}):
            data=path.read_bytes()
            text=data.decode()
            recipes[str(path.relative_to(a.backend))]=dict(
                sha256=hashlib.sha256(data).hexdigest(),
                policy_hits=len(POLICY.findall(text)),
                targets=[f'{n.lower()}({args}' for n,args in TARGETS.findall(text)])
    result=dict(
        status='PASS' if lookups and all(r['in_g2_allowlist'] and r['in_image_exports'] for r in lookups) else 'STOP',
        exports_checked=len(exports),
        lookups=lookups,
        open_calls=open_calls,
        backend_lookup_calls=backend_lookup,
        image_direct_dso_users=sum(Path(PILOT).name in row['needed'] for row in index.values()),
        image_lookup_literal_hits=sorted(path for path,row in index.items()
                                         if row['lookup_apis'] and Path(PILOT).name in row['literals']),
        recipes=recipes,
    )
    (a.output/'source-closure.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,indent=2,sort_keys=True))

if __name__=='__main__':
    main()
