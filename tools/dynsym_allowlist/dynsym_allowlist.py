#!/usr/bin/env python3
"""Replay the established Tizen dynsym allowlist rules on frozen inputs."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ABI_PREFIXES = ('_ZGV', '_ZZ', '_ZTI', '_ZTS', '_ZTV', '_ZTT', '_ZTC')
DATA_TYPES = {'OBJECT', 'TLS', 'COMMON', 'NOTYPE'}
DATA_NUMBERS = {0, 1, 5, 6}
DYNAMIC_BINDINGS = {'GLOBAL', 'WEAK', 'UNIQUE', 'GNU_UNIQUE'}
VISIBILITY = {'DEFAULT', 'PROTECTED'}
SYMBOL = re.compile(r'^[ \t]*(\d+):[ \t]+[\da-fA-F]+[ \t]+\d+[ \t]+(\S+)[ \t]+(\S+)[ \t]+(\S+)[ \t]+(\S+)(?:[ \t]+(.*))?$', re.M)
CMAKE_PROBES = ('cmTC', 'CMake')
GRPC_C_PREFIXES = ('grpc_', 'gpr_', 'census', 'upb_', '_upb_', 'address_sorting_')
GRPC_CPP_PUBLIC = ('grpc::', 'grpc_event_engine::')
GRPC_CPP_METADATA = ('vtable for ', 'VTT for ', 'typeinfo for ', 'typeinfo name for ',
                     'guard variable for ', 'non-virtual thunk to ', 'virtual thunk to ',
                     'covariant return thunk to ')
G2_CPP_INFERENCE = re.compile(r'19InferenceEngineImpl|24InferenceEngineInterface')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def csv_rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def symrows(text):
    for ordinal, kind, bind, visible, idx, name in SYMBOL.findall(text):
        name = re.sub(r' \(\d+\)$', '', name.strip()).split('@', 1)[0]
        if name:
            yield int(ordinal), kind, bind, visible, idx, name


def tables(rows, bindings):
    required, defined = set(), {}
    for _, typ, bind, vis, section, name in rows:
        if bindings is not None and bind not in bindings:
            continue
        if section == 'UND':
            required.add(name)
        elif vis in VISIBILITY:
            defined[name] = typ
    return defined, required


def top_level_positions(text, separator):
    depth = 0
    for i, char in enumerate(text):
        if depth == 0 and char == separator:
            yield i
        if char in '<([{':
            depth += 1
        elif char in '>)]}':
            depth -= 1


def grpc_public(name, readable):
    """Match the original c++filt prefix rules using LLVM's display output."""
    # GNU omits the return type of the enclosing function of local RTTI.
    for mangled, display in (('_ZTIZ', 'typeinfo for '), ('_ZTSZ', 'typeinfo name for ')):
        if name.startswith(mangled) and readable.startswith(display):
            entity = readable[len(display):]
            args = next(top_level_positions(entity,'('),len(entity))
            spaces = list(top_level_positions(entity[:args],' '))
            if spaces:
                readable = display + entity[spaces[-1]+1:]
    # libstdc++ bits/invoke.h declares Return as template parameter one.
    # LLVM may display a nested lambda's substituted type in its place.
    if name.startswith('_ZSt13__invoke_implI'):
        _,marker,arguments=readable.partition(' std::__invoke_impl<')
        if marker and (end:=next(top_level_positions(arguments,','),None)) is not None:
            readable=arguments[:end]+marker+arguments
    return (name.startswith(GRPC_C_PREFIXES) or readable.startswith(GRPC_CPP_PUBLIC)
            or any(readable.startswith(prefix+scope) for prefix in GRPC_CPP_METADATA for scope in GRPC_CPP_PUBLIC))


def selected_elf(root, mode):
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        if mode == 'linked-elf-exclude-cmake' and path.name.startswith(CMAKE_PROBES):
            continue
        with path.open('rb') as stream:
            hdr = stream.read(20)
        if len(hdr) != 20 or not hdr.startswith(b'\x7fELF'):
            continue
        if mode == 'all-arm-elf':
            if hdr[4:6] == b'\x01\x01' and hdr[18:20] == b'\x28\x00':
                yield path
        elif hdr[16:18] in {b'\x02\x00', b'\x03\x00'}:
            yield path


