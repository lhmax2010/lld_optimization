#!/usr/bin/env python3
"""Render the spec-only Ninja edit using the published graph and Baseline objects."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess

SYMBOL=re.compile(r'^\s*\d+:\s+[a-f0-9]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)')
ABI_PREFIXES=('_ZGV','_ZZ','_ZTI','_ZTS','_ZTV','_ZTT','_ZTC')


def symbols(path):
    text=subprocess.check_output(['readelf','-Ws','--dyn-syms',path],text=True)
    exports={}
    imports=set()
    for line in text.splitlines():
        if line.startswith("Symbol table '.symtab'"):
            break
        match=SYMBOL.match(line)
        if not match or match[2] not in {'GLOBAL','WEAK','UNIQUE'}:
            continue
        name=match[5].split('@')[0]
        if match[4]=='UND':
            imports.add(name)
        elif match[3] in {'DEFAULT','PROTECTED'}:
            exports[name]=match[1]
    return exports,imports


def main():
    p=argparse.ArgumentParser()
    for k in ('leaf-list','index','module-dir','build-dir','original-spec','spec','summary'):
        p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    targets=a.leaf_list.read_text().splitlines()
    assert len(set(targets))==len(targets)==40
    image=json.load(gzip.open(a.index,'rt'))
    definitions=defaultdict(set)
    imported=set()
    for name,record in image.items():
        imported.update(record['imports'])
        if record['scope']=='dso':
            for sym,*_ in record['exports']:
                definitions[sym].add(name)
    build_elf=[]
    for f in sorted(a.build_dir.rglob('*')):
        if f.is_symlink() or not f.is_file():
            continue
        with f.open('rb') as stream:
            header=stream.read(20)
        if not header.startswith(b'\x7fELF') or header[16:18] not in {b'\x02\x00',b'\x03\x00'}:
            continue
        _,names=symbols(f)
        imported.update(names)
        build_elf.append(str(f.relative_to(a.build_dir)))
    maps,names={},{}
    for target in targets:
        path=a.module_dir/target
        defined,_=symbols(path)
        own=f'/usr/lib/tizen-extensions-crosswalk/common/{target}'
        assert 'XW_Initialize' in defined
        keep={'XW_Initialize'} | (imported & defined.keys())
        for name,kind in defined.items():
            if not name.startswith('_Z') or ((kind in {'OBJECT','COMMON','NOTYPE','TLS'}
                    or name.startswith(ABI_PREFIXES)) and definitions[name]-{own}):
                keep.add(name)
        assert all(re.fullmatch(r'[A-Za-z0-9_.$]+',name) for name in keep)
        version='{\n  global:\n'+''.join(f'    "{n}";\n' for n in sorted(keep))+'  local: *;\n};\n'
        maps[target]=version
        names[target]=dict(retained=len(keep),exported=len(defined),
                           map_sha256=hashlib.sha256(version.encode()).hexdigest())
    original=a.original_spec.read_text()
    anchor='./tools/gyp/gyp $GYP_OPTIONS src/tizen-wrt.gyp\n'
    assert original.count(anchor)==2
    editor=Path(__file__).with_name('ninja_leaf_edges.py').read_text()
    # The heredoc is expanded by RPM, so escape literal percent characters.
    editor=(editor+'\nprint(edit_edges(Path("out/Default").resolve(), '+repr(maps)+'))\n').replace('%','%%')
    rendered=original.replace(anchor,anchor+"python3 - <<'G6_NINJA_EDGE_EDIT'\n"+editor+'G6_NINJA_EDGE_EDIT\n',1)
    a.spec.write_text(rendered)
    data=dict(targets=names,build_linked_elf=build_elf,source_diff_scope='common post-GYP spec heredoc',
              spec_sha256=hashlib.sha256(rendered.encode()).hexdigest())
    a.summary.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    print('maps',len(maps),'build linked ELF',len(build_elf))


if __name__=='__main__':
    main()
