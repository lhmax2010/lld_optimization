#!/usr/bin/env python3
"""Check all saved I-1b final links against the exact I-1b L2 ELF outputs."""
import argparse
import csv
import filecmp
import importlib.util
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('i1b_replay', HERE/'replay_links.py')
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('work', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    work = args.work.resolve()
    linker = work/'i2/linker/ld.lld'
    scratch = work/'i2/replays'
    records = json.loads((work/'i1b/baseline-links.local.json').read_text())
    with (HERE/'l2-replay.csv').open() as stream:
        prior_runs = list(csv.DictReader(stream))
    with (HERE/'l0-replay.csv').open() as stream:
        l0_runs = list(csv.DictReader(stream))
    if not len(records)==len(prior_runs)==len(l0_runs)==14:
        raise ValueError('expected all fourteen saved I-1b final links')
    scratch.mkdir()
    rows = []
    for index, (record, prior, l0) in enumerate(zip(records, prior_runs, l0_runs),1):
        target = Path(record['target'])
        if not (target.name==prior['elf']==l0['elf'] and prior['exit']==l0['exit']=='0'
                and l0['byte_equal']=='True' and record['output_sha256']==l0['new_sha256']):
            raise ValueError(f'{target.name}: invalid saved I-1b gate evidence')
        root = Path(record['root'])
        original = root/str(target).lstrip('/') if target.is_absolute() else root/record['cwd'].lstrip('/')/target
        if replay.sha(original)!=record['output_sha256']:
            raise ValueError(f'{target.name}: saved I-1b baseline output SHA drift')
        previous = work/'i1b/replay-L2'/f'{index:03d}'/'output.elf'
        if replay.sha(previous)!=prior['new_sha256']:
            raise ValueError(f'{target.name}: saved L2 output SHA drift')
        out = scratch/f'{index:03d}'
        out.mkdir()
        rc = replay.invoke(record, linker, out, folds=True)
        candidate = out/'output.elf'
        built = candidate.is_file() and rc==0
        equal = built and filecmp.cmp(previous,candidate,shallow=False)
        rows.append(dict(elf=target.name,exit=rc,i1b_l2_sha256=prior['new_sha256'],
                         i2_sha256=replay.sha(candidate) if built else '',byte_equal=equal,
                         diagnostics_sha256=replay.sha(out/'R4.stdout')))
    replay.write_csv(args.output/'i2-replay.csv',rows)
    summary = dict(linker_sha256=replay.sha(linker),expected=len(records),
                   linked=sum(row['exit']==0 for row in rows),byte_equal=sum(row['byte_equal'] for row in rows))
    (args.output/'i2-replay-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,sort_keys=True))
    raise SystemExit(summary['byte_equal']!=summary['expected'])


if __name__=='__main__':
    main()
