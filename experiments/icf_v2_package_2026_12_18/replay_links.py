#!/usr/bin/env python3
"""Replay preserved ARM linker argv through one of the static x86 linkers."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
load = importlib.util.spec_from_file_location('i1_baseline',HERE/'baseline_check.py')
baseline = importlib.util.module_from_spec(load)
load.loader.exec_module(baseline)
sha, write_csv, section_hashes = baseline.sha, baseline.write_csv, baseline.section_hashes


def redirect(args):
    args[args.index('-o')+1] = '/tmp/replay/output.elf'
    for i,token in enumerate(args):
        if token.startswith('--dependency-file='):
            args[i] = '--dependency-file=/tmp/replay/output.d'
        elif token=='--dependency-file':
            args[i+1] = '/tmp/replay/output.d'


def invoke(record,lld,where,folds):
    root = Path(record['root'])
    cwd = record['cwd']
    argv = record['argv']
    for token,digest in record['response_files'].items():
        path = root/token.lstrip('/') if token.startswith('/') else root/cwd.lstrip('/')/token
        assert sha(path)==digest
    args = list(argv[1:])
    redirect(args)
    if folds:
        args.append('--print-icf-sections')
    command = ['bwrap','--unshare-net','--unshare-pid','--die-with-parent',
               '--ro-bind',str(root),'/', '--dev','/dev','--proc','/proc',
               '--tmpfs','/tmp','--bind',str(where),'/tmp/replay',
               '--ro-bind',str(lld),'/tmp/ld.lld','--chdir',cwd,'--clearenv',
               '--argv0',argv[0],'--','/tmp/ld.lld',*args]
    with (where/'R4.stdout').open('wb') as out,(where/'R4.stderr').open('wb') as err:
        return subprocess.run(command,stdout=out,stderr=err,timeout=300).returncode


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest','linker','scratch','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--label',choices=('L0','L1','L2'),required=True)
    a = p.parse_args()
    a.scratch.mkdir(parents=True,exist_ok=True)
    lld = a.linker.resolve()
    native = subprocess.check_output(['readelf','-lWd',lld],text=True)
    assert not re.search(r'INTERP|\(NEEDED\)',native)
    records = json.loads(a.manifest.read_text())
    if not records:
        raise ValueError('no final links to replay')
    rows,fold_manifest = [],[]
    for i,record in enumerate(records):
        root = Path(record['root'])
        target = record['target']
        original = root/target.lstrip('/') if target.startswith('/') else root/record['cwd'].lstrip('/')/target
        assert sha(original)==record['output_sha256']
        folder = a.scratch/f'{i+1:03d}'
        folder.mkdir(exist_ok=False)
        code = invoke(record,lld,folder,a.label!='L0')
        output = folder/'output.elf'
        exists = code==0 and output.is_file()
        identical = exists and sha(output)==sha(original)
        rows.append(dict(elf=Path(target).name,exit=code,original_sha256=sha(original),
                         new_sha256=sha(output) if exists else '',byte_equal=identical,
                         original_bytes=original.stat().st_size,new_bytes=output.stat().st_size if exists else 0,
                         changed_sections=base_change(original,output,section_hashes) if exists and not identical else '',
                         changed_segments=base_change(original,output,baseline.base.segments) if exists and not identical else '',
                         diagnostics_sha256=sha(folder/'R4.stdout')))
        if exists and a.label!='L0':
            fold_manifest.append(dict(component='Dali3',target=Path(target).name,root=str(root),
                                      cwd=record['cwd'],results=str(folder)))
    write_csv(a.output/f'{a.label.lower()}-replay.csv',rows)
    if fold_manifest:
        (a.scratch/'audit-manifest.local.json').write_text(json.dumps(fold_manifest,indent=2)+'\n')
    summary = dict(linker_sha256=sha(lld),outputs=len(rows),successful=sum(r['exit']==0 for r in rows),
                   byte_equal=sum(r['byte_equal'] for r in rows))
    print(json.dumps(summary,sort_keys=True))
    (a.output/f'{a.label.lower()}-replay-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    raise SystemExit(summary['successful']!=len(rows) or
                     (a.label=='L0' and summary['byte_equal']!=len(rows)))


def base_change(before,after,inspect):
    a,b = inspect(before),inspect(after)
    return ';'.join(x for x in sorted(a.keys()|b.keys()) if a.get(x)!=b.get(x))


if __name__=='__main__':
    main()
