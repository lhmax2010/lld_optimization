#!/usr/bin/env python3
"""Load the exact relinked Dali DSOs and run the saved H1 probe in private QEMU."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess

from check_i1b_relinks import elf

QEMU_SHA = '3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636'
HERE = Path(__file__).resolve().parent
H1 = HERE.parent/'ehabi_icf_v2_2026_12_11'


def sha(path):
    with open(path,'rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def run(args, log, timeout):
    with log.with_suffix('.stdout').open('wb') as out, log.with_suffix('.stderr').open('wb') as err:
        try:
            exit_code=subprocess.run(args,stdout=out,stderr=err,timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            exit_code='TIMEOUT'
    return exit_code,log.with_suffix('.stdout').read_text(errors='replace')


def sandbox(root, files):
    args=['bwrap','--unshare-net','--unshare-pid','--die-with-parent','--ro-bind',str(root),'/',
          '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--tmpfs','/var/tmp','--clearenv']
    for src,dst,writable in files:
        args.extend(['--bind' if writable else '--ro-bind',str(src),dst])
    return args


def order_dsos(record, result, overlay):
    dsos, aliases = {}, {}
    for i,item in enumerate(record,1):
        name = Path(item['target']).name
        if '.so' not in name:
            continue
        obj=result/f'{i:03d}'/'output.elf'
        dsos[name]=obj
        for alias in [name,*elf(obj)['soname']]:
            aliases[alias]=name
    if len(dsos)!=10:
        raise ValueError('expected ten runtime DSOs')
    overlay.mkdir()
    for name,obj in dsos.items():
        shutil.copyfile(obj,overlay/name)
    for alias,name in aliases.items():
        if alias!=name:
            (overlay/alias).symlink_to(name)
    requirements={name:{aliases[d] for d in elf(obj)['needed'] if d in aliases}
                  for name,obj in dsos.items()}
    order=[]
    while requirements:
        ready=sorted(k for k,v in requirements.items() if not v)
        if not ready:
            raise ValueError('Dali DT_NEEDED cycle prevents dependency ordering')
        order.extend(ready)
        requirements={k:v-set(ready) for k,v in requirements.items() if k not in ready}
    return order,{n:sha(overlay/n) for n in dsos}


def dlopen(a, data):
    wrapper = a.scratch/'dlopen-probe'
    compile_cmd=[str(a.clang),'--target=armv7l-tizen-linux-gnueabi','-march=armv7-a','-mthumb',
                 '-mfloat-abi=softfp',f'--sysroot={a.root}',f'--gcc-toolchain={a.root}/usr',
                 f'--ld-path={a.l0}',str(HERE/'i1b_dlopen.c'),'-ldl','-o',str(wrapper)]
    code,_=run(compile_cmd,a.scratch/'probe-compile',45)
    result=dict(compile_exit=code,trials=[])
    if code!=0:
        return result
    result['probe_sha256']=sha(wrapper)
    for label,links in (('baseline',a.baseline),('L2',a.candidate)):
        variant=a.scratch/label
        order,hashes=order_dsos(data,links,variant)
        call=sandbox(a.root,((variant,'/tmp/variant',False),
                             (wrapper,'/tmp/probe',False),(a.qemu,'/tmp/qemu',False)))
        call+=['--','/tmp/qemu','-cpu','max','-L','/','-E','LD_LIBRARY_PATH=/tmp/variant',
               '-E','LD_DEBUG=libs','/tmp/probe',*(f'/tmp/variant/{name}' for name in order)]
        for repeat in (1,2):
            log=a.scratch/f'dlopen-{label}-{repeat}'
            code,out=run(call,log,45)
            passed=[line.removeprefix('PASS /tmp/variant/') for line in out.splitlines()
                    if line.startswith('PASS /tmp/variant/')]
            result['trials'].append(dict(variant=label,repeat=repeat,exit=code,passed=len(passed),
                                         pass_all=code==0 and passed==order,order=order,
                                         outputs=hashes,stdout_sha256=sha(log.with_suffix('.stdout')),
                                         stderr_sha256=sha(log.with_suffix('.stderr'))))
    return result


def exception_probe(a):
    expected=json.loads((H1/'runtime-identities.json').read_text())
    identities={name:sha(a.h1_root/'usr/lib'/file) for name,file in
                (('loader_sha256','ld-linux.so.3'),('libc_sha256','libc.so.6'),
                 ('libstdcxx_sha256','libstdc++.so.6'),('libgcc_s_sha256','libgcc_s.so.1'))}
    for name in ('probe','callback'):
        identities[name+'_object_sha256']=sha(a.h1_input/f'{name}.o')
    if any(expected[k]!=v for k,v in identities.items()):
        raise ValueError('H1 object or sysroot SHA mismatch')
    saved = [line for line in (a.h1_input/'link-plan.log').read_text().splitlines()
             if line.startswith(' "/usr/bin/ld.lld"')]
    argv, = map(shlex.split,saved)
    argv[argv.index('-o')+1]='/tmp/h1/probe-L2'
    path=a.scratch/'h1'
    path.mkdir()
    for name in ('probe.o','callback.o'):
        shutil.copyfile(a.h1_input/name,path/name)
    # Recreate the original guest working directory in the private sandbox.
    args=sandbox(a.h1_root,((path,'/var/tmp/out',True),(path,'/tmp/h1',True),
                           (a.l2,'/tmp/ld.lld',False)))
    args+=['--chdir','/var/tmp/out','--argv0',argv[0],'--','/tmp/ld.lld',*argv[1:]]
    setup, _=run(args,path/'link',90)
    result=dict(identities=identities,link_exit=setup,tests=[])
    if setup!=0:
        return result
    result['elf_sha256']=sha(path/'probe-L2')
    qemu=sandbox(a.h1_root,((path,'/tmp/h1',False),(a.qemu,'/tmp/qemu',False)))
    qemu+=['--','/tmp/qemu','-cpu','cortex-a9','-L','/','/tmp/h1/probe-L2']
    for name,expected_code,expected_stdout in (
            ('catch',0,'CATCH=11,22 SAME=33,33 CALLBACK=44'),
            ('terminate',86,'TERMINATE=86'),('cancel',0,'CANCEL=1,1')):
        log=path/name
        code,out=run(qemu+([] if name=='catch' else [name]),log,20)
        value=' '.join(out.split())
        passed=code==expected_code and value==expected_stdout
        result['tests'].append(dict(case=name,exit=code,status='PASS' if passed else 'FAIL',
                                    observed=value if re.fullmatch(r'[A-Z0-9,= ]+',value) else '',
                                    stdout_sha256=sha(log.with_suffix('.stdout'))))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('manifest','baseline','candidate','root','h1-root','h1-input','scratch',
                'output','clang','l0','l2','qemu'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    if sha(a.qemu)!=QEMU_SHA:
        raise ValueError('private QEMU SHA mismatch')
    a.scratch.mkdir(parents=True)
    data=json.loads(a.manifest.read_text())
    version=subprocess.check_output([a.qemu,'--version'],text=True).splitlines()[0]
    result=dict(qemu_version=version,qemu_sha256=QEMU_SHA,l2_sha256=sha(a.l2),
                loader_sha256=sha(a.root/'usr/lib/ld-linux.so.3'),libc_sha256=sha(a.root/'usr/lib/libc.so.6'))
    for label, check in (('dlopen',lambda:dlopen(a,data)),('exception',lambda:exception_probe(a))):
        try:
            result[label]=check()
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            (a.scratch/f'{label}-setup.private.txt').write_text(str(exc)+'\n')
            result[label]=dict(status='BLOCKED',error_type=type(exc).__name__)
    (a.output/'i1b-qemu-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({**result,'dlopen':{**result['dlopen'],'trials':[
           {k:v for k,v in row.items() if k not in {'outputs','order'}}
           for row in result['dlopen'].get('trials',[])]}},
                     sort_keys=True))


if __name__=='__main__':
    main()
