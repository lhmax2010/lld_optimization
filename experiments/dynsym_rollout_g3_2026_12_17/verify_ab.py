#!/usr/bin/env python3
"""Verify static identity and reduce QEMU loader evidence for the G-3 pair."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from build_summary import LIB, digest

FOCUS = ('.dynsym','.dynstr','.gnu.hash','.text','.rodata')
DYNSYM = re.compile(r'^\s*\d+:\s+[0-9a-f]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)')
BINDING = re.compile(r"binding file (\S+) \[\d+\] to (\S+) \[\d+\]: normal symbol `([^']+)'(?: \[([^\]]*)\])?")
PLUGIN = 'libnnstreamer_filter_tensorflow2-lite.so'
VARIANT = '/variant/usr/lib/'+LIB
PROBE = 'EngineCommonInit PASS\nEngineCommonDestroy PASS\n'
def run(*argv):
    return subprocess.check_output(argv,text=True,stderr=subprocess.PIPE)

def elf(path):
    sect = {}
    for line in run('readelf','-SW',path).splitlines():
        m = re.match(r'^\s*\[\s*\d+\]\s+(\.\S+)\s+\S+\s+[0-9a-f]+\s+[0-9a-f]+\s+([0-9a-f]+)',line)
        if m:
            sect[m[1]]=int(m[2],16)
    dynamic=run('readelf','-dW',path)
    needed=re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',dynamic)
    soname=re.findall(r'\(SONAME\).*?\[([^\]]+)\]',dynamic)
    version=[]
    file=None
    for line in run('readelf','-VW',path).splitlines():
        m=re.search(r'\bFile: (\S+)',line)
        if m:
            file=m[1]
        m=re.search(r'\bName: (\S+)',line)
        if m and file:
            version.append((file,m[1]))
    strong=[]
    defined={}
    for line in run('readelf','--dyn-syms','--wide',path).splitlines():
        m=DYNSYM.match(line)
        if not m:
            continue
        kind,bind,vis,idx,name=m.groups()
        if idx=='UND':
            if bind=='GLOBAL':
                sym,_,ver=name.partition('@')
                strong.append((sym,ver))
        elif bind in {'GLOBAL','WEAK','UNIQUE'} and vis in {'DEFAULT','PROTECTED'}:
            defined[name]=(kind,bind,vis)
    return dict(sections=sect,needed=needed,soname=soname,version=version,strong=strong,defined=defined)

def read_run(folder, strong):
    raw=(folder/'loader.log').read_text(errors='replace')
    bindings=[m.groups() for m in BINDING.finditer(raw)]
    actual={(name,ver or ''):target for source,target,name,ver in bindings if source==VARIANT}
    unresolved=set(strong)-actual.keys()
    cross=Counter('backend_to_filter' if source==VARIANT else 'filter_to_backend'
                  for source,target,_,_ in bindings
                  if ((source==VARIANT and target.endswith('/'+PLUGIN)) or
                      (target==VARIANT and source.endswith('/'+PLUGIN))))
    status=int((folder/'exit-code').read_text())
    text=(folder/'stdout').read_text()
    model=folder/'inference-output.bin'
    failure=[line for line in raw.splitlines() if re.match(
        r'(dlopen |dlsym |configure/load model error:|run model error:|model tensor buffers unavailable)',line)]
    return dict(exit=status,stdout_sha256=sha256(text.encode()).hexdigest(),loader_log_sha256=digest(folder/'loader.log'),
                entry_outputs_equal_expected=text.startswith(PROBE),strong_needed=len(set(strong)),
                strong_bound=len(set(strong)&actual.keys()),strong_not_observed=[list(r) for r in sorted(unresolved)],
                cross_dso_bindings=dict(cross),inference_output_sha256=digest(model) if model.is_file() else None,
                failure=failure)

def main():
    p=argparse.ArgumentParser()
    for key in ('baseline','candidate','baseline-rpm','candidate-rpm','runs','model','qemu','probe','rootfs','target','allowlist','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    base,cand = elf(a.baseline),elf(a.candidate)
    size=[('ELF',a.baseline.stat().st_size,a.candidate.stat().st_size)]
    size.extend((section,base['sections'][section],cand['sections'][section]) for section in FOCUS)
    size.append(('Runtime RPM',a.baseline_rpm.stat().st_size,a.candidate_rpm.stat().st_size))
    with (a.output/'size-ab.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['metric','baseline_bytes','candidate_bytes','delta_bytes','change_pct'])
        w.writerows((k,b,c,c-b,f'{100*(c-b)/b:.4f}') for k,b,c in size)
    keep={r['name'] for r in csv.DictReader(a.allowlist.open()) if r['decision']=='RETAIN'}
    callbacks=['EngineCommonInit','EngineCommonDestroy']
    match = {name for name in keep if base['defined'].get(name)==cand['defined'].get(name) and name in cand['defined']}
    abi=dict(soname=base['soname']==cand['soname'],ordered_dt_needed=base['needed']==cand['needed'],
             version_needs=set(base['version'])==set(cand['version']),
             rpm_provides=run('rpm','-qp','--provides',a.baseline_rpm)==run('rpm','-qp','--provides',a.candidate_rpm),
             rpm_requires=run('rpm','-qp','--requires',a.baseline_rpm)==run('rpm','-qp','--requires',a.candidate_rpm),
             allowlist_names=len(keep),matched_allowlist_entries=len(match),allowlist_missing_or_changed=sorted(keep-match),
             callbacks_global={name:cand['defined'].get(name)==('FUNC','GLOBAL','DEFAULT') for name in callbacks},
             added_dependencies=sorted(set(cand['needed'])-set(base['needed'])),
             removed_dependencies=sorted(set(base['needed'])-set(cand['needed'])),
             exported_names_before=len(base['defined']),exported_names_after=len(cand['defined']))
    abi['strict_pass']=all(abi[k] for k in ('soname','ordered_dt_needed','version_needs','rpm_provides','rpm_requires'))
    scenarios={}
    for label,trials in (('baseline',base),('candidate',cand)):
        scenarios[label]={folder.name:read_run(folder,trials['strong'])
                          for folder in sorted((a.runs/label).iterdir()) if folder.is_dir()}
    one=scenarios['baseline']
    two=scenarios['candidate']
    gcc_provider=a.target/'usr/lib/libgcc_s.so.1'
    gcc_definitions=elf(gcc_provider)['defined']
    residual={}
    for label,trials,back,path in (('baseline',base,one,a.baseline),('candidate',cand,two,a.candidate)):
        names=back['backend-only']['strong_not_observed']
        relocations=run('readelf','-Wr',path)
        found=[]
        unresolved=[]
        for name,version in names:
            if ('libgcc_s.so.1' in trials['needed'] and
                    f'{name}@@{version}' in gcc_definitions and name not in relocations):
                found.append(dict(name=name, version=version, provider='libgcc_s.so.1',
                                  dynamic_relocation_present=False))
            else:
                unresolved.append([name,version])
        bound=back['backend-only']['strong_bound']
        total=back['backend-only']['strong_needed']
        residual[label]=dict(strong_total=total, runtime_bindings=bound, provider_only=found,
                             unresolved=unresolved, pass_all=bound+len(found)==total and not unresolved)

    comparisons={k:dict(both_exit_zero=one[k]['exit']==two[k]['exit']==0,
                        stdout_matches=one[k]['stdout_sha256']==two[k]['stdout_sha256']) for k in one}
    comparisons['inference']['output_matches']=bool(one['inference']['inference_output_sha256']) and (
        one['inference']['inference_output_sha256']==two['inference']['inference_output_sha256'])
    result=dict(abi=abi,qemu_sha256=digest(a.qemu),probe_sha256=digest(a.probe),
                model_sha256=digest(a.model),model_prefix_hex=a.model.read_bytes()[:8].hex(),
                libgcc_provider_sha256=digest(gcc_provider),strong_resolution=residual,
                loader_sha256=digest(a.target/'lib/ld-linux.so.3'),
                libc_sha256=digest(a.target/'usr/lib/libc.so.6'),
                nnstreamer_filter_sha256=digest(a.rootfs/'usr/lib/nnstreamer/filters'/PLUGIN),
                scenario=scenarios,comparisons=comparisons)
    (a.output/'validation-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(dict(abi=abi, comparisons=comparisons,
                          strong_resolution=residual),sort_keys=True))

if __name__=='__main__':
    main()
