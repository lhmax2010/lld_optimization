#!/usr/bin/env python3
"""Create target-only version maps from actual image and Baseline build consumers."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess

TARGETS = ('cpu','ruy','train')
FACTORIES = {'onert_backend_create','onert_backend_destroy'}
PREFIXES = ('_ZGV','_ZZ','_ZTI','_ZTS','_ZTV','_ZTT','_ZTC')
SYM = re.compile(r'^\s*\d+:\s+[0-9a-f]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)')


def symbols(path):
    image = subprocess.check_output(['readelf','--dyn-syms','--wide',path],text=True)
    required=set()
    defined={}
    for line in image.splitlines():
        m=SYM.match(line)
        if not m or m[2] not in {'GLOBAL','WEAK','UNIQUE'}:
            continue
        name=m[5].split('@')[0]
        if m[4]=='UND':
            required.add(name)
        elif m[3] in {'DEFAULT','PROTECTED'}:
            defined[name]=m[1]
    return defined,required


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    p=argparse.ArgumentParser()
    for arg in ('baseline','build','index','spec','destination','output'):
        p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args()
    source=a.spec.read_text()
    anchor='# runtime build\n'
    assert source.count(anchor)==1
    index=json.load(gzip.open(a.index,'rt'))
    exports=defaultdict(set)
    imported=set()
    for path,row in index.items():
        imported.update(row['imports'])
        if row['scope']=='dso':
            for sym,_,_,_ in row['exports']:
                exports[sym].add(path)
    staged=a.baseline/'nnfw-1.28.0-1/usr/lib/nnfw/backend'
    all_build_inputs=set()
    build_elf=[]
    for path in sorted(a.build.rglob('*')):
        if path.is_symlink() or not path.is_file() or path.name.startswith(('cmTC','CMake')):
            continue
        with path.open('rb') as f:
            elf=f.read(4)==b'\x7fELF'
        if not elf:
            continue
        # Read the final linked objects only, including build-only tools.
        kind=path.read_bytes()[16:18]
        if kind not in {b'\x02\x00',b'\x03\x00'}:
            continue
        _,lookups=symbols(path)
        all_build_inputs.update(lookups)
        build_elf.append(str(path.relative_to(a.build)))
    summary={}
    fragments=[]
    for target in TARGETS:
        path=staged/f'libbackend_{target}.so'
        defined,_=symbols(path)
        assert FACTORIES<=defined.keys()
        name_to_scope=f'/usr/lib/nnfw/backend/{path.name}'
        consumers=set(defined)&(imported | all_build_inputs)
        nonfunctions={name for name,kind in defined.items()
                      if (kind in {'OBJECT','TLS','COMMON','NOTYPE'} or name.startswith(PREFIXES))
                      and exports[name]-{name_to_scope}}
        local=FACTORIES | consumers | nonfunctions
        assert all(re.fullmatch(r'[A-Za-z0-9_.$]+',x) for x in local)
        mp='{\n  global:\n'+''.join(f'    "{sym}";\n' for sym in sorted(local))+'  local: *;\n};\n'
        rel=f'runtime/onert/backend/{target}'
        # The spec writes the map under the build copy only, next to its target recipe.
        line=(
            f'target_link_options(onert_backend_{target} PRIVATE\n'
            '  "LINKER:--version-script=${CMAKE_CURRENT_SOURCE_DIR}/g4-exports.map"\n'
            '  "LINKER:--undefined-version")\n'
        )
        fragments.append(
            f"cat > {rel}/g4-exports.map <<'G4_EXPORTS'\n{mp}G4_EXPORTS\n"
            f"cat > {rel}/g4-link-options.inc <<'G4_TARGET'\n{line}G4_TARGET\n"
            f"sed -i '/^add_library(/r {rel}/g4-link-options.inc' {rel}/CMakeLists.txt\n"
        )
        summary[target]=dict(exported_names=len(defined),retained_names=len(local),
                             direct_image_or_build_import_names=len(consumers),
                             multi_provider_nonfunctions=len(nonfunctions),sha256=sha(mp))
    cand=source.replace(anchor, ''.join(fragments)+'\n'+anchor)
    a.destination.write_text(cand)
    result=dict(targets=summary,baseline_spec_sha256=sha(source),candidate_spec_sha256=sha(cand),
                build_elf_inputs=build_elf)
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,sort_keys=True))

if __name__=='__main__':
    main()
