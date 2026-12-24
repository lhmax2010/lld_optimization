#!/usr/bin/env python3
"""Measure symbol and class ABI boundaries against frozen K-1 image evidence."""
import argparse
from collections import Counter, defaultdict, deque
import csv
import gzip
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
w1 = runpy.run_path(str(ROOT/'experiments/chromium_w1_2026_12_23/w1-audit.py'))
csv_out = w1['k1']['inputs']['save_csv']
json_out = w1['k1']['inputs']['save_json']
TAGS = re.compile(r'^0x[0-9a-f]+:(\s*)DW_TAG_(\w+)')
NAME = re.compile(r'DW_AT_name\s+\("(.*)"\)')
TYPE = re.compile(r'DW_AT_type\s+\(0x[0-9a-f]+\s+"(.*)"\)')


def csv_rows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def classkey(name):
    return re.sub(r'\s+','',name.removeprefix('::'))


def vt_names(names):
    names = sorted(set(names))
    if not names:
        return {}
    result = subprocess.run(['c++filt'], input='\n'.join(names)+'\n',
                            capture_output=True,text=True,check=True)
    return {s:d.removeprefix('vtable for ').removeprefix('typeinfo for ')
            for s,d in zip(names,result.stdout.splitlines())}


def dwarf_edges(tool, path, wanted):
    """Match retained DWARF class/inheritance DIEs to named image vtables."""
    stack, seen, edges = [], set(), set()
    counts = Counter()
    with subprocess.Popen([tool,'--debug-info',str(path)],stdout=subprocess.PIPE,
                          text=True,encoding='utf-8',errors='replace') as proc:
        for line in proc.stdout:
            if m := TAGS.match(line):
                depth, kind = len(m[1]), m[2]
                while stack and stack[-1]['depth'] >= depth:
                    stack.pop()
                stack.append(dict(depth=depth,kind=kind,name=''))
                if kind in ('class_type','structure_type','inheritance'):
                    counts[kind] += 1
            if not stack:
                continue
            current=stack[-1]
            if current['kind'] in ('class_type','structure_type','namespace') and (m:=NAME.search(line)):
                current['name'] = m[1]
                if current['kind'] != 'namespace':
                    name = classkey('::'.join(e['name'] for e in stack if e['name']))
                    if name in wanted:
                        seen.add(name)
            if current['kind'] == 'inheritance' and (m:=TYPE.search(line)):
                child=classkey('::'.join(e['name'] for e in stack[:-1] if e['name']))
                if child in wanted:
                    edges.add((child,classkey(m[1])))
        if proc.wait():
            raise ValueError('DWARF scan did not complete')
    return seen,edges,counts


def rtti_edges(elf, debug_syms, segments):
    # A typeinfo object's first dynamic word identifies its Itanium ABI class.
    # For __si_class_type_info the next field after the name is its direct
    # base pointer. __vmi_class_type_info stores an array after flags/count.
    objects={addr:(name,size) for addr,size,_,sec,name in debug_syms
             if sec and addr and size>=8 and name.startswith('_ZTI')
             and not name.endswith('.rtti_proxy')}
    dyn=list(w1['arm_symbols'](elf,'.dynsym'))
    targets={}
    for where,kind,sym,_ in w1['dynamic_relocations'](elf):
        if kind in (2,23):
            targets[where]=(kind,sym)
    def word(addr):
        for s in segments:
            i=addr-s['vaddr']
            if 0 <= i <= s['filesz']-4:
                return elf.unpack('I',s['offset']+i)[0]
        return 0
    def name(addr):
        kind,sym=targets.get(addr,(0,0))
        if kind==2 and sym:
            return dyn[sym][4]
        if kind==23:
            return objects.get(word(addr),('',0))[0]
        return ''
    edges=set(); parsed=set()
    for addr,(derived,size) in objects.items():
        constructor=name(addr)
        if '__si_class_type_info' in constructor and size>=12:
            parsed.add(derived)
            if base:=name(addr+8):
                edges.add((derived,base))
        elif '__vmi_class_type_info' in constructor and size>=16:
            count=word(addr+12)
            if count <= (size-16)//8:
                parsed.add(derived)
                for i in range(count):
                    if base:=name(addr+16+8*i):
                        edges.add((derived,base))
        elif '__class_type_info' in constructor:
            parsed.add(derived)
    return edges, parsed


def image_lookup(facts):
    by_name=defaultdict(list)
    defs={}
    for path,row in facts.items():
        if not row['exports']:
            continue
        defs[path]={tuple(pair) for pair in row['exports']}
        for label in {row['soname'],*(Path(a).name for a in row['aliases'])}-{''}:
            by_name[label].append(path)
    cache={}
    def closure(path):
        if path in cache:return cache[path]
        queue=deque(facts[path]['needed'])
        seen=set();covered=set()
        while queue:
            item=queue.popleft()
            if item in seen:continue
            seen.add(item)
            options=by_name[Path(item).name]
            for dst in options:
                if dst not in covered:
                    covered.add(dst)
                    queue.extend(facts[dst]['needed'])
        cache[path]=covered
        return covered
    return by_name,defs,closure


