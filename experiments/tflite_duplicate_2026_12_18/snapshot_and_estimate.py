#!/usr/bin/env python3
"""Inventory snapshot TFLite payload filenames and model the shared-file cost."""
import argparse
import gzip
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'dynsym_rollout_g6_2026_12_17'))
from baseline import sha,write_csv

NAME = re.compile(r'tensorflow|tflite|litert',re.I)
DSO = re.compile(r'\.so(?:\.[0-9.]+)?$')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('metadata','filelists','image','inference','nnstreamer','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    hits = []
    for role in ('base','unified'):
        repomd = ET.parse(a.metadata/f'{role}-repomd.xml')
        files = a.filelists/f'{role}-filelists.gz'
        primary = a.metadata/f'{role}-primary.gz'
        for path,key in ((files,'filelists'),(primary,'primary')):
            assert sha(path)==repomd.find(f'{{*}}data[@type="{key}"]/{{*}}checksum').text
        catalogue = {r.findtext('{*}checksum'):r for r in ET.parse(gzip.open(primary)).getroot()}
        with gzip.open(files) as stream:
            for _,pkg in ET.iterparse(stream,events=('end',)):
                if not pkg.tag.endswith('}package'):
                    continue
                node = catalogue[pkg.get('pkgid')]
                source = node.findtext('{*}format/{*}sourcerpm') or ''
                for f in pkg.findall('{*}file'):
                    leaf = Path(f.text or '.').name
                    is_file = f.get('type')!='dir'
                    if is_file and (NAME.search(leaf) or NAME.search(source)) and (
                            DSO.search(leaf) or leaf.endswith('.a')):
                        if leaf.startswith(('libinference-engine-tflite','libnnstreamer_filter_tensorflow2-lite')):
                            role_name = 'COMPONENT_PLUGIN_OR_WRAPPER'
                        else:
                            role_name = 'STATIC_ARCHIVE' if leaf.endswith('.a') else 'POSSIBLE_SHARED_RUNTIME'
                        v = node.find('{*}version')
                        hits.append(dict(snapshot=role,name=pkg.get('name'),arch=pkg.get('arch'),source=source,
                                         version=f"{v.get('ver')}-{v.get('rel')}",path=f.text,
                                         rpm_sha256=pkg.get('pkgid'),role=role_name))
                pkg.clear()
    write_csv(a.output/'snapshot-filehits.csv',hits)
    with gzip.open(a.image,'rt') as stream:
        image = json.load(stream)
    candidates = [r for r in hits if r['role']=='POSSIBLE_SHARED_RUNTIME' and r['arch'] in {'armv7l','noarch'}]
    wrappers = [r['path'] for r in hits if r['role']=='COMPONENT_PLUGIN_OR_WRAPPER'
                and DSO.search(r['path']) and r['path'] in image]
    assert not candidates and set(wrappers)=={
        '/usr/lib/libinference-engine-tflite.so',
        '/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so'}
    exported = []
    for path in sorted(set(wrappers)):
        names = {n for n,*_ in image[path]['exports']}
        exported.extend(dict(dso=path,api=name) for name in sorted(n for n in names if n.startswith('TfLite')))
    write_csv(a.output/'wrapper-tflite-c-exports.csv',exported)
    member = json.loads((a.output/'member-summary.json').read_text())
    side = member['sides']
    removable = {k:sum(v['common'].values())+sum(v['unique'].values()) for k,v in side.items()}
    actual = {k:getattr(a,k).stat().st_size for k in side}
    duplicates = sum(member['same_input_section_bytes'].values())
    union = sum(removable.values())-duplicates
    overhead = max(actual[k]-removable[k] for k in side)
    model = dict(shared_runtime_rpm_candidates=len(candidates),removable=removable,bytes_removed=sum(removable.values()),
                 shared_union_text_rodata=union,overhead_proxy=overhead,new_shared_file_estimate=union+overhead,
                 model_net_saving=duplicates-overhead,net_before_overhead=duplicates,
                 existing_wrappers=sorted(set(wrappers)),wrapper_bytes=actual,
                 image_index_sha256=sha(a.image),wrapper_c_exports=len(exported))
    (a.output/'estimate.json').write_text(json.dumps(model,indent=2,sort_keys=True)+'\n')
    print(json.dumps(model,sort_keys=True))


if __name__=='__main__':
    main()
