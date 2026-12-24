#!/usr/bin/env python3
"""Check compiler/linker comments for every SHA-bound Chromium runtime ELF."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
audit=runpy.run_path(str(HERE/'w1-audit.py'))
from elf_image import Elf
from ext4_ro import Ext4


def producers(path):
    counts = Counter()
    with subprocess.Popen(['readelf','--debug-dump=info','--dwarf-depth=1',str(path)],
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          text=True,errors='replace') as proc:
        for line in proc.stdout:
            if 'DW_AT_producer' not in line:
                continue
            if 'efe9a8c954' in line and 'clang version 22.0.0' in line:
                label = 'vendor_clang_22.0.0git'
            elif '22.1.8' in line and 'clang' in line.lower():
                label = 'clang_22.1.8'
            elif 'rustc version' in line:
                label = 'rust'
            elif 'clang' in line.lower():
                label = 'other_clang'
            elif 'GNU' in line:
                label = 'gnu'
            else:
                label = 'unidentified'
            counts[label] += 1
        if proc.wait():
            raise RuntimeError(f'cannot read DWARF producers: {path.name}')
    return counts


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rootfs',type=Path)
    parser.add_argument('debug_root',type=Path)
    parser.add_argument('k1_evidence',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    with args.k1_evidence.open(newline='') as stream:
        index={r['path']:r for r in csv.DictReader(stream) if r['source_package']=='chromium-efl'}
    fs=Ext4(args.rootfs)
    results=[]
    for path,inode in fs.walk():
        if path not in index:
            continue
        data=fs.read(inode)
        assert hashlib.sha256(data).hexdigest()==index[path]['sha256']
        debug=args.debug_root/'usr/lib/debug'/(path.lstrip('/')+'.debug')
        with audit['mapped'](debug) as e:
            row=audit['match'](Elf(data),e)
            row['elf']=Path(path).name
            row['elf_sha256']=index[path]['sha256']
            row['comments']=(e.section_data('.comment').decode(errors='replace').strip('\0').split('\0')
                             if '.comment' in e.sections else [])
        row['dwarf_producer_counts'] = producers(debug)
        results.append(row)
    assert len(results)==len(index)==16
    audit['k1']['inputs']['save_json'](args.output, sorted(results,key=lambda r:r['elf']))
    print('Verified exact runtime/debuginfo pairs:',len(results))


if __name__=='__main__':
    main()
