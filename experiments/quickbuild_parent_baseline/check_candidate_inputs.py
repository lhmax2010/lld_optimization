"""Compare the two published candidate input manifests and LLVM build logs."""
import gzip
import hashlib
import json
import pathlib
import re
import xml.etree.ElementTree as ET

O = pathlib.Path(__file__).resolve().parent
W = O.parents[1]
P0 = W / 'experiments/quickbuild_image_validation/p0/raw'
OLD = W / 'experiments/guarded_relr_image_validation/1245047/raw'
paths = {
    'icf': {'base': P0/'icf-base-source-manifest.xml', 'unified': P0/'icf-unified-source-manifest.xml',
            'primary': P0/'icf-base-primary.xml.gz', 'log': O/'base-candidate-logs/icf-llvm.buildlog.txt'},
    'relr': {'base': OLD/'base-builddata_manifest_tizen-base-toolchain_20261201.012629_standard.xml',
             'unified': OLD/'candidate-builddata_manifest_tizen-unified-toolchain_20261201.090353_standard.xml',
             'primary': OLD/'base-primary.xml.gz', 'log': O/'base-candidate-logs/relr-llvm.buildlog.txt'},
}
def manifest(p):
    return {x.get('name'): x.get('revision') for x in ET.parse(p).getroot().iter('project')}
def primary(p):
    ns = {'c':'http://linux.duke.edu/metadata/common'}
    return {(x.findtext('c:name',namespaces=ns), x.findtext('c:arch',namespaces=ns)):
            {'ver':x.find('c:version',ns).get('ver'), 'rel':x.find('c:version',ns).get('rel'),
             'sha256':x.findtext('c:checksum',namespaces=ns), 'vcs':x.find('c:version',ns).get('vcs')}
            for x in ET.fromstring(gzip.open(p,'rb').read()).findall('c:package',ns)}
def log_control(p):
    text=p.read_text(errors='replace')
    deps={int(n):v for n,v in re.findall(r'\[(\d+)/131\] (?:cumulate|keeping) (\S+)',text)}
    flags={}
    for name in ('CFLAGS','CXXFLAGS','LDFLAGS'):
        hits=[re.sub(r'^\[[^]]+\]\s*','',line) for line in text.splitlines() if re.search(rf'\b{name}=',line)]
        flags[name]={'lines':len(hits),'sha256':hashlib.sha256('\n'.join(hits).encode()).hexdigest()}
    return deps,flags

data={label:{'base':manifest(v['base']),'unified':manifest(v['unified']),
             'primary':primary(v['primary']),'log':log_control(v['log'])} for label,v in paths.items()}
a,b=data['icf'],data['relr']
base_diff={k:{'icf':a['base'].get(k),'relr':b['base'].get(k)} for k in a['base'].keys()|b['base'].keys() if a['base'].get(k)!=b['base'].get(k)}
unified_diff={k:{'icf':a['unified'].get(k),'relr':b['unified'].get(k)} for k in a['unified'].keys()|b['unified'].keys() if a['unified'].get(k)!=b['unified'].get(k)}
rpm_diff=[{'name':k[0],'arch':k[1], 'icf':a['primary'][k], 'relr':b['primary'][k]}
          for k in a['primary'].keys()&b['primary'].keys() if a['primary'][k]!=b['primary'][k]]
result={'base_source_projects':len(a['base']),'base_source_revision_differences':base_diff,
        'unified_source_projects':len(a['unified']),'unified_source_revision_differences':unified_diff,
        'llvm_build_dependency_slots':len(a['log'][0]),
        'llvm_build_dependency_differences':{str(k):[a['log'][0].get(k),b['log'][0].get(k)] for k in a['log'][0].keys()|b['log'][0].keys() if a['log'][0].get(k)!=b['log'][0].get(k)},
        'llvm_build_accelerator':next((x for x in a['log'][0].values() if x.startswith('clang-accel-')),None),
        'llvm_build_flag_hashes':{'icf':a['log'][1],'relr':b['log'][1]},
        'base_rpm_count':{'icf':len(a['primary']),'relr':len(b['primary'])},
        'base_rpm_nevr_differences':sum((v['icf']['ver'],v['icf']['rel'])!=(v['relr']['ver'],v['relr']['rel']) for v in rpm_diff),
        'base_rpm_checksum_differences':sum(v['icf']['sha256']!=v['relr']['sha256'] for v in rpm_diff),
        'base_rpm_vcs_differences':sum(v['icf']['vcs']!=v['relr']['vcs'] for v in rpm_diff),
        'base_rpm_differences':rpm_diff}
(O/'base-candidate-inputs.json').write_text(json.dumps(result,indent=2)+'\n')
print({k:v for k,v in result.items() if k not in ('base_rpm_differences','llvm_build_flag_hashes')})
