#!/usr/bin/env python3
"""Bounded manifest/recipe comparison of the saved three QuickBuild jobs."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

H=Path(__file__).resolve().parent; W=H.parents[2]
P=W/'experiments/quickbuild_image_validation/p0'
R=W/'experiments/guarded_relr_image_validation/1245047'

def projects(path):
    return {x.get('name'):x.get('revision') for x in ET.parse(path).iter('project')}
def packages(path):
    return {x[0]:x[1:] for line in path.read_text().splitlines() if len(x:=line.split())>=3}
def rpm_meta(path, wanted):
    n={'c':'http://linux.duke.edu/metadata/common','rpm':'http://linux.duke.edu/metadata/rpm'}
    root=ET.fromstring(gzip.open(path,'rb').read()); out={}
    for x in root.findall('c:package',n):
        name=x.findtext('c:name',namespaces=n); arch=x.findtext('c:arch',namespaces=n)
        if name not in wanted: continue
        v=x.find('c:version',n)
        out[name+'.'+arch]=dict(nevr=v.get('ver')+'-'+v.get('rel'),sha256=x.findtext('c:checksum',namespaces=n),
                                source=x.findtext('c:format/rpm:sourcerpm',namespaces=n))
    return out
def compare(a,b):
    return {k:[a.get(k),b.get(k)] for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)}
def ks_normal(path):
    s=path.read_text()
    s=re.sub(r'(tizen-(?:unified|base)-toolchain)_\d{8}\.\d{6}',r'\1_SNAPSHOT',s)
    s=re.sub(r'\b20\d{6}\.\d{6}\b','DATE',s)
    return s
def main():
    baseline_u=projects(H/'raw/baseline-unified-source-manifest.xml')
    baseline_b=projects(H/'raw/baseline-base-source-manifest.xml')
    baseline_p=packages(H/'raw/baseline-packages')
    baseline_ks=ks_normal(H/'raw/baseline-ks')
    sources={
      'icf':dict(u=P/'raw/icf-unified-source-manifest.xml',b=P/'raw/icf-base-source-manifest.xml',
                 pkg=P/'raw/icf-images_tizen-headed-armv7l.packages',ks=P/'raw/icf-images_tizen-headed-armv7l.ks',
                 baseprimary=P/'raw/icf-base-primary.xml.gz'),
      'relr':dict(u=R/'raw/candidate-builddata_manifest_tizen-unified-toolchain_20261201.090353_standard.xml',
                  b=R/'raw/base-builddata_manifest_tizen-base-toolchain_20261201.012629_standard.xml',
                  pkg=next((R/'raw').glob('candidate-images_*.packages')),
                  ks=next((R/'raw').glob('candidate-images_*headed-armv7l*.ks')),
                  baseprimary=R/'raw/base-primary.xml.gz')}
    result={}
    wanted={'llvm','clang-accel-x86_64-armv7l','clang','lld'}
    a_rpm=rpm_meta(H/'raw/baseline-base-primary.xml.gz',wanted)
    for label, paths in sources.items():
        u=projects(paths['u']);b=projects(paths['b']);p=packages(paths['pkg'])
        rows=compare(baseline_p,p)
        result[label]=dict(unified_project_count=len(u),unified_revision_differences=compare(baseline_u,u),
                           base_project_count=len(b),base_revision_differences=compare(baseline_b,b),
                           image_package_count=len(p),image_manifest_differences=rows,
                           normalized_image_recipe_equal=baseline_ks==ks_normal(paths['ks']),
                           tool_rpm=compare(a_rpm,rpm_meta(paths['baseprimary'],wanted)),
                           candidate_paths={k:str(v.relative_to(W)) for k,v in paths.items()})
    (H/'input-comparability.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:{'source_diff':len(v['unified_revision_differences']),
                         'base_diff':v['base_revision_differences'],
                         'package_diff':len(v['image_manifest_differences']),
                         'recipe_equal':v['normalized_image_recipe_equal']} for k,v in result.items()},indent=2))
if __name__=='__main__':main()
