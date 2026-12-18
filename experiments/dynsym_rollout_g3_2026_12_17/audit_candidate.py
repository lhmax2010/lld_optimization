#!/usr/bin/env python3
"""Check that the G-3 Candidate only adds flags to the final DSO link."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

from build_summary import LIB, digest, read_trace

DB_ROOT = 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
RPM_QF = '%{NAME}|%{EPOCHNUM}|%{VERSION}|%{RELEASE}|%{ARCH}|%{SHA1HEADER}|%{PAYLOADDIGEST}\n'
MAP = re.compile(r'(?:-Wl,)?--version-script=.*?/g3-allowlist\.map\Z')
UNDEFINED = {'--undefined-version','-Wl,--undefined-version'}

def normalize(value):
    value = re.sub(r'(?<=CMakeScratch/TryCompile-)[A-Za-z0-9]{6}(?=/)', 'TEMP', value)
    value = re.sub(r'(?<=cmTC_)[0-9a-f]{5}', 'TEMP', value)
    return re.sub(r'(?<=CompilerId-)[0-9a-f]{6}(?=\.o$)', 'TEMP', value)

def classify(attempt):
    counts={name:Counter() for name in ('compile','aux-link','final-link','other')}
    injected=[]
    version_queries=0
    for tool, argv in read_trace(attempt/'logs/execve.log'):
        if list(argv[1:])==['--version']:
            version_queries+=1
            continue
        final = any(arg.endswith(LIB) for arg in argv[1:])
        selected = tuple(arg for arg in argv if MAP.fullmatch(arg) or arg in UNDEFINED)
        if selected:
            injected.append(dict(tool=tool,final=final,map_count=sum(bool(MAP.fullmatch(x)) for x in selected),
                                 undefined_version_count=sum(x in UNDEFINED for x in selected)))
        if final:
            kind = 'final-link'
        elif '-cc1' in argv or '-c' in argv:
            kind = 'compile'
        elif re.search(r'/(?:ld(?:\.lld|\.gold|\.bfd)?|lld)$',tool) or '-o' in argv:
            kind = 'aux-link'
        else:
            kind = 'other'
        removed = {i for i,x in enumerate(argv) if MAP.fullmatch(x) or x in UNDEFINED}
        removed.update(i-1 for i in tuple(removed) if i and argv[i-1]=='-Xlinker')
        stripped = tuple(normalize(x) for i,x in enumerate(argv) if i not in removed)
        counts[kind][tool,stripped] += 1
    return counts, injected, version_queries

def installed(attempt):
    args=['rpm','--root',str(attempt/DB_ROOT),'--dbpath','/var/lib/rpm','-qa','--qf',RPM_QF]
    return Counter(subprocess.check_output(args,stderr=subprocess.PIPE,text=True).splitlines())

def main():
    p=argparse.ArgumentParser()
    for key in ('baseline','candidate','baseline-summary','candidate-summary','freeze','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    expected = json.loads(a.freeze.read_text())['binary_build_dependency_rpms']
    old, oldopts, old_queries = classify(a.baseline)
    new, newopts, new_queries = classify(a.candidate)
    before, after = installed(a.baseline), installed(a.candidate)
    base=json.loads(a.baseline_summary.read_text())
    cand=json.loads(a.candidate_summary.read_text())
    identity={key:base[key]['sha256']==cand[key]['sha256']
              for key in ('lld','target_clang','accelerator_clang','accelerator_lld')}
    inserted = bool(newopts) and not oldopts and all(
        row['final'] and row['map_count']==row['undefined_version_count']==1 for row in newopts)
    final_lld = [row for row in newopts if row['tool']=='/usr/bin/ld.lld']
    original_tar = 'source-repo/packaging/inference-engine-tflite-0.0.9.tar.gz'
    unchanged_archive = digest(a.baseline/original_tar)==digest(a.candidate/original_tar)
    config='frozen-repos/frozen_project.conf'
    result=dict(package_counts=[before.total(), after.total()],
        identical_installed_nevra_header_payload=before==after and before.total()==expected,
        tool_sha_matches=identity, original_archive_unchanged=unchanged_archive,
        project_config_unchanged=digest(a.baseline/config)==digest(a.candidate/config),
        argv={key:dict(baseline=old[key].total(),candidate=new[key].total(),normalized_identical=old[key]==new[key])
              for key in old},
        injected=newopts, tool_only_version_queries=[old_queries,new_queries],
        ld_only_expected_new_flags=inserted and len(final_lld)==1,
        final_links_use_response_files=any(
            any(x.startswith('@') for x in argv) for row in (old,new) for _,argv in row['final-link']))
    result['pass']=all((result['identical_installed_nevra_header_payload'], result['ld_only_expected_new_flags'],
                        all(identity.values()), unchanged_archive, result['project_config_unchanged'],
                        not result['final_links_use_response_files'],
                        all(r['normalized_identical'] for r in result['argv'].values())))
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':
    main()
