#!/usr/bin/env python3
"""Read-only SDB pull of bounded, inode-matched mapped ELF into local storage."""
import argparse
import csv
import hashlib
from pathlib import Path
import re
import subprocess


def remote(device, *args):
    result = subprocess.run(['sdb', '-s', device, *args], capture_output=True, timeout=45)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device', required=True)
    p.add_argument('--hotspots', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    files = a.output / 'elf-files'
    files.mkdir(exist_ok=True)
    ordered = sorted(csv.DictReader(a.hotspots.open()),
                     key=lambda x: float(x['private_dirty_kib_median']), reverse=True)
    manifest = []
    attempts = []
    for rec in ordered:
        if len(manifest) >= 30 or len(attempts) >= 50:
            break
        path = rec['path']
        if not path.startswith(('/usr/', '/hal/')) or path.endswith(' (deleted)'):
            continue
        probe = remote(a.device, 'shell', 'stat -c "%D %i" ' +
                       "'" + path.replace("'", "'\\''") + "'")
        stat = probe.stdout.decode(errors='replace').replace('\r', '').strip()
        expected = rec['dev'].replace(':','').lower() + ' ' + rec['inode']
        if probe.returncode or stat.lower() != expected:
            attempts.append({'path':path,'status':'INODE_CHANGED_OR_UNREADABLE'})
            continue
        tmp = files / f'pull-{len(attempts)+1:02d}.local.tmp'
        pulled = remote(a.device, 'pull', path, str(tmp))
        if pulled.returncode or not tmp.exists():
            attempts.append({'path':path,'status':'PULL_FAILED'})
            continue
        data = tmp.read_bytes()
        if data[:4] != b'\x7fELF' or len(data)<20 or data[4] != 1 or data[5] != 1 or int.from_bytes(data[18:20],'little') != 40:
            attempts.append({'path':path,'status':'NOT_ARM_ELF32'})
            tmp.unlink()
            continue
        digest = hashlib.sha256(data).hexdigest()
        check = remote(a.device, 'shell', 'sha256sum ' +
                       "'" + path.replace("'", "'\\''") + "'")
        if check.returncode or not check.stdout.decode(errors='replace').startswith(digest):
            attempts.append({'path':path,'status':'COPY_SHA_MISMATCH'})
            tmp.unlink()
            continue
        final = files / digest
        if final.exists():
            tmp.unlink()
        else:
            tmp.rename(final)
        manifest.append({'path':path,'sha256':digest,'dev':rec['dev'],
                         'inode':rec['inode'],'mapped_processes':rec['mapped_processes_max'],
                         'private_dirty_kib':rec['private_dirty_kib_median'],
                         'pss_kib':rec['pss_kib_median']})
        attempts.append({'path':path,'status':'MATCHED_ELF','sha256':digest})
        print(len(manifest),path,'complete',flush=True)
        with (a.output/'manifest.local.csv').open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(manifest[0]))
            writer.writeheader();writer.writerows(manifest)
    with (a.output/'pull-attempts.local.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=('path','status','sha256'))
        writer.writeheader();writer.writerows(attempts)
    if len(manifest)!=30:
        raise SystemExit(f'only {len(manifest)} of 30 mapped ARM ELF copied')


if __name__=='__main__':
    main()
