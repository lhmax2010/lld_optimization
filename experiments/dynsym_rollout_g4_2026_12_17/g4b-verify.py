#!/usr/bin/env python3
"""Check G-4b input identity, byte equivalence and train factory binding evidence."""
import argparse
import csv
import json
from pathlib import Path
import re
import struct

from admit import sha
from verify import elf

BIND = re.compile(r"binding file (\S+) \[\d+\] to (\S+) \[\d+\]: normal symbol `([^']+)'")
CORE = '/variant/usr/lib/libonert_core.so'
BACKEND_DIR = '/usr/lib/nnfw/backend/'
FACTORIES = {'onert_backend_create', 'onert_backend_destroy'}
SIDES = ('baseline', 'candidate')


def main():
    p = argparse.ArgumentParser()
    for key in ('reference','package','qemu','target','work','baseline-rpm','candidate-rpm','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a = p.parse_args()
    old = json.loads(a.reference.read_text())
    model = {name:sha(a.package/name) for name in ('mv1.0.tflite','metadata/MANIFEST')}
    assert all(old['models']['conv/'+k]==v for k,v in model.items())
    qemu, loader = sha(a.qemu), sha(a.target/'lib/ld-linux.so.3')
    assert qemu==old['qemu_sha256'] and loader==old['loader_sha256']
    variants={}
    for side, rpm in (('baseline',a.baseline_rpm),('candidate',a.candidate_rpm)):
        root=a.work/side
        variants[side]=dict(
            runtime_rpm_sha256=sha(rpm),
            elf_sha256={name:sha(root/name) for name in (
                CORE.removeprefix('/variant/'), *(BACKEND_DIR.lstrip('/')+f'libbackend_{m}.so'
                                                for m in ('cpu','ruy','train')))}
        )

    rows=[]
    inputs={}
    outputs={}
    for mode in ('cpu','ruy','train-factory'):
        train = mode=='train-factory'
        name = f'libbackend_{"train" if train else mode}.so'
        for rep in (1,2):
            for side in SIDES:
                key=mode,rep,side
                run=a.work/'runs'/mode/str(rep)/side
                log=(run/'loader.log').read_text(errors='replace')
                bindings=[m.groups() for m in BIND.finditer(log)]
                path=('' if train else '/variant')+BACKEND_DIR+name
                found={sym for origin,provider,sym in bindings if origin==provider==path}
                row=dict(mode=mode,repeat=rep,side=side,exit_code=int((run/'exit-code').read_text()),
                         factory_bindings=FACTORIES<=found,stdout_sha256=sha(run/'stdout'),
                         loader_log_sha256=sha(run/'loader.log'),input_sha256='',output_sha256='',
                         input_bytes=0,output_bytes=0,train_to_cpu_bound='',train_to_cpu_required='',
                         train_core_loaded_first='',train_factories_called='')
                if train:
                    stdout=(run/'stdout').read_text().splitlines()
                    row['train_factories_called']=stdout==['core dlopen PASS',
                        'train dlopen RTLD_NOW|RTLD_LOCAL PASS','onert_backend_create PASS',
                        'onert_backend_destroy PASS']
                    core_at=next((i for i,(origin,provider,symbol) in enumerate(bindings)
                                  if origin==CORE or provider==CORE),None)
                    train_at=next((i for i,(origin,provider,symbol) in enumerate(bindings)
                                   if origin==path or provider==path),None)
                    row['train_core_loaded_first']=core_at is not None and train_at is not None and core_at<train_at
                    cpu_defs=elf(a.work/side/BACKEND_DIR.lstrip('/')/'libbackend_cpu.so')['defnames']
                    train_undef=elf(a.work/side/path.lstrip('/'))['strong']
                    wanted={n for n,v in train_undef & cpu_defs}
                    actual={sym for origin,provider,sym in bindings
                            if origin==path and provider.endswith('/libbackend_cpu.so')}
                    row['train_to_cpu_bound']=len(wanted & actual)
                    row['train_to_cpu_required']=len(wanted)
                else:
                    inp,out=run/'input.bin',run/'result.bin'
                    if inp.is_file() and out.is_file():
                        inputs[key],outputs[key]=inp.read_bytes(),out.read_bytes()
                        row.update(input_sha256=sha(inp),output_sha256=sha(out),
                                   input_bytes=len(inputs[key]),output_bytes=len(outputs[key]))
                rows.append(row)

    inferred, equality = {}, {}
    for mode in ('cpu', 'ruy'):
        attempts = [r for r in rows if r['mode']==mode]
        inferred[mode] = all(r['exit_code']==0 and r['factory_bindings'] and
                             r['input_bytes']>0 and r['output_bytes']>0 for r in attempts)
        values = [v for key,v in outputs.items() if key[0]==mode]
        equality[mode] = len(values)==4 and len(set(values))==1
    same_input=len(inputs)==8 and len(set(inputs.values()))==1
    one=next(iter(inputs.values()),b'')
    floats=[v for v, in struct.iter_unpack('<f',one)] if one else []
    valid_input=bool(floats) and any(v for v in floats) and all(-1.0<=v<=1.0 for v in floats)
    zeros={x['output_sha256'] for x in old['trials'] if x['backend'] in ('cpu','ruy')}
    assert len(zeros)==1
    different={m:all(r['output_sha256'] and r['output_sha256'] not in zeros
                     for r in rows if r['mode']==m) for m in ('cpu','ruy')}
    factory_rows=[r for r in rows if r['mode']=='train-factory']
    factories=len(factory_rows)==4 and all(
        r['exit_code']==0 and r['factory_bindings'] and r['train_core_loaded_first']
        and r['train_factories_called'] and r['train_to_cpu_bound']==r['train_to_cpu_required']==44
        for r in factory_rows)
    gates=dict(same_nonzero_input=same_input and valid_input,inference_exit_and_bindings=inferred,
               ab_and_repeat_bytes_match=equality,different_from_zero_output=different,
               train_factory=factories)
    status='PASS' if all((gates['same_nonzero_input'],factories,*inferred.values(),
                          *equality.values(),*different.values())) else 'FAIL'
    result=dict(status=status,gates=gates,seed=20261217,
                input_min=min(floats) if floats else None,input_max=max(floats) if floats else None,
                nonzero_float_count=sum(v!=0.0 for v in floats),zero_input_output_sha256=next(iter(zeros)),
                cpu_vs_ruy_output_differs=outputs.get(('cpu',1,'baseline'))!=outputs.get(('ruy',1,'baseline')),
                model_sha256=model,qemu_sha256=qemu,loader_sha256=loader,artifacts=variants,
                probe_sha256={n:sha(a.work/n) for n in ('inference-probe','train-factory')},
                train_step='BLOCKED')
    (a.output/'g4b-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    with (a.output/'g4b-trials.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(dict(status=status,gates=gates,nonzero=result['nonzero_float_count'],
                          cpu_vs_ruy_output_differs=result['cpu_vs_ruy_output_differs']),sort_keys=True))


if __name__=='__main__':
    main()
