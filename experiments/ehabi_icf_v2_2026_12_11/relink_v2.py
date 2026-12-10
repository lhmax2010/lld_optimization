#!/usr/bin/env python3
"""Serial v2 LLD re-links from saved exact R0 inputs. Manifest stays local."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def links(trace):
    out = {}
    for line in trace.open(errors='replace'):
        if 'execve("/emul//usr/bin/lld"' not in line:
            continue
        match = re.search(r'execve\("[^"]+", (\[.*\]), 0x', line)
        if not match:
            continue
        try:
            argv = json.loads(match[1])
        except json.JSONDecodeError:
            continue
        if '-o' in argv:
            out[argv[argv.index('-o') + 1]] = argv
    return out


def invoke(item, args, lld, dest):
    tokens = list(args[1:])
    tokens[tokens.index('-o') + 1] = '/var/tmp/out/R4.elf'
    tokens += ['--icf=safe', '--print-icf-sections']
    root, cwd = Path(item['root']), item['cwd']
    cmd = ['bwrap', '--die-with-parent', '--unshare-user', '--uid', '0', '--gid', '0',
           '--unshare-net', '--ro-bind', str(root.resolve()), '/', '--tmpfs', '/var/tmp',
           '--dir', '/var/tmp/out', '--bind', str(dest.resolve()), '/var/tmp/out',
           '--dir', '/var/tmp/host', '--ro-bind', '/lib/x86_64-linux-gnu', '/var/tmp/host/lib',
           '--ro-bind', '/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2', '/var/tmp/host/ld.so',
           '--ro-bind', str(lld.resolve()), '/var/tmp/host/ld.lld',
           '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--chdir', cwd]
    dep = next((x.split('=', 1)[1] for x in tokens if x.startswith('--dependency-file=')), None)
    if dep:
        path = Path(dep) if dep.startswith('/') else Path(cwd) / dep
        if not (root / path.relative_to('/')).is_file():
            raise ValueError('dependency-file overlay prerequisite absent')
        local = dest / 'R4.dependency-file'
        local.touch()
        cmd += ['--bind', str(local.resolve()), str(path)]
    cmd += ['/var/tmp/host/ld.so', '--library-path', '/var/tmp/host/lib', '/var/tmp/host/ld.lld', *tokens]
    with (dest / 'R4.stdout').open('wb') as stdout, (dest / 'R4.stderr').open('wb') as stderr:
        try:
            return subprocess.run(cmd, stdout=stdout, stderr=stderr, timeout=600).returncode
        except subprocess.TimeoutExpired:
            return 'TIMEOUT'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--dali-trace', type=Path, required=True)
    p.add_argument('--gst-trace', type=Path, required=True)
    p.add_argument('--lld', type=Path, required=True)
    p.add_argument('--results', type=Path, required=True)
    p.add_argument('--csv', type=Path, required=True)
    a = p.parse_args()
    traces = {'Dali3': links(a.dali_trace), 'GStreamer': links(a.gst_trace)}
    manifest = json.loads(a.manifest.read_text())
    a.results.mkdir(parents=True, exist_ok=True)
    rows, audit_manifest = [], []
    for index, item in enumerate(manifest, 1):
        component = item['component']
        source = Path(item['results'])
        prior = json.loads((source / 'result.json').read_text())
        original = Path(item['root']) / item['cwd'].lstrip('/') / item['target']
        old_lld = Path(item['root']) / 'emul/usr/bin/lld'
        exact = (prior['r0_exact'] and sha(source / 'R0.elf') == prior['original_sha256']
                 and sha(original) == prior['original_sha256']
                 and sha(old_lld) == prior['old_lld_sha256'])
        label = hashlib.sha256((component + '\0' + item['target']).encode()).hexdigest()[:16]
        dest = a.results / label
        dest.mkdir(exist_ok=True)
        row = {'component': component, 'target': item['target'], 'r0_exact': exact,
               'original_sha256': prior['original_sha256'], 'v2_lld_sha256': sha(a.lld)}
        if not exact:
            row['status'] = 'EXCLUDED_R0_MISMATCH'
        else:
            trace = traces['Dali3' if component.startswith('Dali3') else 'GStreamer']
            argv = trace.get(item['target'])
            if argv is None:
                row['status'] = 'MISSING_LINK_ARGV'
            else:
                code = invoke(item, argv, a.lld, dest)
                elf = dest / 'R4.elf'
                row.update(status='PASS' if code == 0 else 'LINK_FAILED', returncode=code,
                           r4_sha256=sha(elf) if elf.is_file() else '',
                           r4_bytes=elf.stat().st_size if elf.is_file() else '')
                audit_manifest.append({**item, 'results': str(dest)})
        rows.append(row)
        print(f'{index}/{len(manifest)} {row["status"]} {item["target"]}', flush=True)
        (dest / 'v2-result.json').write_text(json.dumps(row, indent=2) + '\n')
    fields = sorted({k for row in rows for k in row})
    a.csv.parent.mkdir(parents=True, exist_ok=True)
    with a.csv.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (a.results / 'audit-manifest.local.json').write_text(json.dumps(audit_manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
