#!/usr/bin/env python3
"""Report smaps VMAs overlapping file-backed PT_GNU_RELRO offsets.

VMA totals are an upper-bound proxy for RELRO pages when a VMA extends beyond
the RELRO span. They are never interpreted as exact per-section physical pages.
"""
import csv
import gzip
import importlib.util
import json
from pathlib import Path
import re

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[3]
spec=importlib.util.spec_from_file_location('g0_parser',OUT/'g0/analyze.py')
g0=importlib.util.module_from_spec(spec);spec.loader.exec_module(g0)
DETAILS={x['path']:x for x in json.load(gzip.open(ROOT/'experiments/quickbuild_image_validation/matched_baseline_1247737/baseline-elf-details.json.gz','rt'))}
PATHS=[x for x in DETAILS if x.endswith(('/libcoreclr.so','/libclrjit.so','/libgeocoding.so.7.0','/liblightweight-web-engine.common-impl.so'))]

def bounds(path):
    seg=DETAILS[path]['relro'][0]
    lo=seg['offset']//4096*4096
    hi=(seg['offset']+seg['filesz']+4095)//4096*4096
    return lo,hi

def overlap_vma(path,entry):
    h=entry['header'];lo,hi=bounds(path)
    off=int(h[3],16);end=off+int(h[1],16)-int(h[0],16)
    return h[6]==path and 'r' in h[2] and 'x' not in h[2] and off<hi and lo<end

def entries_from_probe(path):
    text=path.read_text().replace('\r','')
    m=re.search(r'^BEGIN_SMAPS [^\n]*\n(.*?)^END_SMAPS\s*$',text,re.M|re.S)
    if not m:raise ValueError('probe smaps missing: '+path.name)
    return g0.parse_smaps(m[1])

def row(capture_set,snapshot,scenario,path,all_entries):
    entries=[e for e in all_entries if overlap_vma(path,e)]
    ids={(e['header'][4],e['header'][5]) for e in entries}
    if len(ids)>1:raise ValueError('file identity changed in '+path)
    lo,hi=bounds(path)
    result=dict(capture_set=capture_set,snapshot=snapshot,scenario=scenario,path=path,relro_file_offset_start=lo,
                relro_file_offset_end=hi,overlap_vma_count=len(entries),
                file_dev=next(iter(ids))[0] if ids else '',file_inode=next(iter(ids))[1] if ids else '')
    for key in g0.FIELDS:result[g0.KEY[key]]=sum(e['metrics'][key] for e in entries)
    return result

def main():
    rows=[]
    for capture_set in ('g0','g0_stable'):
        valid={}
        with (OUT/capture_set/'process-snapshots.local.csv').open() as f:
            for x in csv.DictReader(f):valid.setdefault(int(x['snapshot']),set()).add(x['pid'])
        for i in range(1,4):
            _,blocks=g0.read_blocks(OUT/capture_set/f'snapshot-{i}.txt.gz')
            for pid in valid[i]:
                body,rc=blocks.get((pid,'smaps'),('',1))
                if rc:continue
                entries=g0.parse_smaps(body)
                for path in PATHS:
                    if any(e['header'][6]==path for e in entries):rows.append(row(capture_set,i,'idle',path,entries))
    for i,path in enumerate(sorted(OUT.glob('geocoding-memory-*.local.txt'))):
        rows.append(row('probe',i,'geocoding_memory',next(x for x in PATHS if x.endswith('/libgeocoding.so.7.0')),entries_from_probe(path)))
    for i,path in enumerate(sorted(OUT.glob('lwe-memory-*.local.txt'))):
        rows.append(row('probe',i,'lwe_memory',next(x for x in PATHS if x.endswith('/liblightweight-web-engine.common-impl.so')),entries_from_probe(path)))
    with (OUT/'relro-overlap-vmas.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    print(json.dumps({'rows':len(rows),'paths':sorted({x['path'] for x in rows})},indent=2))
if __name__=='__main__':main()
