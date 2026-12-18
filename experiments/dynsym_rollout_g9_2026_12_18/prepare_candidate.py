#!/usr/bin/env python3
"""Derive the single filter allowlist and render a guarded spec-only Ninja edit."""
import argparse
from collections import Counter, defaultdict
import difflib
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'dynsym_rollout_g6_2026_12_17'))
from baseline import elf_inventory, sha, write_csv

TARGET = 'libnnstreamer_filter_tensorflow2-lite.so'
EDGE = 'ext/nnstreamer/tensor_filter/' + TARGET
MAP = 'g9-tflite.map'
PREFIXES = ('_ZGV','_ZZ','_ZTI','_ZTS','_ZTV','_ZTT','_ZTC')
NONFUNC = {'OBJECT','TLS','COMMON','NOTYPE'}
SYMBOL = re.compile(r'^\s*\d+:\s+[a-f0-9]+\s+\d+\s+(\S+)\s+'
                    r'(GLOBAL|WEAK|UNIQUE)\s+(\S+)\s+(\S+)\s+(\S+)',re.M)
MARKER = 'ninja -C %{builddir} %{?_smp_mflags}\n'

EDIT_NINJA = r'''from pathlib import Path
import re
import sys

path = Path(sys.argv[1]) / 'build.ninja'
mapping = Path(sys.argv[1]) / 'g9-tflite.map'
if not mapping.is_file():
    raise SystemExit('missing anonymous filter map')
text = path.read_text()
edge = re.compile(r'(^build ext/nnstreamer/tensor_filter/libnnstreamer_filter_tensorflow2-lite\.so: cpp_LINKER[^\n]*\n)((?:[ \t][^\n]*\n)+)', re.M)
matches = list(edge.finditer(text))
if len(matches) != 1:
    raise SystemExit('expected exactly one TFLite link edge')
start, bindings = matches[0].groups()
if '--version-script=' in bindings or '--undefined-version' in bindings:
    raise SystemExit('unexpected existing filter map')
bindings, count = re.subn(r'(^[ \t]*LINK_ARGS[^\n]+)$',
                          r'\1 -Wl,--version-script=g9-tflite.map -Wl,--undefined-version',
                          bindings, flags=re.M)
if count != 1:
    raise SystemExit('expected exactly one filter LINK_ARGS binding')
match = matches[0]
path.write_text(text[:match.start()] + start + bindings + text[match.end():])
'''


def symbols(path,dynamic=True):
    command = ['readelf','-W','--dyn-syms' if dynamic else '--syms',path]
    dump = subprocess.check_output(command,text=True,errors='backslashreplace')
    for m in SYMBOL.finditer(dump):
        yield m[5].partition('@')[0],m[1],m[3],m[4]


