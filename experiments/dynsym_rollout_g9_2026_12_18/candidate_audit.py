#!/usr/bin/env python3
"""Audit successful compile/link argv and the remaining RPM ELF controls."""
import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import re

support = importlib.util.spec_from_file_location('g9_baseline',Path(__file__).with_name('baseline.py'))
baseline = importlib.util.module_from_spec(support)
support.loader.exec_module(baseline)
from baseline import elf_inventory, sha, trace, write_csv
from audit import installed

TARGET = baseline.TARGET
COMPILER = re.compile(r'(?:.*-)?clang(?:\+\+|-[0-9]+)?$')
LINKERS = {'ld.lld','lld','ld','ld.bfd','ld.gold'}
MAP_FLAGS = {'--version-script=g9-tflite.map','-Wl,--version-script=g9-tflite.map'}
VERSION_FLAGS = {'--undefined-version','-Wl,--undefined-version'}


def normalize(argument):
    # Meson's independent compiler-probe working directory uses mkdtemp.
    argument = re.sub(r'(?<=/meson-private/)(?:tmp[a-z0-9_]{8})(?=/|$)', 'TMP_PROBE', argument)
    argument = re.sub(r'(?<=/tmp/)tmp[a-z0-9_]{8}(?=/|$)','TMP_PROBE',argument)
    argument = re.sub(r'(/tmp/(?:sanitycheckc(?:pp)?|testfile)|/meson-private/TMP_PROBE/output\.exe)'
                      r'-[a-f0-9]{6}(?=\.|$)',r'\1-TMP_CC',argument)
    return re.sub(r'(?<=/tmp/cc)[a-zA-Z0-9]{6}(?=\.)','TMP_LLD',argument)


def calls(attempt):
    records = defaultdict(Counter)
    injected = []
    probes = Counter()
    for exe,args in trace(attempt/'logs/execve.log'):
        tool = Path(exe).name
        if tool not in LINKERS and not COMPILER.fullmatch(tool):
            continue
        output = args[args.index('-o')+1] if '-o' in args else ''
        kind = 'compile' if '-c' in args or '-cc1' in args else 'link' if output else 'probe'
        maps = [i for i,arg in enumerate(args) if arg in MAP_FLAGS]
        versions = [i for i,arg in enumerate(args) if arg in VERSION_FLAGS]
        if maps or versions:
            injected.append(dict(exe=exe,output=output,kind=kind,maps=len(maps),versions=len(versions)))
        if kind == 'probe':
            probes[exe] += 1
            continue
        omitted = set(maps+versions)
        records[kind][(exe,tuple(normalize(arg) for i,arg in enumerate(args) if i not in omitted))] += 1
    return records,injected,probes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','candidate','payloads','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    original = baseline.rpms(a.baseline/baseline.RPM_DIR)
    changed = baseline.rpms(a.candidate/baseline.RPM_DIR)
    if original.keys()!=changed.keys():
        raise ValueError('candidate RPM names differ')
    files = []
    filter_changed = False
    for name,rpm in changed.items():
        expected = elf_inventory(a.payloads/'baseline'/name)
        actual = baseline.extract(rpm,a.payloads/'candidate'/name)
        for path in sorted(expected.keys() | actual.keys()):
            b = sha(expected[path]) if path in expected else ''
            c = sha(actual[path]) if path in actual else ''
            if Path(path).name==TARGET:
                filter_changed = bool(b and c and b!=c)
            else:
                files.append(dict(rpm=name,elf=path,baseline_sha256=b,candidate_sha256=c,equal=bool(b) and b==c))
    write_csv(a.output/'control-elf.csv',files)
    before,bflags,bprobes = calls(a.baseline)
    after,cflags,cprobes = calls(a.candidate)
    argv = {kind:dict(baseline=before[kind].total(),candidate=after[kind].total(),equal=before[kind]==after[kind])
            for kind in sorted(before.keys() | after.keys())}
    layers = Counter(x['exe'] for x in cflags)
    link_pair = all(layers[k]==1 for k in ['/usr/bin/ld.lld','/emul//usr/bin/lld'])
    scope = (link_pair and not bflags and all(
        x['kind']=='link' and Path(x['output']).name==TARGET and x['maps']==x['versions']==1
        for x in cflags))
    left,right = installed(a.baseline),installed(a.candidate)
    tools = {p:sha(a.baseline/baseline.GUEST/p)==sha(a.candidate/baseline.GUEST/p)
             for p in baseline.TOOLCHAIN}
    sources = {}
    for name in ('nnstreamer-2.7.0.tar','nnstreamer.manifest'):
        sources[name] = (sha(a.baseline/'source-repo/packaging'/name)
                         ==sha(a.candidate/'source-repo/packaging'/name))
    status = dict(build_exit=int((a.candidate/'logs/exit-code.txt').read_text()),
                  rpm_identity_pass=left==right and left.total()==345,
                  installed_count=left.total(),tool_identity=tools,source_identity=sources,
                  argv=argv,scope_pass=scope,approved_flags=cflags,
                  tool_queries_equal=bprobes==cprobes,filter_changed=filter_changed,
                  controls=len(files),identical_controls=sum(r['equal'] for r in files),
                  build_log_sha256=sha(a.candidate/'logs/build.log'),
                  trace_sha256=sha(a.candidate/'logs/execve.log'))
    status['pass'] = (status['build_exit']==0 and status['rpm_identity_pass'] and scope and filter_changed
                      and all(tools.values()) and all(sources.values()) and all(r['equal'] for r in argv.values())
                      and status['identical_controls']==status['controls'])
    (a.output/'candidate-audit.json').write_text(json.dumps(status,indent=2,sort_keys=True)+'\n')
    if not all(v['equal'] for v in argv.values()):
        # Full argv enter only the private experiment directory for diagnosis.
        unmatched = {k:dict(baseline=[list(item) for item in (before[k]-after[k]).elements()],
                            candidate=[list(item) for item in (after[k]-before[k]).elements()]) for k in argv}
        (a.payloads/'private-unmatched-argv.json').write_text(json.dumps(unmatched,indent=2)+'\n')
    print(json.dumps(status,sort_keys=True))
    raise SystemExit(not status['pass'])


if __name__=='__main__':
    main()
