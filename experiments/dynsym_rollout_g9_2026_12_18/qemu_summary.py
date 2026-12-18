#!/usr/bin/env python3
"""Summarize GTest case sets and verify each sandbox loaded its own filter."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

SUITES = ('unittest_tizen_tensorflow2_lite',
          'unittest_tizen_tensorflow2_lite-set','unittest_filter_tensorflow2_lite')
SIDES = ('baseline','candidate')
FILTER = '/usr/lib/nnstreamer/filters/libnnstreamer_filter_tensorflow2-lite.so'
QEMU = '3e9b54467ec0bce360fc7faa11ab8fc40fa99c2fc6be3e6a1cc6bf5502d4a636'
MODEL_CASES = {'invoke','quantModelResult','floatModelResult','manyInOutModel'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def csv_write(path,rows,fields=None):
    with path.open('w',newline='') as f:
        w = csv.DictWriter(f,fieldnames=fields or list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def gtest(trial):
    xml = trial/'gtest.xml'
    if not xml.is_file():
        return []
    document = ET.parse(xml)
    results = []
    for entry in document.findall('.//testcase'):
        fail = entry.find('failure')
        skip = entry.find('skipped')
        status = ('FAIL' if fail is not None else 'SKIP' if skip is not None
                  or entry.get('status')!='run' else 'PASS')
        name = entry.attrib['name']
        reason = (fail.attrib.get('message','').splitlines() if fail is not None else [])
        # Keep failure diagnostics concise and remove private or compile-time paths.
        reason = ' | '.join(re.sub(r'/(?:home|opt/nvme-home)/[^\s:]+','<path>',r) for r in reason[:4])
        results.append(dict(case=f"{entry.attrib['classname']}.{name}",
                            short_name=name,status=status,reason=reason,
                            category='CPU_XNNPACK_4_THREADS' if name=='floatModelXNNPACKResult'
                            else 'FIXED_MODEL_INFERENCE' if name in MODEL_CASES else 'FUNCTIONAL'))
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('runs','assembly','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    identity = json.loads(a.assembly.read_text())
    program = (a.runs/'qemu-version.txt').read_text().strip()
    if not program.startswith('qemu-arm version 8.2.2'):
        raise ValueError('unexpected QEMU version')
    data = [(a.runs/f'fixtures-{repeat}-{side}.sha256').read_text()
            for repeat in (1,2) for side in SIDES]
    same_fixtures = len(set(data))==1
    fixture_rows = [dict(path=path.removeprefix('./'),sha256=digest)
                    for line in data[0].splitlines() for digest,path in [line.split(maxsplit=1)]]
    csv_write(a.output/'fixture-sha256.csv',fixture_rows)
    trials,cases,matrix = [],[],{}
    fixed_model = set()
    for repeat in (1,2):
        for side in SIDES:
            for suite in SUITES:
                t = a.runs/str(repeat)/side/suite
                status = int((t/'exit-code').read_text())
                observed = gtest(t)
                loader = sorted(t.glob('loader.*'))
                logs = '\n'.join(f.read_text(errors='replace') for f in loader)
                expected_sha = identity['filter_sha256'][side]
                shas = {(t/f'filter-{stage}.sha256').read_text().strip() for stage in ('before','after')}
                full_mapping = f'file={FILTER} [0];  generating link map' in logs
                init = f'calling init: {FILTER}' in logs
                all_load_paths = set(re.findall(
                    r'file=(\S*libnnstreamer_filter_tensorflow2-lite\.so)\s+\[0\];\s+generating link map',logs))
                unique_filter = full_mapping and init and all_load_paths=={FILTER} and shas=={expected_sha}
                counts = Counter(r['status'] for r in observed)
                coherent = bool(observed) and status==int(counts['FAIL']>0)
                matrix[repeat,side,suite] = {r['case']:r['status'] for r in observed}
                fixed_model.update((side,repeat) for r in observed
                                   if r['category']=='FIXED_MODEL_INFERENCE' and r['status']=='PASS')
                trials.append(dict(repeat=repeat,side=side,suite=suite,exit=status,passed=counts['PASS'],
                                   failed=counts['FAIL'],skipped=counts['SKIP'],case_data_complete=coherent,
                                   filter_path=FILTER if full_mapping else '',filter_sha256=expected_sha,
                                   loader_mapping_pass=unique_filter,test_sha256=(t/'test.sha256').read_text().strip(),
                                   loader_log_sha256=';'.join(sha(h) for h in loader)))
                cases.extend(dict(repeat=repeat,side=side,suite=suite,**result) for result in observed)
    only_candidate = []
    both_failed = []
    equal_sets = True
    repeat_stable = True
    for suite in SUITES:
        for repeat in (1,2):
            b,c = (matrix[repeat,side,suite] for side in SIDES)
            equal_sets &= ({n for n,v in b.items() if v=='PASS'}=={n for n,v in c.items() if v=='PASS'})
            only_candidate.extend([repeat,suite,n] for n,v in c.items() if v=='FAIL' and b.get(n)!='FAIL')
            both_failed.extend([repeat,suite,n] for n in b if b[n]==c.get(n)=='FAIL')
        for side in SIDES:
            repeat_stable &= matrix[1,side,suite]==matrix[2,side,suite]
    csv_write(a.output/'qemu-trials.csv',trials)
    csv_write(a.output/'qemu-cases.csv',cases,('repeat','side','suite','case','short_name','status','reason','category'))
    expected_runs = {(side,i) for side in SIDES for i in (1,2)}
    result = dict(qemu_version=program,qemu_sha256=QEMU,identity=identity,
                  tests=SUITES,trials=len(trials),fixtures=len(fixture_rows),same_fixtures=same_fixtures,
                  equal_pass_sets=equal_sets,repeat_stable=repeat_stable,candidate_only_failures=only_candidate,
                  shared_failures=both_failed,fixed_model_inference=expected_runs <= fixed_model,
                  expected_filter_mapped=sum(r['loader_mapping_pass'] for r in trials),
                  cpu_xnnpack_4_threads=dict(Counter(x['status'] for x in cases if x['category']=='CPU_XNNPACK_4_THREADS')),
                  physical_accelerators='NOT_TESTED')
    result['pass'] = (equal_sets and repeat_stable and not only_candidate
                      and result['fixed_model_inference'] and same_fixtures
                      and all(r['loader_mapping_pass'] and r['case_data_complete'] for r in trials))
    (a.output/'qemu-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(not result['pass'])


if __name__=='__main__':
    main()
