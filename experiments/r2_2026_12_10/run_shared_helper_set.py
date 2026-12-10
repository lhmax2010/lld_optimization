#!/usr/bin/env python3
"""Serial saved-link replay and static ABI census for selected native ELF."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'overnight_2026_12_10'))
from analyze_libcall_relink import metadata, readelf


def sections(path):
    text = readelf(path, '-S')
    out = {}
    for line in text.splitlines():
        m = re.match(r'\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-f]+\s+[0-9a-f]+\s+([0-9a-f]+)', line)
        if m:
            out[m[1]] = int(m[2], 16)
    return out


def imports(meta, archive):
    helper, other = set(), set()
    for name, typ, binding, visibility in meta['imports']:
        (helper if name.split('@', 1)[0] in archive or '@GCC_' in name else other).add(name)
    return helper, other


def analyze(target, directory, llvm_readelf, archive):
    replay = json.loads((directory / 'result.json').read_text())
    row = {'target': target, 'status': 'RELINK_FAILED', 'r0_exact': replay['r0_exact'],
           'original_sha256': replay['original_sha256'], 'lld_sha256': replay['lld_sha256']}
    if not replay['r0_exact'] or len(replay['records']) != 2 or replay['records'][1]['returncode'] != 0:
        row['status'] = 'BASELINE_MISMATCH' if not replay['r0_exact'] else 'CANDIDATE_LINK_FAILED'
        return row
    a, b = [metadata(directory / f'{arm}.elf', llvm_readelf) for arm in ('R0', 'R1')]
    aa, bb = [sections(directory / f'{arm}.elf') for arm in ('R0', 'R1')]
    ha, oa = imports(a, archive)
    hb, ob = imports(b, archive)
    for k in ('bytes', 'text', 'load_file_bytes'):
        row[k + '_r0'] = a[k]
        row[k + '_r1'] = b[k]
        row[k + '_delta'] = b[k] - a[k]
    for k in ('.plt', '.got', '.rel.plt', '.dynsym', '.dynstr', '.gnu.version_r'):
        row[k + '_r0'] = aa.get(k, 0)
        row[k + '_r1'] = bb.get(k, 0)
        row[k + '_delta'] = bb.get(k, 0) - aa.get(k, 0)
    row.update(helper_imports_r0=len(ha), helper_imports_r1=len(hb),
               helper_imports_added=';'.join(sorted(hb - ha)),
               other_imports_added=';'.join(sorted(ob - oa)),
               other_imports_removed=';'.join(sorted(oa - ob)),
               needed_changed=a['needed'] != b['needed'],
               new_libgcc_s='libgcc_s.so.1' not in a['needed'] and 'libgcc_s.so.1' in b['needed'],
               soname_changed=a['soname'] != b['soname'],
               exports_changed=a['exports'] != b['exports'],
               security_changed=a['security'] != b['security'],
               unwind_ok=a['unwind_ok'] and b['unwind_ok'],
               extracted_libgcc_r0=sum('libgcc.a' in l for l in (directory / 'R0.why').read_text().splitlines()),
               extracted_libgcc_r1=sum('libgcc.a' in l for l in (directory / 'R1.why').read_text().splitlines()),
               r1_sha256=replay['records'][1]['sha256'])
    row['status'] = 'ABI_DIFF' if (oa != ob or row['needed_changed'] or row['soname_changed'] or
                                  row['exports_changed'] or row['security_changed'] or not row['unwind_ok']) else 'AUDITED'
    return row


def main():
    p = argparse.ArgumentParser()
    for name in ('root', 'trace', 'results', 'targets', 'archive-symbols', 'llvm-readelf', 'csv'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--cwd', required=True)
    a = p.parse_args()
    targets = json.loads(a.targets.read_text())['targets']
    archive = set(json.loads(a.archive_symbols.read_text()))
    rows = []
    for i, target in enumerate(targets, 1):
        label = hashlib.sha256(target.encode()).hexdigest()[:12]
        directory = a.results / label
        if not (directory / 'result.json').is_file():
            cmd = [sys.executable, str(Path(__file__).with_name('relink_shared_helpers.py')),
                   '--root', str(a.root), '--trace', str(a.trace), '--cwd', a.cwd,
                   '--target', target, '--results', str(directory)]
            run = subprocess.run(cmd, capture_output=True, text=True)
            if run.returncode:
                rows.append({'target': target, 'status': 'RELINK_EXEC_ERROR', 'detail': run.stderr[-500:]})
                print(f'{i}/{len(targets)} RELINK_EXEC_ERROR {target}', flush=True)
                continue
        try:
            row = analyze(target, directory, a.llvm_readelf, archive)
        except Exception as exc:
            row = {'target': target, 'status': 'ANALYSIS_ERROR', 'detail': str(exc)}
        rows.append(row)
        print(f'{i}/{len(targets)} {row["status"]} {target}', flush=True)
        a.results.mkdir(parents=True, exist_ok=True)
        (a.results / 'progress.json').write_text(json.dumps(rows, indent=2) + '\n')
    fields = sorted({k for row in rows for k in row})
    a.csv.parent.mkdir(parents=True, exist_ok=True)
    with a.csv.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