class Evidence:
    def __init__(self):
        self.files = defaultdict(dict)

    def add(self, role, path, label=None):
        if path is None:
            raise ValueError(f'missing input for {role}')
        key = label if label is not None else path.name
        digest = sha(path)
        if key in self.files[role] and self.files[role][key] != digest:
            raise ValueError(f'conflicting input identity for {role}: {key}')
        self.files[role][key] = digest
        return digest

    def summary(self):
        return {role: dict(count=len(files), sha256=hashlib.sha256(
            json.dumps(files, sort_keys=True).encode()).hexdigest(), files=files)
                for role, files in self.files.items()}


class Allowlist:
    def __init__(self, args, config, evidence):
        self.a, self.cfg, self.evidence = args, config, evidence
        self.mode = config['consumers']['mode']
        self.policy = config['rules']
        self.bindings = {'GLOBAL', 'WEAK'} if self.mode == 'lld-trace' else (
            None if self.mode == 'all-arm-elf' else DYNAMIC_BINDINGS)
        self.target_results = []

    def scan(self, paths, role, root):
        for path in paths:
            self.evidence.add(role, path, str(path.relative_to(root)))
            yield path, list(symrows(self.readelf(path)))

    def readelf(self, path, *flags):
        return subprocess.check_output([self.a.readelf, '-W', *(flags or ('--dyn-syms',)), path],
                                       text=True, errors='backslashreplace')

    def path(self, rel):
        candidate = Path(rel.lstrip('/'))
        if '..' in candidate.parts:
            raise ValueError('target escapes its input root')
        return self.a.baseline_root/candidate

    def emit(self, target, definitions, reasons):
        names = set().union(*reasons.values())
        if not names or any(re.search(r'["\\\n]', name) for name in names):
            raise ValueError('map requires additional name quoting review')
        where = self.a.out/target
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text('{\n  global:\n' + ''.join(f'    "{name}";\n' for name in sorted(names))
                         + '  local: *;\n};\n', encoding='utf-8')
        (self.a.out/(target+'.rules.json')).write_text(json.dumps(
            {k: sorted(v) for k,v in reasons.items()}, sort_keys=True)+'\n')
        self.target_results.append(dict(target=target, rules={k:len(v) for k,v in reasons.items()},
                                        global_names=len(names), exported_local=len(set(definitions)-names),
                                        map_sha256=sha(where)))

    def entries(self, defined):
        names = set()
        for entry in self.cfg['entries']:
            if entry['name'] in defined or self.policy['image_collision']=='inference-pilot':
                names.add(entry['name'])
            elif not entry.get('optional'):
                raise ValueError('required loader entry is absent')
        return names

    def graph(self):
        if self.a.ninja is None:
            if self.cfg['consumers'].get('ninja'):
                raise ValueError('the original Ninja graph is required')
            return
        self.evidence.add('ninja', self.a.ninja)
        if self.cfg['consumers']['ninja']=='gyp':
            for path in sorted(self.a.ninja.parent.glob('obj/**/*.ninja')):
                self.evidence.add('ninja',path,str(path.relative_to(self.a.ninja.parent)))

    def indexed(self):
        self.evidence.add('frozen_image_index', self.a.image_index)
        with gzip.open(self.a.image_index,'rt') as stream:
            image = json.load(stream)
        image_imports, sites = set(), defaultdict(dict)
        for path, entry in image.items():
            image_imports.update(entry['imports'])
            if entry['scope']=='dso':
                for name, typ, *_ in entry['exports']:
                    sites[name].setdefault(path,set()).add(typ)
        package_imports, package_defs = set(), defaultdict(set)
        if self.mode != 'none':
            inputs = set(selected_elf(self.a.build_root,self.mode))
            if self.mode=='all-arm-elf':
                inputs.update(selected_elf(self.a.baseline_root,self.mode))
            for path in sorted(inputs):
                root = self.a.build_root if path.is_relative_to(self.a.build_root) else self.a.baseline_root
                role = 'build_elf' if root==self.a.build_root else 'payload_consumer'
                self.evidence.add(role,path,str(path.relative_to(root)))
                if self.mode=='all-arm-elf' and path.name==Path(self.cfg['targets'][0]['path']).name:
                    continue
                rows = list(symrows(self.readelf(path)))
                _, imports = tables(rows,self.bindings)
                package_imports.update(imports)
                if self.mode=='all-arm-elf':
                    # G-9 uses all symbol rows here, including conflicting types.
                    for _, typ, _, vis, ndx, name in rows:
                        if ndx!='UND' and vis in VISIBILITY:
                            package_defs[name].add(typ)
        archive_defs = defaultdict(set)
        if self.policy.get('archive_collision'):
            self.evidence.add('frozen_static_archive',self.a.archive)
            for _,typ,_,vis,ndx,name in symrows(self.readelf(self.a.archive,'--syms')):
                if ndx!='UND' and vis in VISIBILITY:
                    archive_defs[name].add(typ)
        for target in self.cfg['targets']:
            path = self.path(target['path'])
            self.evidence.add('target_elf',path,target['path'])
            defined, _ = tables(symrows(self.readelf(path)),self.bindings)
            own = target['image']
            entry = image[own]
            if self.evidence.add('image_target_elf',self.a.image_root/own.lstrip('/'),own)!=entry['sha256']:
                raise ValueError('image target and frozen G-2 index differ')
            mode = self.policy['image_collision']
            if mode=='inference-pilot':
                # G-3 retained the G-2 image name universe; Baseline is provenance.
                defined = {name: typ for name,typ,*_ in entry['exports']}
            if mode=='merge_provider_types' and sha(path)!=entry['sha256']:
                raise ValueError('G-9 filter identity changed')
            image_matches = set(defined) & image_imports
            build_matches = set(defined) & package_imports
            reasons = {'entry':self.entries(defined),'D2_image':image_matches,'D11':build_matches,
                       'D2_public':set(),'D13_image':set(),'D13_package':set(),'D13_archive':set()}
            for name,typ in defined.items():
                if self.policy['public_names'] in {'c-linkage','inference-public'} and not name.startswith('_Z'):
                    reasons['D2_public'].add(name)
                if self.policy['public_names']=='inference-public' and G2_CPP_INFERENCE.search(name):
                    reasons['D2_public'].add(name)
                outside = {p:kinds for p,kinds in sites[name].items() if p!=own}
                target_data = typ in DATA_TYPES or typ in DATA_NUMBERS or name.startswith(ABI_PREFIXES)
                if mode=='merge_provider_types':
                    target_data |= bool((package_defs[name]|archive_defs[name]) & DATA_TYPES)
                    target_data |= any(kinds & DATA_NUMBERS for kinds in outside.values())
                if target_data and outside:
                    reasons['D13_image'].add(name)
                if target_data and name in package_defs:
                    reasons['D13_package'].add(name)
                if target_data and name in archive_defs:
                    reasons['D13_archive'].add(name)
            self.emit(target['map'],defined,reasons)

    def grpc_image_collisions(self, names, installed):
        records = [x for x in csv_rows(self.a.inventory) if x['type']=='3' and x['path'] not in installed]
        self.evidence.add('image_inventory',self.a.inventory)

        def inspect(item):
            i,row = item
            path = self.a.image_root/str(i)
            digest = sha(path)
            if digest != row['sha256']:
                raise ValueError(f'D-13 image identity mismatch at record {i}')
            text = self.readelf(path,'-d','-l','--dyn-syms')
            dso = not (re.search(r'^\s*INTERP\s',text,re.M) and '(SONAME)' not in text)
            definitions,_ = tables(symrows(text),DYNAMIC_BINDINGS)
            return str(i),digest,(definitions.keys() & names if dso else set())

        hits = set()
        with ThreadPoolExecutor(max_workers=4) as pool:
            for index,digest,retained in pool.map(inspect,enumerate(records)):
                self.evidence.files['image_elf'][index]=digest
                hits.update(retained)
        return hits

    def grpc(self):
        target, = self.cfg['targets']
        installed = {'/'+n.lstrip('/') for n in target['paths']}
        provider_names, public_names = set(),set()
        definitions = defaultdict(dict)
        for path,rows in self.scan((self.path(n) for n in sorted(installed)), 'target_elf',self.a.baseline_root):
            ordinary,_ = tables(rows,self.bindings)
            provider_names.update(ordinary)
            pretty = {i:name for i,*_,name in symrows(self.readelf(path,'--dyn-syms','--demangle'))}
            for i,kind,bind,vis,idx,name in rows:
                if idx=='UND' or bind not in self.bindings or vis not in VISIBILITY:
                    continue
                if grpc_public(name,pretty[i]):
                    public_names.add(name)
            for _,kind,bind,vis,idx,name in rows:
                if idx!='UND' and bind in DYNAMIC_BINDINGS and vis in VISIBILITY:
                    definitions[name].setdefault(path.name,set()).add('COMMON' if idx=='COM' else kind)
        self.evidence.add('image_bindings',self.a.bindings)
        model = defaultdict(set)
        for row in csv_rows(self.a.bindings):
            model[row['consumer']].add(row['symbol'])
        for rel,names in sorted(model.items()):
            if rel in installed:
                path,root = self.path(rel),self.a.baseline_root
            else:
                root=self.a.consumer_root
                path=root/rel.lstrip('/')
            self.evidence.add('binding_consumer',path,rel)
            _,actual=tables(symrows(self.readelf(path)),self.bindings)
            if not names<=actual:
                raise ValueError('saved D-2 binding absent from consumer')
        bound=set().union(*model.values())
        self.evidence.add('lld_execve',self.a.trace)
        links=[]
        with self.a.trace.open(errors='replace') as stream:
            for line in stream:
                if 'execve("/usr/bin/ld.lld"' not in line or not line.rstrip().endswith('= 0'):
                    continue
                argv,_=json.JSONDecoder().raw_decode(line[line.index('[',line.index('execve(')):])
                name=argv[argv.index('-o')+1] if '-o' in argv else None
                links.append((name,argv))
        if len(links)!=self.cfg['consumers']['link_count']:
            raise ValueError('frozen gRPC link count changed')
        installed_basenames={Path(n).name for n in installed}
        extra={}
        for n,argv in links:
            if n and '-shared' in argv and Path(n).name not in installed_basenames:
                path=self.a.build_root/n
                self.evidence.add('build_only_dso',path,n)
                rows=list(symrows(self.readelf(path)))
                extra[n],_=tables(rows,self.bindings)
                for _,kind,bind,vis,idx,name in rows:
                    if idx!='UND' and bind in DYNAMIC_BINDINGS and vis in VISIBILITY:
                        definitions[name].setdefault(path.name,set()).add('COMMON' if idx=='COM' else kind)
        if not extra:
            raise ValueError('D-11 build-only DSO inputs are missing')
        extra_exports=set().union(*(x.keys() for x in extra.values()))
        provider_names.update(extra_exports)
        stems={Path(n).name.split('.so',1)[0][3:] for n in list(installed)+list(extra)}
        build_imports=set()
        for n,argv in links:
            path=self.a.build_root/n if n else None
            if path and path.is_file():
                self.evidence.add('build_elf',path,n)
                _, required=tables(symrows(self.readelf(path)),self.bindings)
                build_imports.update(required & provider_names)
            elif any((x.startswith('-l') and x[2:] in stems) or
                     any(Path(x).name.startswith('lib'+stem+ext) for stem in stems for ext in ('.so','.a'))
                     for x in argv):
                raise ValueError('missing trace output references a package provider')
        data={name for name,kinds in definitions.items() if name.startswith(ABI_PREFIXES)
              or any(types & DATA_TYPES for types in kinds.values())}
        self.emit(target['map'],provider_names,dict(entry=set(),D2_image=bound,D2_public=public_names,
                  D11_exports=extra_exports,D11=build_imports,
                  D13_package={name for name in data if len(definitions[name])>=2},
                  D13_image=self.grpc_image_collisions(data,installed)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('config','baseline-root','image-root','out'):
        p.add_argument('--'+name,type=Path,required=True)
    for name in ('build-root','image-index','inventory','trace','bindings','consumer-root','archive','ninja'):
        p.add_argument('--'+name,type=Path)
    p.add_argument('--readelf',default='llvm-readelf')
    a=p.parse_args()
    invoked=shutil.which(a.readelf)
    if invoked is None:
        raise ValueError('llvm-readelf was not found')
    # LLVM selects GNU readelf output from argv[0], even when this is a symlink.
    a.readelf=Path(invoked).absolute()
    if not a.baseline_root.is_dir() or not a.image_root.is_dir():
        raise ValueError('Baseline and image inputs must be local directories')
    cfg=json.loads(a.config.read_text())
    if set(cfg)!= {'targets','entries','consumers','rules'}:
        raise ValueError('unexpected config fields')
    for entry in cfg['entries']:
        if not entry.get('source') or not entry.get('line'):
            raise ValueError('loader entry lacks source evidence')
    a.out.mkdir(parents=True,exist_ok=False)
    evidence=Evidence()
    evidence.add('config',a.config)
    tool=Allowlist(a,cfg,evidence)
    tool.graph()
    if tool.mode=='lld-trace':
        tool.grpc()
    else:
        tool.indexed()
    summary=dict(tool_sha256=sha(Path(__file__)),llvm_readelf_path=str(a.readelf),
                 llvm_readelf_sha256=sha(a.readelf),inputs=evidence.summary(),targets=tool.target_results)
    (a.out/'summary.json').write_text(json.dumps(summary,sort_keys=True,indent=2)+'\n')


if __name__=='__main__':
    main()
