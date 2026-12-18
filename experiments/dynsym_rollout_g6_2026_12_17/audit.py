#!/usr/bin/env python3
"""Check exact scope of link argv and the byte identity of protected ELF."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import subprocess

from baseline import BUILD, ROOT, elf_inventory, sha, trace, write_csv

TOOL=re.compile(r'(?:.*-)?(?:ld(?:\.lld|\.bfd|\.gold)?|lld|clang(?:\+\+|-\d+)?)\Z')
MAP=re.compile(r'(?:-Wl,)?--version-script=[^\s]+/g6-maps/([^/]+\.so)\.map\Z')
VERSIONS={'--undefined-version','-Wl,--undefined-version'}


def calls(attempt):
    categories=defaultdict(Counter)
    injected=[]
    version_only=0
    for path,args in trace(attempt/'logs/execve.log'):
        if not TOOL.fullmatch(Path(path).name):
            continue
        if args[1:]==['--version']:
            version_only+=1
            continue
        out=Path(args[args.index('-o')+1]).name if '-o' in args else ''
        maps=[(i,m[1]) for i,arg in enumerate(args) if (m:=MAP.fullmatch(arg))]
        ver=[i for i,x in enumerate(args) if x in VERSIONS]
        if maps or ver:
            injected.append(dict(tool=path,target=out,map_targets=[value for _,value in maps],undefined_flags=len(ver)))
        indices=set(ver+[n for n,_ in maps])
        normalized=tuple(re.sub(r'(?<=/tmp/cc)[a-zA-Z0-9]{6}(?=\.)','TEMP',x)
                         for i,x in enumerate(args) if i not in indices)
        key='compile' if '-c' in args or '-cc1' in args else 'link' if out else 'other'
        categories[key][path,normalized]+=1
    return categories,injected,version_only


def installed(attempt):
    query='%{NEVRA}|%{SHA1HEADER}|%{PAYLOADDIGEST}\n'
    c=['rpm','--root',attempt/ROOT,'--dbpath','/var/lib/rpm','-qa','--qf',query]
    return Counter(subprocess.check_output(c,text=True,stderr=subprocess.PIPE).splitlines())


def main():
    p=argparse.ArgumentParser()
    for key in ('baseline','candidate','baseline-packages','candidate-packages','leaves','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    leaf=set(a.leaves.read_text().splitlines())
    b,bflags,bversion=calls(a.baseline)
    c,cflags,cversion=calls(a.candidate)
    argv={k:dict(baseline=b[k].total(),candidate=c[k].total(),match=b[k]==c[k])
          for k in sorted(b.keys()|c.keys())}
    proof={}
    for layer in ('/usr/bin/ld.lld','/emul//usr/bin/lld'):
        hits=Counter(r['target'] for r in cflags if r['tool']==layer)
        proof[layer]=hits==Counter(leaf)
    flags_ok=(not bflags and all(proof.values()) and
              all(r['target'] in leaf and r['map_targets']==[r['target']] and r['undefined_flags']==1 for r in cflags))
    x,y=installed(a.baseline),installed(a.candidate)
    same_rpms=x==y and x.total()==637
    files=[elf_inventory(root) for root in (a.baseline_packages,a.candidate_packages)]
    controls=[]
    for path in sorted(files[0].keys()|files[1].keys()):
        if Path(path).name in leaf:
            continue
        old,new=[sha(side[path]) if path in side else '' for side in files]
        controls.append(dict(path=path,baseline_sha256=old,candidate_sha256=new,byte_equal=bool(old) and old==new))
    write_csv(a.output/'control-elf.csv',controls)
    tools={key:sha(a.baseline/ROOT/key)==sha(a.candidate/ROOT/key) for key in
           ('usr/bin/clang-22','emul/usr/bin/clang-22','usr/bin/lld','emul/usr/bin/lld')}
    source='source-repo/packaging/webapi-plugins-2.92.tar.gz'
    source_matches=sha(a.baseline/source)==sha(a.candidate/source)
    state=dict(
        exit=int((a.candidate/'logs/exit-code.txt').read_text()),installed_rpms=x.total(),rpm_identity_pass=same_rpms,
        tool_identity=tools,source_tarball_identical=source_matches,argv=argv,extra_version_queries=[bversion,cversion],
        requested_injection_pass=flags_ok,linker_layer_coverage=proof,modified_dso_count=len(leaf),
        controls_count=len(controls),controls_identical=sum(r['byte_equal'] for r in controls),
        build_trace_sha256=sha(a.candidate/'logs/execve.log'),build_log_sha256=sha(a.candidate/'logs/build.log'))
    state['pass']=state['exit']==0 and all((same_rpms,all(tools.values()),source_matches,flags_ok,
          all(r['match'] for r in argv.values()),all(z['byte_equal'] for z in controls)))
    (a.output/'candidate-audit.json').write_text(json.dumps(state,indent=2,sort_keys=True)+'\n')
    print(json.dumps(state,sort_keys=True))


if __name__=='__main__':
    main()