def imports_and_consumers(path,facts,owners,lookup):
    names,defs,closure=lookup
    deps=closure(path)
    external=[]
    def match(elf,name,ver):
        return (name,ver) in defs[elf] if ver else any(n==name for n,v in defs[elf])
    for name,ver,soname in facts[path]['imports']:
        if not name.startswith(('_ZTV','_ZTI')):continue
        options=sorted(x for x in deps if match(x,name,ver)
                       and (not soname or x in names[soname]))
        provider='|'.join(Path(x).name for x in options) or soname or 'UNRESOLVED'
        group=('libstdc++/CXXABI' if provider.startswith('libstdc++') or
               ver.startswith(('GLIBCXX','CXXABI')) else 'ICU' if
               provider.startswith('libicu') else 'other')
        external.append(dict(symbol=name,version=ver,provider=provider,group=group,
                             provider_match='unique' if len(options)==1 else 'ambiguous' if options else 'missing'))
    exports={(n,v) for n,v in facts[path]['exports'] if n.startswith(('_ZTV','_ZTI'))}
    consumers=[]
    for user,f in facts.items():
        if owners.get(user)=='chromium-efl' or not exports:
            continue
        matches={name for name,version,_ in f['imports'] if
                 name.startswith(('_ZTV','_ZTI')) and any(n==name and (not version or version==ver) for n,ver in exports)}
        if matches and path in closure(user):
            consumers.append(dict(consumer=user,source_package=owners.get(user,'UNKNOWN'),
                                  matched_names=len(matches)))
    return external,exports,consumers


def page_bound(path):
    rows=csv_rows(path)
    only=[r for r in rows if r['vtable_typeinfo_only']=='True']
    retained=[r for r in only if int(r['typeinfo'])]
    removable=len(only)-len(retained)
    return dict(total_static_pages=len(rows),w1_eligible_pages=len(only),
                with_RTTI_object_writes=len(retained),A_upper_pages=removable,
                A_upper_bytes=removable*4096,B='INCOMPATIBLE_GLOBAL_SWITCH')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('w1-scratch','facts','k1-elf','pages','output','dwarfdump'):
        p.add_argument(f'--{n}',type=Path,required=True)
    a=p.parse_args()
    with gzip.open(a.facts,'rt') as f:facts=json.load(f)
    owners={r['path']:r['source_package'] for r in csv_rows(a.k1_elf)}
    index={Path(r['path']).name:r for r in csv_rows(a.k1_elf)
           if r['source_package']=='chromium-efl'}
    lookup=image_lookup(facts)
    rolled={}
    for lib in w1['NAMES']:
        receipt=index[lib]
        binary=a.w1_scratch/lib
        debug,=list((a.w1_scratch/'debug').rglob(lib+'.debug'))
        assert w1['sha256'](binary)==receipt['sha256']
        ext,exports,consumers=imports_and_consumers(receipt['path'],facts,owners,lookup)
        external_names={r['symbol'] for r in ext}
        with w1['mapped'](binary) as elf,w1['mapped'](debug) as dbg:
            identity=w1['match'](elf,dbg)
            _,segments,_,_=w1['k1']['headers'](elf,32)
            symbols=list(w1['arm_symbols'](dbg,'.symtab'))
            vtables=defaultdict(list)
            for addr,size,_,sec,name in symbols:
                if addr and size and sec and name.startswith('_ZTV'):
                    vtables[name].append((addr,size))
            edges,parsed=rtti_edges(elf,symbols,segments)
        dem=vt_names(external_names|vtables.keys()|{n for edge in edges for n in edge})
        classes={classkey(dem[n]):n for n in vtables}
        outside={classkey(dem[n]) for n in external_names}
        candidates=defaultdict(set)
        for derived,base in edges:
            child=classkey(dem[derived]);parent=classkey(dem[base])
            if child in classes and parent in outside:
                candidates[child].add((parent,'RTTI'))
        if lib=='libchromium-impl.so':
            seen,dew,counts=dwarf_edges(str(a.dwarfdump),debug,classes.keys())
            for child,parent in dew:
                if parent in outside:
                    candidates[child].add((parent,'DWARF'))
        else:
            seen,counts=set(),{}
        pages=set()
        details=[]
        for child,bases in sorted(candidates.items()):
            addresses=vtables[classes[child]]
            touched={p for addr,size in addresses for p in range(addr//4096,(addr+size-1)//4096+1)}
            pages.update(touched)
            details.append(dict(derived=child,base_types=sorted(bases),vtable_pages=len(touched)))
        rolled[lib]=dict(identity=identity, import_groups=Counter(r['group'] for r in ext),
            import_types={g:dict(Counter(r['symbol'][:4] for r in ext if r['group']==g))
                          for g in ('libstdc++/CXXABI','ICU','other')},
            imports=ext,export_types=Counter(n[:4] for n,_ in exports),
            consumers=consumers, imported_base_classes_proven=len(candidates),
            imported_base_vtable_pages=len(pages), imported_base_evidence=details,
            local_vtable_symbol_names=len(vtables), dwarf_vtable_classes_seen=len(seen),
            dwarf_type_counts=counts, rtti_types_parsed=len(parsed),
            coverage='lower bound; non-RTTI vtables with no inheriting DWARF remain unknown')
        print(lib,rolled[lib]['import_groups'],len(candidates),len(pages),dict(counts),flush=True)
    json_out(a.output/'v0-boundaries.json',rolled)
    json_out(a.output/'v0-page-bounds.json',page_bound(a.pages))


if __name__=='__main__':
    main()
