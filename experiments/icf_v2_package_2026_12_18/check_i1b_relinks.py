#!/usr/bin/env python3
"""Summarize I-1b output sizes, strict ELF ABI, and strong imports."""
import argparse
import csv
from functools import lru_cache
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

EXPERIMENTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXPERIMENTS/'dynsym_rollout_g4_2026_12_17'))
from verify import elf

METRICS = ('ELF', '.text', '.ARM.exidx', '.ARM.extab', 'PT_LOAD_file')
ABI = ('soname', 'needed', 'version', 'runpath', 'exports', 'stack', 'relro', 'bind_now', 'textrel')


def resolve_guest(root, guest):
    pending = list(PurePosixPath(guest).parts[1:])
    resolved = []
    links = 0
    while pending:
        name = pending.pop(0)
        if name == '..':
            if resolved:
                resolved.pop()
            continue
        candidate = root.joinpath(*resolved, name)
        if candidate.is_symlink():
            links += 1
            if links > 40:
                raise ValueError('symlink loop')
            target = candidate.readlink()
            if target.is_absolute():
                resolved.clear()
                pending = list(target.parts[1:])+pending
            else:
                pending = list(target.parts)+pending
        else:
            resolved.append(name)
    end = root.joinpath(*resolved)
    return end if end.is_file() else None


def dependency_search(root):
    directories = ['/usr/lib', '/lib']
    configs = [root/'etc/ld.so.conf', *sorted((root/'etc/ld.so.conf.d').glob('*.conf'))]
    for path in configs:
        if path.is_file():
            for line in path.read_text().splitlines():
                name = line.partition('#')[0].strip()
                if name.startswith('/') and name not in directories:
                    directories.append(name)
    return directories


def strong_closure(path, overlay, root):
    defaults = dependency_search(root)
    queue = [(path, '/usr/lib')]
    visited, definitions, missing = set(), set(), set()
    while queue:
        file, origin = queue.pop()
        if file in visited:
            continue
        visited.add(file)
        item = elf(file)
        definitions.update(item['defnames'])
        directories = [x.replace('${ORIGIN}', origin).replace('$ORIGIN', origin)
                       for value in item['runpath'] for x in value.split(':')] + defaults
        for need in item['needed']:
            if need in overlay:
                queue.append((overlay[need], '/usr/lib'))
                continue
            hit = next(((found, directory) for directory in directories if directory.startswith('/')
                        and (found := resolve_guest(root, f'{directory}/{need}')) is not None), None)
            if hit:
                queue.append(hit)
            else:
                missing.add(need)
    required = elf(path)['strong']
    return dict(required=len(required), resolved=len(required & definitions),
                unresolved=sorted(required-definitions), missing_sonames=sorted(missing))


@lru_cache(maxsize=None)
def phdrs(path):
    out = subprocess.check_output(['readelf','-lW',path], text=True)
    return re.findall(r'^\s*LOAD\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+'
                      r'(0x[0-9a-f]+)\s+0x[0-9a-f]+\s+([RWE ]+)\s+0x[0-9a-f]+$',out,re.M)


def values(path):
    sections = elf(path)['sections']
    return dict(zip(METRICS,(path.stat().st_size, *(sections.get(n,0) for n in METRICS[1:-1]),
                             sum(int(size,16) for size,_ in phdrs(path)))))


