"""Target-level Ninja edit for the common profile, embedded by render_candidate.py."""
import re
from pathlib import Path


def assign(line, name):
    match=re.fullmatch(r'\s*'+name+r'\s*=\s*(.*)',line)
    return match[1] if match else None


def edit_edges(root, maps):
    modified={}
    drafts={}
    for path in sorted(root.rglob('*.ninja')):
        if path.is_symlink():
            continue
        original=path.read_text()
        lines=original.splitlines(keepends=True)
        ldflags=None
        output=[]
        cursor=0
        while cursor<len(lines):
            start=cursor
            logical=lines[cursor].rstrip('\n')
            cursor+=1
            while logical.endswith('$'):
                if cursor>=len(lines):
                    raise RuntimeError('unterminated Ninja continuation')
                logical=logical[:-1]+lines[cursor].strip()
                cursor+=1
            output.extend(lines[start:cursor])
            if logical.startswith('ldflags '):
                ldflags=assign(logical,'ldflags')
            if not logical.startswith('build '):
                continue
            m=re.fullmatch(r'build (.+?):\s+solink_module(?:\s.*)?',logical)
            if not m:
                continue
            selected=[Path(x).name for x in m[1].split() if Path(x).name in maps]
            if not selected:
                continue
            if len(selected)!=1:
                raise RuntimeError('multiple selected ELF outputs on one Ninja edge')
            name=selected[0]
            bindings=[]
            while cursor<len(lines) and lines[cursor].startswith((' ','\t')):
                bindings.append(lines[cursor])
                cursor+=1
            if name in modified or ldflags is None:
                raise RuntimeError('ambiguous link edge or unresolved target ldflags: '+name)
            lib=[assign(line.rstrip('\n'),'lib') for line in bindings]
            values=[x for x in lib if x is not None]
            if len(values)!=1 or Path(values[0]).name!=name:
                raise RuntimeError('unexpected output binding for '+name)
            if any(assign(line.rstrip('\n'),'ldflags') is not None for line in bindings):
                raise RuntimeError('existing link-specific ldflags for '+name)
            destination=root/'g6-maps'/f'{name}.map'
            if any(ch.isspace() or ch in '$:' for ch in str(destination.resolve())):
                raise RuntimeError('map path must not require Ninja/shell escaping')
            output.extend(bindings)
            output.append(f'  ldflags = {ldflags} -Wl,--version-script={destination.resolve()} -Wl,--undefined-version\n')
            modified[name]=str(path.relative_to(root))
        if original!=''.join(output):
            drafts[path]=''.join(output)
    if set(modified)!=set(maps):
        raise RuntimeError('expected exactly the selected 40 module edges: '+str(sorted(set(maps)-set(modified))))
    (root/'g6-maps').mkdir()
    for name,text in sorted(maps.items()):
        (root/'g6-maps'/f'{name}.map').write_text(text)
    for path,text in drafts.items():
        path.write_text(text)
    return modified
