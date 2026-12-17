#!/usr/bin/env python3
"""Replay saved package driver invocations with -###, without running LLD."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re
import subprocess

from l6_matrix import HELPER, OPT, final_link


def records(trace):
    for line in trace.open(errors='replace'):
        if not line.rstrip().endswith('= 0'):
            continue
        match = re.search(r'execve\("([^"]+)", (\[.*\]), 0x', line)
        if match:
            try:
                yield match[1], json.loads(match[2])
            except json.JSONDecodeError:
                continue


def package(trace, mode):
    drivers, links, response_only = {}, {}, []
    for exe, args in records(trace):
        driver = (exe == '/emul//usr/bin/clang-22' if mode == 'gstreamer'
                  else exe in ('/bin/armv7l-tizen-linux-gnueabi-clang',
                               '/bin/armv7l-tizen-linux-gnueabi-clang++'))
        linker = exe == ('/emul//usr/bin/lld' if mode == 'gstreamer' else '/usr/bin/ld.lld')
        if '-o' in args:
            target = args[args.index('-o') + 1]
            if driver and '-c' not in args:
                if mode == 'gstreamer' and target.startswith('subprojects/') and not args[0].endswith('++'):
                    drivers[target] = args
                if mode == 'grpc' and '-shared' in args:
                    drivers[target] = args
            if linker and (mode == 'gstreamer' and target.startswith('subprojects/') or
                           mode == 'grpc' and '-shared' in args):
                links[target] = args
        elif linker and len(args) == 2 and args[1].startswith('@/tmp/response-'):
            response_only.append(args)
    if mode == 'gstreamer':
        return {key: (drivers[key], links[key]) for key in links if key in drivers}
    missing = drivers.keys() - links.keys()
    if len(missing) == len(response_only) == 1:
        links[next(iter(missing))] = response_only[0]
    return {key:(args,links.get(key)) for key,args in drivers.items()}


def isolated(root, cwd, clang, driver):
    basename = Path(driver[0]).name
    if basename not in ('armv7l-tizen-linux-gnueabi-clang','armv7l-tizen-linux-gnueabi-clang++'):
        raise ValueError('unexpected saved driver basename')
    return ['bwrap','--die-with-parent','--unshare-user','--uid','0','--gid','0',
            '--unshare-net','--tmpfs','/',
            '--ro-bind',str(root/'emul'),'/emul',
            '--ro-bind',str(root/'usr'),'/usr',
            '--ro-bind',str(root/'home'),'/home',
            '--ro-bind',str(root/'etc'),'/etc',
            '--symlink','usr/lib','/lib',
            '--ro-bind','/usr/lib/x86_64-linux-gnu','/hostlib',
            '--ro-bind','/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2','/lib64/ld-linux-x86-64.so.2',
            '--ro-bind',str(clang),'/emul/usr/bin/clang-22',
            '--tmpfs','/tmp','--tmpfs','/var/tmp','--proc','/proc','--dev','/dev',
            '--clearenv','--setenv','PATH','/emul/usr/bin:/usr/bin',
            '--setenv','LD_LIBRARY_PATH','/hostlib','--chdir',cwd,
            '/emul/usr/bin/'+basename,*driver[1:],'-###']


def user_libraries(driver):
    tokens = []
    raw = iter(driver[1:])
    for arg in raw:
        if arg.startswith('-Wl,'):
            tokens.extend(arg[4:].split(','))
        elif arg == '-Xlinker':
            tokens.append(next(raw, ''))
        else:
            tokens.append(arg)
    return tokens.count('-lgcc')


def static_search(tokens):
    static = False
    stack = []
    for token in tokens:
        item = token.lstrip('-')
        if item in ('Bstatic','dn','non_shared','static'):
            static = True
        elif item in ('Bdynamic','dy','call_shared'):
            static = False
        elif item == 'push-state':
            stack.append(static)
        elif item == 'pop-state' and stack:
            static = stack.pop()
    return static


def expected_link(driver, baseline):
    generated = [i for i, item in enumerate(baseline) if item == '-lgcc'][user_libraries(driver):]
    suppressors = {'-static','-static-pie','-static-libgcc','-nostdlib','-nodefaultlibs',
                   '--rtlib=compiler-rt','-rtlib=compiler-rt','-fno-shared-libgcc-helpers'}
    if suppressors & set(driver):
        return baseline, 'suppressed by ' + ','.join(sorted(suppressors & set(driver)))
    if not generated:
        return baseline, 'no generated -lgcc'
    index = generated[0]
    if static_search(baseline[:index]):
        return baseline, 'static library search'
    return baseline[:index] + HELPER + baseline[index:], 'one insertion before generated -lgcc'


def first_delta(saved, actual):
    first = next((i for i,(a,b) in enumerate(zip(saved, actual)) if a!=b), min(len(saved),len(actual)))
    return f'token {first}: saved {saved[first:first+1]!r}, replay {actual[first:first+1]!r}'


def run_one(item):
    mode, key, driver, observed, root, cwd, clang = item
    command = isolated(root, cwd, clang, driver)
    base, candidate = [], []
    diagnostic = []
    try:
        for args in (command, command[:-1]+[OPT,'-###']):
            result = subprocess.run(args, capture_output=True, text=True, timeout=90)
            diagnostic.append(result.stderr)
            result.check_returncode()
            if len(diagnostic) == 1:
                base = final_link(result.stderr)
            else:
                candidate = final_link(result.stderr)
        wanted, reason = expected_link(driver, base)
        exact = base == observed
        option_good = candidate == wanted
        if not observed:
            reference = 'saved LLD argv absent'
        elif any(x.startswith('@/tmp/response-') for x in observed):
            reference = 'saved LLD execve contains a deleted temporary response file'
        else:
            reference = 'complete argv'
        error = []
        if not exact:
            error.append(reference if reference != 'complete argv' else first_delta(observed, base))
        if not option_good:
            error.append(first_delta(wanted, candidate))
        status = 'PASS' if exact and option_good else 'FAIL'
    except (subprocess.SubprocessError, ValueError) as error_obj:
        exact, option_good, status = False, False, 'FAIL'
        reason = 'could not generate paired link commands'
        error = [type(error_obj).__name__]
    row = dict(package=mode, target=key, driver=Path(driver[0]).name, no_option_exact=exact,
               option_delta_exact=option_good, expected=reason, status=status,
               failure='; '.join(error))
    return row, dict(row=row, saved=observed, replay=base, candidate=candidate, diagnostics=diagnostic)


def main():
    p = argparse.ArgumentParser()
    for option in ('gst-root','gst-trace','grpc-root','grpc-trace','clang','output'):
        p.add_argument('--'+option, required=True, type=Path)
    a = p.parse_args()
    a.output.mkdir(parents=True)
    tasks = []
    for mode, root, trace, cwd, count in (
        ('gstreamer',a.gst_root,a.gst_trace,'/home/abuild/rpmbuild/BUILD/gstreamer-1.24.11/build',157),
        ('grpc',a.grpc_root,a.grpc_trace,'/home/abuild/rpmbuild/BUILD/grpc-1.76.0/cmake/build',24),
    ):
        pairs = package(trace, mode)
        if len(pairs) != count:
            raise ValueError(f'{mode}: expected {count} saved jobs, found {len(pairs)}')
        tasks.extend((mode,key,*pair,root,cwd,a.clang) for key,pair in sorted(pairs.items()))
    with ThreadPoolExecutor(max_workers=4) as worker:
        results = list(worker.map(run_one, tasks))
    rows = [row for row,_ in results]
    with (a.output/'l6-replay.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (a.output/'full-replay.local.json').write_text(json.dumps([evidence for _,evidence in results],indent=2)+'\n')
    totals = {mode: dict(total=sum(row['package']==mode for row in rows),
                         passed=sum(row['package']==mode and row['status']=='PASS' for row in rows),
                         option_exact=sum(row['package']==mode and row['option_delta_exact'] for row in rows))
              for mode in ('gstreamer','grpc')}
    print(json.dumps(totals,sort_keys=True))
    for row in rows:
        if row['status']=='FAIL':
            print(row['package'],row['target'],row['failure'])


if __name__ == '__main__':
    main()