def table(file, rows):
    with file.open('w',newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def size_row(name, metric, baseline_bytes, candidate_bytes):
    delta = candidate_bytes-baseline_bytes
    return dict(elf=name,metric=metric,baseline_bytes=baseline_bytes,candidate_bytes=candidate_bytes,
                delta_bytes=delta,change_percent=round(100*delta/baseline_bytes, 4) if baseline_bytes else '')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest','l0','l2','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    data = json.loads(a.manifest.read_text())
    if len(data) != 14 or len({r['root'] for r in data})!=1:
        raise ValueError('expected 14 links from the same frozen build root')
    target = Path(data[0]['root'])
    sides = [a.l0,a.l2]
    pairs = [tuple(s/f'{i+1:03d}'/'output.elf' for s in sides) for i in range(len(data))]
    overlays = [{} for _ in sides]
    for row, outputs in zip(data,pairs):
        name = Path(row['target']).name
        for overlay, output in zip(overlays,outputs):
            for alias in [name,*elf(output)['soname']]:
                if alias in overlay and overlay[alias]!=output:
                    raise ValueError(f'duplicate alias {alias}')
                overlay[alias] = output
    size, abi, unwind = [], [], []
    totals = {m:[0,0] for m in METRICS}
    runtime_totals = {m:[0,0] for m in METRICS}
    for row,(base,cand) in zip(data,pairs):
        name = Path(row['target']).name
        if hashlib.sha256(base.read_bytes()).hexdigest()!=row['output_sha256']:
            raise ValueError(f'L0 SHA discrepancy {name}')
        before, after = values(base),values(cand)
        for metric in METRICS:
            x,y=before[metric],after[metric]
            size.append(size_row(name,metric,x,y))
            totals[metric][0]+=x
            totals[metric][1]+=y
            if '.so' in name:
                runtime_totals[metric][0]+=x
                runtime_totals[metric][1]+=y
        old,new=elf(base),elf(cand)
        checks={key:old[key]==new[key] for key in ABI}
        checks['load_permissions'] = [m[1] for m in phdrs(base)]==[m[1] for m in phdrs(cand)]
        needed = [strong_closure(out,overlay,target) for out,overlay in zip((base,cand),overlays)]
        abi.append(dict(elf=name,strict_elf_abi=all(checks.values()), checks=checks,
                        baseline_strong=needed[0],candidate_strong=needed[1]))
        reader=subprocess.run(['readelf','--unwind',cand],capture_output=True)
        (cand.parent/'unwind.stdout').write_bytes(reader.stdout)
        (cand.parent/'unwind.stderr').write_bytes(reader.stderr)
        # readelf prints symbol names such as ThrowInvalidParamException.
        diagnostics = re.sub(rb'<[^>\n]*>', b'<symbol>',reader.stdout)+reader.stderr
        invalid = re.search(rb'\b(?:corrupt(?:ed)?|invalid|unhandled)\b|out of range|could not|failed',
                            diagnostics,re.I)
        unwind.append(dict(elf=name,parsed=reader.returncode==0 and not reader.stderr and not invalid,
                           exidx=(after['.ARM.exidx']>0),
                           stdout_sha256=hashlib.sha256(reader.stdout).hexdigest()))
    for metric,(x,y) in totals.items():
        size.append(size_row('all_14_unstripped_outputs',metric,x,y))
    for metric,(x,y) in runtime_totals.items():
        size.append(size_row('10_unstripped_runtime_dsos',metric,x,y))
    table(a.output/'i1b-size-ab.csv',size)
    table(a.output/'i1b-unwind.csv',unwind)
    (a.output/'i1b-elf-abi.json').write_text(json.dumps(abi,indent=2)+'\n')
    summary=dict(top3_elf=sorted((r for r in size if r['metric']=='ELF' and
                                 r['elf'] not in {'all_14_unstripped_outputs','10_unstripped_runtime_dsos'}),
                                key=lambda r:r['delta_bytes'])[:3],
                 totals=totals,runtime_totals=runtime_totals,strict_elf_abi=sum(r['strict_elf_abi'] for r in abi),
                 strong_resolved=sum(not r['candidate_strong']['unresolved'] and
                                     not r['candidate_strong']['missing_sonames'] for r in abi),
                 unwind_tables=sum(r['exidx'] for r in unwind),unwind_successes=sum(r['parsed'] for r in unwind),
                 rpm_size='NOT_TESTED',rpm_abi='NOT_TESTED')
    (a.output/'i1b-static-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,sort_keys=True))


if __name__=='__main__':
    main()
