#!/usr/bin/env python3
"""Parse frozen .25 Baseline raw probes; no device access."""
import csv
import importlib.util
import json
from pathlib import Path
import re
import statistics

OUT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('g0_parser',OUT/'g0/analyze.py')
g0=importlib.util.module_from_spec(spec);spec.loader.exec_module(g0)
GEO='/usr/lib/libgeocoding.so.7.0'
PHONE='/usr/lib/libphonenumber.so.7.0'
LWE='/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so'
LWE_PRELOAD='/usr/lib/lwe/common/liblightweight-web-engine.common.so'

def write(name,rows):
    if not rows:return
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)

def section(raw,key):
    m=re.search(r'^BEGIN_'+key+r' [^\n]*\n(.*?)^END_'+key+r'\s*$',raw,re.M|re.S)
    if not m:raise ValueError('missing '+key)
    return m[1]

def probe(path,phase,target_path,preload_path,label,expected_symbol):
    text=path.read_text().replace('\r','')
    metric=json.loads(re.search(r'^METRIC (\{.*\})$',text,re.M)[1]);done=json.loads(re.search(r'^EXIT (\{.*\})$',text,re.M)[1])
    rc=int(re.search(r'^@@RC=(\d+)$',text,re.M)[1])
    if rc or done['exit_code'] or done['signal'] or done['timed_out'] or not done['reaped'] or not done['pid_absent'] or 'PROBE_DONE' not in text or metric['positive_symbol_found']!=expected_symbol:
        raise ValueError('probe outcome incomplete: '+path.name)
    if metric['file_pages']!=metric['cached_pages_before']:raise ValueError('target file not resident before timed dlopen')
    maps=g0.maps_headers(section(text,'MAPS'))
    target=[x for x in maps if x[6]==target_path]
    preload=[x for x in maps if x[6]==preload_path]
    if not target or not preload or any(x[5]=='0' for x in target+preload):raise ValueError('target/preload mapping missing')
    row=dict(phase=phase,trial=path.stem,pid=metric['pid'],load_us=metric['load_us'],
             loader_user_us=metric['user_us'],loader_system_us=metric['system_us'],
             loader_cpu_us=metric['user_us']+metric['system_us'],minor_faults=metric['minor_faults'],
             major_faults=metric['major_faults'],load_bias=hex(metric['load_bias']),target_path=target_path,
             target_file_pages=metric['file_pages'],cached_pages_before=metric['cached_pages_before'],
             supervisor_wall_ms=done['wall_ms'],exit_code=done['exit_code'],raw_file=path.name)
    if phase=='memory':
        entries=g0.parse_smaps(section(text,'SMAPS'))
        if [e['header'] for e in entries]!=maps:raise ValueError('maps/smaps drift: '+path.name)
        for metric_label,selected in [('process',entries),(label,[e for e in entries if e['header'][6]==target_path])]:
            if not selected:raise ValueError('target smaps missing')
            for key in g0.FIELDS:row[metric_label+'_'+g0.KEY[key]]=sum(e['metrics'][key] for e in selected)
            row[metric_label+'_code_rss_kib']=sum(e['metrics']['Rss'] for e in selected if 'x' in e['header'][2])
    return row

def timed(path,kind):
    text=path.read_text().replace('\r','')
    rc=int(re.search(r'^@@RC=(\d+)$',text,re.M)[1])
    if rc:raise ValueError('nonzero exit: '+path.name)
    keys={'Real time (s)':'real_s','User time (s)':'user_s','System time (s)':'system_s',
          'Max RSS (KiB)':'max_rss_kib','Major faults':'major_faults','Minor faults':'minor_faults'}
    row=dict(kind=kind,trial=path.stem,raw_file=path.name,exit_code=rc)
    for label,out in keys.items():
        match=re.search(r'^'+re.escape(label)+r':\s*([\d.]+)$',text,re.M)
        if not match:raise ValueError('missing '+label+': '+path.name)
        row[out]=float(match[1]) if out.endswith('_s') else int(match[1])
    if kind=='lwe':
        match=re.findall(r'^PASS round=(\d+) bias=([0-9a-f]+) object=(\S+)',text,re.M)
        if len(match)!=3 or any(x[2]!='/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so' for x in match) or 'PASS missing_library=expected_error' not in text:
            raise ValueError('LWE loader smoke incomplete')
        row['load_bias']=match[0][1];row['dlopen_rounds']=len(match)
    elif 'BASELINE_NJ_OK' not in text and kind=='nsjail-basic':
        raise ValueError('nsjail basic oracle missing')
    return row

def main():
    perf=[probe(p,'performance',GEO,PHONE,'geocoding',True) for p in sorted(OUT.glob('geocoding-perf-*.local.txt'))]
    mem=[probe(p,'memory',GEO,PHONE,'geocoding',True) for p in sorted(OUT.glob('geocoding-memory-*.local.txt'))]
    lwe_perf=[probe(p,'performance',LWE,LWE_PRELOAD,'lwe',False) for p in sorted(OUT.glob('lwe-perf-*.local.txt'))]
    lwe_mem=[probe(p,'memory',LWE,LWE_PRELOAD,'lwe',False) for p in sorted(OUT.glob('lwe-memory-*.local.txt'))]
    lwe=[timed(p,'lwe') for p in sorted(OUT.glob('lwe-loader-[0-9][0-9].local.txt'))]
    nsjail=[timed(p,'nsjail-help') for p in sorted(OUT.glob('nsjail-help-[0-9][0-9].local.txt'))]
    if any(len(x)!=3 for x in (perf,mem,lwe_perf,lwe_mem,lwe,nsjail)):raise ValueError('incomplete three-trial baseline')
    write('geocoding-performance.csv',perf);write('geocoding-memory.csv',mem)
    write('lwe-performance.csv',lwe_perf);write('lwe-memory.csv',lwe_mem)
    write('lwe-loader.csv',lwe);write('nsjail-help.csv',nsjail)
    basic=(OUT/'nsjail-basic.local.txt').read_text().replace('\r','')
    if 'BASELINE_NJ_OK' not in basic or '@@RC=0' not in basic or 'PIDs left: 0' not in basic:raise ValueError('nsjail positive case incomplete')
    summary=dict(geocoding_perf_n=len(perf),geocoding_memory_n=len(mem),lwe_perf_n=len(lwe_perf),lwe_memory_n=len(lwe_mem),lwe_n=len(lwe),nsjail_help_n=len(nsjail),
                 geocoding_load_us=[x['load_us'] for x in perf],
                 geocoding_load_us_median=statistics.median(x['load_us'] for x in perf),
                 geocoding_target_pss_kib=[x['geocoding_pss_kib'] for x in mem],
                 geocoding_target_private_dirty_kib=[x['geocoding_private_dirty_kib'] for x in mem],
                 lwe_load_us=[x['load_us'] for x in lwe_perf],
                 lwe_target_pss_kib=[x['lwe_pss_kib'] for x in lwe_mem],
                 lwe_target_private_dirty_kib=[x['lwe_private_dirty_kib'] for x in lwe_mem],
                 lwe_loader_process_real_s=[x['real_s'] for x in lwe],
                 lwe_aslr_biases=[x['load_bias'] for x in lwe],nsjail_basic_namespace_exit='PASS')
    (OUT/'trial-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
