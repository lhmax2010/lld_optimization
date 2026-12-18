#!/usr/bin/env python3
"""Reduce the two QEMU runs per arm without publishing guest logs."""
import argparse
import json
from pathlib import Path
import re

from baseline import MODULES, sha, write_csv

PROTECTED_PRELOADS={'libtizen.so','libtizen_application.so','libtizen_utils.so'}


def main():
    p=argparse.ArgumentParser()
    for key in ('initial','runs','baseline','candidate','leaves','qemu','probe','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    expected=set(a.leaves.read_text().splitlines())
    sources=dict(baseline=a.baseline/MODULES,candidate=a.candidate/MODULES)
    rows=[]
    descriptors=[]
    environment=[]
    for n in (1,2):
        for side,base in sources.items():
            run=a.runs/str(n)/side
            early=a.initial/str(n)/side
            initial_diag=(early/'descriptor.stderr').read_text()
            environment.append(dict(side=side,repeat=n,descriptor_exit=int((early/'descriptor.exit').read_text()),
                                    nnstreamer_absolute_symlink_failure='libnnstreamer.so: cannot open shared object file' in initial_diag))
            output=(run/'dlopen.stdout').read_text()
            preloads=set(re.findall(r'^preload PASS (\S+)$',output,re.M))
            passes=set(re.findall(r'^leaf PASS (\S+)$',output,re.M))
            failures=dict(re.findall(r'^leaf FAIL (\S+): (.*)$',output,re.M))
            assert preloads==PROTECTED_PRELOADS and passes|failures.keys()==expected and not passes&failures.keys()
            f=run/'descriptor.stdout'
            module_set={path.name for path in base.glob('*.so')}
            desc=f.read_bytes()
            code=int((run/'descriptor.exit').read_text())
            content=json.loads(desc) if code==0 else []
            emitted={Path(x['lib']).name for x in content}
            descriptors.append(desc)
            rows.append(dict(
                side=side,repeat=n,dlopen_exit=int((run/'dlopen.exit').read_text()),
                requested_leaves=len(expected),success=len(passes),
                failures=';'.join(sorted(failures)),failure_evidence=';'.join(failures.values()),
                descriptor_exit=code,descriptor_input_modules=len(module_set),
                descriptor_emitted_entries=len(content),descriptor_unlisted_modules=';'.join(sorted(module_set-emitted)),
                descriptor_sha256=sha(f),descriptor_bytes=len(desc),
                descriptor_matches_build=desc==(base/'plugins.json').read_bytes(),
                dlopen_log_sha256=sha(run/'dlopen.stdout'),descriptor_log_sha256=sha(run/'descriptor.stderr')))
    cross=(len(set(descriptors))==1 and all(row['descriptor_exit']==0 and row['descriptor_matches_build']
                                           for row in rows))
    summary=dict(qemu_sha256=sha(a.qemu),probe_sha256=sha(a.probe),
                 initial_environment_attempt=environment,runs=len(rows),
                 dlopen_all_pass=all(row['success']==40 for row in rows),
                 same_leaf_failures=len({row['failures'] for row in rows})==1,
                 all_descriptor_bytes_equal=cross,
                 descriptor_sha256=rows[0]['descriptor_sha256'],
                 failure_modules=rows[0]['failures'])
    (a.output/'qemu-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    write_csv(a.output/'qemu-trials.csv',rows)
    print(json.dumps(summary,sort_keys=True))


if __name__=='__main__':
    main()
