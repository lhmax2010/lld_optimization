#!/usr/bin/env python3
"""Compare the installed Dali payload to the snapshot and preserve link inputs."""
import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re

HERE = Path(__file__).resolve().parent
loader = importlib.util.spec_from_file_location(
    'g9_baseline', HERE.parent/'dynsym_rollout_g9_2026_12_18/baseline.py')
base = importlib.util.module_from_spec(loader)
loader.loader.exec_module(base)
sha, trace, write_csv = base.sha, base.trace, base.write_csv
section_hashes = base.section_hashes

ACCEL_SHA = '95c7d1dad5a48978671416e329a63ba3140a40818f8cfa30394319c0667d2792'
BUILD_ROOT = Path('home/abuild/rpmbuild/BUILD/dali3-adaptor-3.0.0')
ICF_ARGS = ('--icf=safe','--icf=all')
TIMESTAMP_ELF = 'usr/lib/libdali3-adaptor.so.3.0.0'


def rpms(root):
    return {p.name:p for p in sorted(root.glob('dali*-adaptor-*.rpm'))
            if '-debuginfo-' not in p.name and '-debugsource-' not in p.name}


def registry(attempt,work):
    root = attempt/base.GUEST
    build = root/BUILD_ROOT
    directories = {build/'build/tizen'}
    directories.update(p.parent for p in build.rglob('CMakeCache.txt'))
    # Make's CMake subdirectory targets have a link.txt but no local cache.
    directories.update(p.parents[2] for p in build.rglob('link.txt')
                       if p.parent.parent.name=='CMakeFiles')
    links = []
    unresolved = []
    actual_paths = Counter()
    wrapped_targets = Counter()
    for executable,argv in trace(attempt/'logs/execve.log'):
        if '-o' not in argv or Path(executable).name not in {'ld.lld','lld','ld','ld.bfd','ld.gold'}:
            continue
        output = argv[argv.index('-o')+1]
        leaf = Path(output).name
        if leaf.startswith(('cmTC_','conftest')) or leaf in {'a.out','CMakeCCompilerId','CMakeCXXCompilerId'}:
            continue
        if executable in {'/usr/bin/ld.lld','/usr/bin/lld'}:
            wrapped_targets[output] += 1
            continue
        actual_paths[executable] += 1
        if re.sub(r'/+', '/', executable)!='/emul/usr/bin/lld':
            unresolved.append(dict(output=leaf,reason='unexpected_executing_linker',exe=executable))
            continue
        candidates = [d for d in directories
                      if (d/output).is_file()] if not output.startswith('/') else [
                          d for d in directories if (root/output.lstrip('/')).is_file()
                      ]
        candidates.sort(key=lambda d: (d!=build/'build/tizen',len(d.parts),str(d)))
        if not candidates:
            unresolved.append(dict(output=leaf,reason='output_not_preserved'))
            continue
        cwd = candidates[0]
        obj = cwd/output if not output.startswith('/') else root/output.lstrip('/')
        if len({(d/output).resolve() for d in candidates})>1 and not output.startswith('/'):
            unresolved.append(dict(output=leaf,reason='ambiguous_link_working_directory'))
            continue
        response = {}
        for token in argv:
            if token.startswith('@'):
                name = token[1:]
                path = root/name.lstrip('/') if name.startswith('/') else cwd/name
                if path.is_file():
                    response[name]=sha(path)
                else:
                    unresolved.append(dict(output=leaf,reason='response_not_preserved',response=Path(name).name))
        links.append(dict(target=output,output_sha256=sha(obj),argv=argv,response_files=response,
                          root=str(root),cwd=str(PurePosixPath('/')/cwd.relative_to(root))))
    (work/'baseline-links.local.json').write_text(json.dumps(links,indent=2,sort_keys=True)+'\n')
    public = [dict(elf=Path(x['target']).name,original_unstripped_sha256=x['output_sha256'],
                   argc=len(x['argv']),response_files=len(x['response_files']),
                   response_hashes=';'.join(sorted(x['response_files'].values())),
                   explicit_icf=any(t in ICF_ARGS for t in x['argv']))
              for x in links]
    counts = Counter(x['target'] for x in links)
    return public,unresolved,dict(actual_paths),counts==wrapped_targets


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('attempt','reference','scratch','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--i1b',action='store_true',help='Apply the nine-control-ELF environment gate')
    a = p.parse_args()
    original = rpms(a.reference)
    current = rpms(a.attempt/base.RPM_DIR)
    assert original
    rows = base.compare(original,current,a.scratch/'payloads')
    if not rows:
        raise ValueError('no runtime ELF rows')
    prefix = 'i1b-' if a.i1b else ''
    write_csv(a.output/f'{prefix}baseline-elf.csv',rows)
    public,issues,actual,paired = registry(a.attempt,a.scratch)
    if public:
        write_csv(a.output/f'{prefix}baseline-link-inventory.csv',public)
    digest = sha(a.attempt/base.GUEST/'emul/usr/bin/lld')
    logs = a.attempt/'logs'
    summary = dict(build_exit=int((logs/'exit-code.txt').read_text()),reference_rpms=len(original),
                   built_rpms=len(current),elf_count=len(rows),exact_elf=sum(r['equal'] for r in rows),
                   missing_rpms=sorted(original.keys()-current.keys()),extra_rpms=sorted(current.keys()-original.keys()),
                   accel_lld_sha256=digest,target_lld_sha256=sha(a.attempt/base.GUEST/'usr/bin/lld'),
                   actual_final_link_counts=actual,paired_target_and_accel=paired,unresolved_link_inputs=issues,
                   explicit_icf_count=sum(r['explicit_icf'] for r in public),
                   execve_sha256=sha(logs/'execve.log'),build_log_sha256=sha(logs/'build.log'))
    controls = [r for r in rows if not a.i1b or r['elf']!=TIMESTAMP_ELF]
    environment_pass = all(r['equal'] for r in controls)
    if a.i1b:
        environment_pass &= len(controls)==9 and len(rows)==10
        summary.update(environment_elf_count=len(controls),
                       environment_exact_elf=sum(r['equal'] for r in controls),
                       preserved_final_links=len(public),environment_pass=environment_pass)
    summary['pass'] = (summary['build_exit']==0 and environment_pass
                       and not summary['missing_rpms'] and not summary['extra_rpms']
                       and (len(public)==14 if a.i1b else bool(public))
                       and not issues and paired and digest==ACCEL_SHA
                       and {re.sub(r'/+', '/', path) for path in actual}=={'/emul/usr/bin/lld'}
                       and not summary['explicit_icf_count'])
    (a.output/f'{prefix}baseline-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,sort_keys=True))
    for row in rows:
        if not row['equal']:
            print(row['rpm'],row['elf'],row['changed_sections'],row['changed_segments'])
    raise SystemExit(not summary['pass'])


if __name__=='__main__':
    main()
