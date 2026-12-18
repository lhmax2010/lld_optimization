#!/usr/bin/env python3
"""Compare every non-debug RPM payload ELF to the published nnstreamer release."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'dynsym_rollout_g6_2026_12_17'))
from baseline import elf_inventory, section_hashes, sha, trace, write_csv

GUEST = Path('GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0')
RPM_DIR = Path('GBS-ROOT/local/repos/tizen_unified_standard/armv7l/RPMS')
TARGET = 'libnnstreamer_filter_tensorflow2-lite.so'
TOOLCHAIN = ('usr/bin/clang-22','usr/bin/lld','emul/usr/bin/clang-22','emul/usr/bin/lld')


def rpms(root):
    result = {}
    for path in sorted(root.rglob('nnstreamer-*.rpm')):
        if not re.search(r'-(?:debuginfo|debugsource)-',path.name):
            if path.name in result and sha(path) != sha(result[path.name]):
                raise ValueError(f'conflicting {path.name}')
            result[path.name] = path
    return result


def extract(rpm, where):
    where.mkdir(parents=True,exist_ok=True)
    with subprocess.Popen(['rpm2cpio',rpm],stdout=subprocess.PIPE) as cpio:
        subprocess.run(['cpio','--extract','--make-directories','--unconditional','--quiet',
                        '--no-absolute-filenames'],cwd=where,stdin=cpio.stdout,check=True)
        if cpio.wait() != 0:
            raise ValueError(rpm.name)
    return elf_inventory(where)


def segments(path):
    rows = subprocess.check_output(['readelf','-lW',path],text=True)
    result = {}
    data = path.read_bytes()
    for i,m in enumerate(re.finditer(
            r'^\s+(\w+)\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+'
            r'(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+([RWE ]*)\s+(0x[0-9a-f]+)$',rows,re.M)):
        start,size = int(m[2],16),int(m[5],16)
        result[f'{i}:{m[1]}'] = (m.group(),hashlib.sha256(data[start:start+size]).hexdigest())
    return result


def changed(before,after,details):
    x,y = details(before),details(after)
    return ';'.join(i for i in sorted(x.keys()|y.keys()) if x.get(i)!=y.get(i))


def compare(reference,built,where):
    rows = []
    for name in sorted(reference.keys() | built.keys()):
        a = extract(reference[name],where/'published'/name) if name in reference else {}
        b = extract(built[name],where/'baseline'/name) if name in built else {}
        for path in sorted(a.keys()|b.keys()):
            x,y = a.get(path),b.get(path)
            left,right = sha(x) if x else '',sha(y) if y else ''
            equal = bool(left) and left==right
            same_entry = bool(x and y)
            rows.append(dict(rpm=name,elf=path,published_sha256=left,baseline_sha256=right,equal=equal,
                             changed_sections=changed(x,y,section_hashes) if same_entry and not equal else '',
                             changed_segments=changed(x,y,segments) if same_entry and not equal else ''))
    return rows


def audit(attempt):
    tools = Counter()
    filter_lld = Counter()
    logs = attempt/'logs'
    for exe,args in trace(logs/'execve.log'):
        name = Path(exe).name
        if name in {'ld.lld','lld','ld','ld.bfd','ld.gold'} or 'clang' in name:
            if exe.startswith(('/usr/bin/','/emul/')):
                tools[exe] += 1
        if name in {'ld.lld','lld','ld','ld.bfd','ld.gold'} and '-o' in args:
            if Path(args[args.index('-o')+1]).name==TARGET:
                filter_lld[exe] += 1
    return dict(build_exit=int((logs/'exit-code.txt').read_text()),
                tool_exec_counts=tools,filter_link_exec_counts=filter_lld,
                toolchain_hashes={p:sha(attempt/GUEST/p) for p in TOOLCHAIN},
                build_log_sha256=sha(logs/'build.log'),execve_sha256=sha(logs/'execve.log'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('attempt','reference','extract','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    published = rpms(a.reference)
    local = rpms(a.attempt/RPM_DIR)
    rows = compare(published,local,a.extract)
    if not rows:
        raise ValueError('no ELF in comparison')
    write_csv(a.output/'baseline-elf.csv',rows)
    result = audit(a.attempt)
    result.update(reference_rpms=len(published),built_rpms=len(local),elf_count=len(rows),
                  identical=sum(r['equal'] for r in rows),
                  missing_rpms=sorted(published.keys()-local.keys()),
                  extra_rpms=sorted(local.keys()-published.keys()))
    result['pass'] = (result['build_exit']==0 and not result['missing_rpms'] and not result['extra_rpms']
                      and result['identical']==len(rows)
                      and any(Path(p).name in {'lld','ld.lld'} for p in result['filter_link_exec_counts'])
                      and all(Path(p).name in {'lld','ld.lld'} for p in result['filter_link_exec_counts']))
    (a.output/'baseline-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='tool_exec_counts'},sort_keys=True))
    for row in rows:
        if not row['equal']:
            print(row['rpm'],row['elf'],row['changed_sections'],row['changed_segments'])
    raise SystemExit(not result['pass'])


if __name__ == '__main__':
    main()