def native_arm(path):
    with path.open('rb') as stream:
        h = stream.read(20)
    return h[4:6]==b'\x01\x01' and h[18:20]==b'\x28\x00'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('image-index','payloads','build','tensorflow-archive','spec','ninja','work','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    payloads = elf_inventory(a.payloads)
    filter_path, = (f for f in payloads.values() if f.name==TARGET)
    export = {name:kind for name,kind,vis,section in symbols(filter_path)
              if section!='UND' and vis in {'DEFAULT','PROTECTED'}}
    if len(export) < 9000:
        raise ValueError('unexpected baseline filter export count')
    with gzip.open(a.image_index,'rt') as stream:
        image = json.load(stream)
    subjects = [r for path,r in image.items() if path.endswith('/'+TARGET)]
    assert len(subjects)==1 and subjects[0]['sha256']==sha(filter_path)
    reasons = defaultdict(set)
    kinds = defaultdict(set)
    for name,kind in export.items():
        kinds[name].add(kind)
        if not name.startswith('_Z'):
            reasons[name].add('D2_C_LINKAGE')
        if name in {'g_module_check_init','g_module_unload'}:
            reasons[name].add('LOADER_OPTIONAL_HOOK')
    outside = defaultdict(set)
    for path,item in image.items():
        is_filter = path.endswith('/'+TARGET)
        for name in item['imports']:
            if name in export:
                reasons[name].add('D2_IMAGE_IMPORT')
        if item['scope']!='dso' or is_filter:
            continue
        for name,kind,_,_ in item['exports']:
            if name in export:
                outside[name].add('INFERENCE_ENGINE_TFLITE' if 'inference-engine-tflite.so' in path
                                  else 'IMAGE_DSO')
                if kind in {0,1,5,6}:
                    kinds[name].add('NONFUNCTION')
    pkg_elfs = {f for f in [*payloads.values(),*elf_inventory(a.build).values()] if native_arm(f)}
    for path in sorted(pkg_elfs):
        if path.name==TARGET:
            continue
        for name,kind,vis,section in symbols(path):
            if name not in export:
                continue
            if section=='UND':
                reasons[name].add('D11_PACKAGE_IMPORT')
            elif vis in {'DEFAULT','PROTECTED'}:
                outside[name].add('OTHER_NNSTREAMER_ELF')
                if kind in NONFUNC:
                    kinds[name].add(kind)
    archive_overlap = set()
    for name,kind,vis,section in symbols(a.tensorflow_archive,False):
        if name in export and section!='UND' and vis in {'DEFAULT','PROTECTED'}:
            outside[name].add('FROZEN_TENSORFLOW2_LITE_ARCHIVE')
            archive_overlap.add(name)
            if kind in NONFUNC:
                kinds[name].add(kind)
    for name,locations in outside.items():
        if kinds[name] & (NONFUNC | {'NONFUNCTION'}) or name.startswith(PREFIXES):
            reasons[name].update('D13_'+source for source in locations)
    kept = sorted(name for name in export if reasons[name])
    seen_hooks = sorted(n for n in export if 'LOADER_OPTIONAL_HOOK' in reasons[n])
    if not kept or len(kept)==len(export) or any(re.search(r'["\\\s]',n) for n in kept):
        raise ValueError('unexpected filter map symbols')
    mapping = ('{\n  global:\n'+''.join(f'    "{n}";\n' for n in kept)+'  local: *;\n};\n')
    a.work.mkdir(parents=True,exist_ok=True)
    (a.work/MAP).write_text(mapping)
    template = a.spec.read_text()
    if template.count(MARKER)!=1:
        raise ValueError('unexpected Ninja invocation in original spec')
    fragment = (f'cat > "%{{builddir}}/{MAP}" <<\'G9_FILTER_MAP\'\n'+mapping+
                'G9_FILTER_MAP\npython3 - "%{builddir}" <<\'G9_NINJA_EDIT\'\n'+
                EDIT_NINJA+'G9_NINJA_EDIT\n')
    candidate = template.replace(MARKER,fragment+MARKER)
    dest = a.work/'nnstreamer.spec'
    dest.write_text(candidate)
    emulated = a.work/'ninja-preflight'
    emulated.mkdir(exist_ok=True)
    shutil.copyfile(a.ninja,emulated/'build.ninja')
    shutil.copyfile(a.work/MAP,emulated/MAP)
    subprocess.run([sys.executable,'-c',EDIT_NINJA,str(emulated)],check=True)
    diff = list(difflib.unified_diff(a.ninja.read_text().splitlines(),
                                    (emulated/'build.ninja').read_text().splitlines()))
    assert len([x for x in diff if x.startswith('+') and not x.startswith('+++')])==1
    spec_diff = difflib.unified_diff(template.splitlines(True),candidate.splitlines(True),
                                    'a/packaging/nnstreamer.spec','b/packaging/nnstreamer.spec',n=0)
    (a.output/'nnstreamer-spec.diff').write_text(''.join(spec_diff))
    write_csv(a.output/'filter-allowlist.csv',
              [dict(name=n,kind=export[n],reasons=';'.join(sorted(reasons[n]))) for n in kept])
    summary = dict(filter_sha256=sha(filter_path), original_spec_sha256=sha(a.spec),
                   candidate_spec_sha256=sha(dest),map_sha256=sha(a.work/MAP),
                   kept=len(kept),hidden=len(export)-len(kept),package_elf_inputs=len(pkg_elfs),
                   image_elf_inputs=len(image),optional_hooks=seen_hooks,
                   overlap_tensorflow_archive=len(archive_overlap),
                   tensorflow_archive_sha256=sha(a.tensorflow_archive),
                   reasons=dict(sorted(Counter(r for n in kept for r in reasons[n]).items())),
                   ninja_preflight_changed_edges=1)
    (a.output/'map-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,sort_keys=True))


if __name__ == '__main__':
    main()
