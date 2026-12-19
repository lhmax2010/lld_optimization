#!/usr/bin/env python3
"""Replay only the two recorded LLD links, with read-only original roots."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'dynsym_rollout_g6_2026_12_17'))
from baseline import sha, trace, write_csv

ROOT = 'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0'
BUILD = '/home/abuild/rpmbuild/BUILD/'
ARCHIVE = '/usr/lib/libtensorflow2-lite.a'
SIDES = {
    'inference': ('inference-engine-tflite-0.0.9','libinference-engine-tflite.so',
                  'inference_engine_tflite.cpp'),
    'nnstreamer': ('nnstreamer-2.7.0/build','libnnstreamer_filter_tensorflow2-lite.so',
                   'tensor_filter_tensorflow_lite.cc'),
}


def locate(attempt,side):
    directory,target,unit = SIDES[side]
    accelerated,drivers,compiles = [],[],[]
    logfile = attempt/'logs/execve.log'
    for executable,args in trace(logfile):
        if '-o' not in args:
            continue
        output = args[args.index('-o')+1]
        if Path(output).name==target:
            if executable=='/emul//usr/bin/lld':
                accelerated.append(args)
            elif executable.startswith('/bin/') and executable.endswith('clang++'):
                drivers.append(args)
        if executable.startswith('/bin/') and executable.endswith('clang++') and '-c' in args:
            if Path(args[args.index('-c')+1]).name==unit:
                if not output.endswith('.a.p/'+unit+'.o'):
                    compiles.append(args)
    ld, = accelerated
    driver, = drivers
    compile, = compiles
    working = BUILD+directory
    root = attempt/ROOT
    output = ld[ld.index('-o')+1]
    return root,working,output,ld,driver,compile,logfile


def replay(attempt,side,work):
    root,working,output,ld,driver,compile,logfile = locate(attempt,side)
    work.mkdir(parents=True,exist_ok=True)
    linked = root / working.lstrip('/') / output
    archive = root / ARCHIVE.lstrip('/')
    owner = subprocess.check_output(['rpm','--root',root,'--dbpath','/var/lib/rpm','-qf',ARCHIVE,
                                     '--qf','%{NEVRA}|%{VCS}|%{SOURCERPM}\n'],
                                    text=True,stderr=subprocess.PIPE).strip().split('|')
    args = list(ld)
    args[args.index('-o')+1] = '/tmp/diagnostic-output.so'
    dependency_file_redirected = False
    for i,arg in enumerate(args):
        if arg.startswith('--dependency-file='):
            args[i] = '--dependency-file=/tmp/replay-link.d'
            dependency_file_redirected = True
        elif arg=='--dependency-file':
            args[i+1] = '/tmp/replay-link.d'
            dependency_file_redirected = True
    args.extend(('--why-extract=/tmp/why-extract.tsv','-Map=/tmp/link.map'))
    tool = root/'emul/usr/bin/lld'
    with (work/'replay.log').open('wb') as log:
        result = subprocess.run(['bwrap','--unshare-net','--unshare-pid','--die-with-parent',
                                 '--ro-bind',str(root),'/', '--dev','/dev','--proc','/proc',
                                 '--bind',str(work),'/tmp','--chdir',working,'--clearenv',
                                 '--argv0',args[0],'--','/emul/usr/bin/lld',*args[1:]],
                                stdout=log,stderr=subprocess.STDOUT)
    replayed = work/'diagnostic-output.so'
    generated = sha(replayed) if replayed.is_file() else ''
    original = sha(linked)
    replayed.unlink(missing_ok=True)
    facts = dict(side=side,dso=Path(output).name,archive=ARCHIVE,archive_sha256=sha(archive),
                 rpm=owner[0],vcs=owner[1],srpm=owner[2],saved_execve_sha256=sha(logfile),
                 lld_accel_sha256=sha(tool),replay_exit=result.returncode,
                 original_unstripped_sha256=original,replay_unstripped_sha256=generated,
                 byte_equal=original==generated,response_files=[a for a in ld if a.startswith('@')],
                 dependency_file_redirected=dependency_file_redirected,
                 tflite_compile_args=[x for x in compile if
                     any(y in x.lower() for y in ('tensorflow','tflite')) and x.startswith(('-I','-D'))],
                 target_flags=[x for x in compile if x.startswith(('-m','-Os','-std','-fPIC'))],
                 driver_link_args=[x for x in driver if x.startswith(('-Wl,','-rtlib','-unwindlib','-l','-L'))
                                   or x==ARCHIVE],
                 why_extract_sha256=sha(work/'why-extract.tsv') if not result.returncode else '',
                 map_sha256=sha(work/'link.map') if not result.returncode else '')
    (work/'replay-summary.json').write_text(json.dumps(facts,indent=2,sort_keys=True)+'\n')
    return facts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('inference','nnstreamer','scratch','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--run',choices=SIDES,nargs='+',default=list(SIDES))
    a = p.parse_args()
    facts = [replay(getattr(a,side),side,a.scratch/side) if side in a.run else
             json.loads((a.scratch/side/'replay-summary.json').read_text()) for side in SIDES]
    (a.output/'link-identities.json').write_text(json.dumps(facts,indent=2,sort_keys=True)+'\n')
    columns = ('side','dso','archive','rpm','srpm','vcs','archive_sha256','byte_equal')
    write_csv(a.output/'link-identities.csv',[{k:f[k] for k in columns} for f in facts])
    for row in facts:
        print(row['side'], row['replay_exit'],row['byte_equal'],row['archive_sha256'])
    raise SystemExit(any(row['replay_exit'] or not row['byte_equal'] for row in facts))


if __name__=='__main__':
    main()
