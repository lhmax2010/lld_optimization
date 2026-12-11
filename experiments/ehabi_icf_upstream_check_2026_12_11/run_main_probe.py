#!/usr/bin/env python3
"""Replay one saved ARM link through original, main, repair and v2 LLDs."""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import sys


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def main():
    p = argparse.ArgumentParser()
    for flag in ('root', 'scratch', 'link-plan', 'qemu', 'r0-expected', 'main-lld'):
        p.add_argument('--' + flag, required=True)
    for flag in ('formal-lld', 'v2-lld'):
        p.add_argument('--' + flag)
    a = p.parse_args()
    root, scratch = Path(a.root).resolve(), Path(a.scratch).resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    helper = Path(__file__).resolve().parents[1] / 'ehabi_icf_v2_2026_12_11/runtime/run_probe.py'
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('h1_probe', helper)
    h1 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h1)
    lines = [x for x in Path(a.link_plan).read_text().splitlines() if x.startswith(' "/usr/bin/ld.lld"')]
    if len(lines) != 1:
        raise SystemExit('saved Clang -### link argv missing or ambiguous')
    argv = shlex.split(lines[0])[1:]
    if '--icf=safe' not in argv or '--print-icf-sections' not in argv:
        raise SystemExit('saved ICF link options missing')
    original = [('r0', None), ('main', Path(a.main_lld).resolve())]
    if a.formal_lld:
        original.append(('formal', Path(a.formal_lld).resolve()))
    if a.v2_lld:
        original.append(('v2', Path(a.v2_lld).resolve()))
    rows = []
    for name, linker in original:
        args = argv.copy()
        args[args.index('-o') + 1] = '/var/tmp/out/probe-' + ('original' if name == 'r0' else name)
        output = scratch / ('probe-' + ('original' if name == 'r0' else name))
        rc = h1.run(h1.sandbox(root, scratch, linker, args), scratch / ('link-' + name), 120)
        row = dict(variant=name, link_exit=rc, linker_sha256=sha(linker or root/'usr/bin/ld.lld'))
        if rc != 0 or not output.is_file():
            rows.append(row)
            break
        row.update(elf_sha256=sha(output), elf_bytes=output.stat().st_size)
        if name == 'r0' and row['elf_sha256'] != a.r0_expected:
            rows.append(row)
            break
        for case in ('catch', 'terminate', 'cancel'):
            cmd = [a.qemu, '-cpu', 'cortex-a9', '-L', str(root), str(output)]
            if case != 'catch':
                cmd.append(case)
            result = h1.run(cmd, scratch / (name + '-' + case), 15)
            stdout = (scratch / (name + '-' + case + '.stdout')).read_text(errors='replace').strip()
            row[case + '_exit'] = result
            row[case + '_output'] = stdout.replace('\n', ' | ')[:160]
        rows.append(row)
    with (scratch / 'main-probe-results.csv').open('w', newline='') as f:
        fields = list(dict.fromkeys(k for r in rows for k in r))
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)
    print(json.dumps(rows, indent=2))


if __name__ == '__main__':
    main()
