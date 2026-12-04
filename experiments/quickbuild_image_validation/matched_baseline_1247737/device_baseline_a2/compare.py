#!/usr/bin/env python3
"""Descriptive A1/RELR/A2 comparisons; no significance claims."""
from pathlib import Path
import csv, statistics
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[3]/'experiments/quickbuild_image_validation/matched_baseline_1247737'
SETS={'A1':ROOT/'device_baseline/display_connected_recheck','RELR':ROOT/'device_relr_1245047/retest_01','A2':OUT}
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def write(name,rows):
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def med(rows,key):return statistics.median(float(r[key]) for r in rows)
def fmt(x):return round(x,3)
def result(metric,units,inputs):
 a,b,c=(med(inputs[k],metric) for k in ('A1','RELR','A2'))
 return dict(metric=metric,unit=units,a1=fmt(a),relr=fmt(b),a2=fmt(c),
             relr_minus_a1=fmt(b-a),relr_vs_a1_pct=fmt((b-a)/a*100) if a else '',
             relr_minus_a2=fmt(b-c),relr_vs_a2_pct=fmt((b-c)/c*100) if c else '',
             a2_minus_a1=fmt(c-a),a2_vs_a1_pct=fmt((c-a)/a*100) if a else '')
idle=read(OUT/'idle-a1-relr-a2.csv')
groups={k:[r for r in idle if r['set']==k] for k in SETS}
metrics=['pss_kib','private_dirty_kib','shared_clean_kib','code_rss_kib','swap_pss_kib','mem_available_kib']
write('idle-comparison.csv',[result(k,'KiB',groups) for k in metrics])
data=[]
for target in ('geocoding','lwe'):
 for phase in ('performance','memory'):
  g={k:read(p/f'{target}-{phase}.csv') for k,p in SETS.items()}
  keys=(('load_us','loader_cpu_us','minor_faults','major_faults') if phase=='performance'
        else (f'{target}_pss_kib',f'{target}_rss_kib',f'{target}_private_dirty_kib',f'{target}_code_rss_kib','process_pss_kib'))
  for key in keys:
   row=result(key,'us' if key in ('load_us','loader_cpu_us') else ('count' if 'faults' in key else 'KiB'),g)
   data.append(dict(target=target,phase=phase,**row))
write('probe-comparison.csv',data)
