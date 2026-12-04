#!/usr/bin/env python3
"""Offline A1/RELR/A2 summaries from frozen device raw data."""
import csv
import gzip
import importlib.util
import json
import re
import statistics
from collections import Counter
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[3]
BASE=ROOT/'experiments/quickbuild_image_validation/matched_baseline_1247737'
SETS={
 'A1':BASE/'device_baseline/display_connected_recheck',
 'RELR':BASE/'device_relr_1245047/retest_01',
 'A2':OUT,
}
G0={'A1':'g0','RELR':'g0_repeat','A2':'g0'}
spec=importlib.util.spec_from_file_location('g0_parser',OUT/'g0/analyze.py')
g0=importlib.util.module_from_spec(spec);spec.loader.exec_module(g0)

def rows(path):
 with path.open(newline='') as stream:return list(csv.DictReader(stream))
def write(name,data):
 with (OUT/name).open('w',newline='') as stream:
  w=csv.DictWriter(stream,fieldnames=list(data[0]),lineterminator='\n');w.writeheader();w.writerows(data)
def median(x):return statistics.median(x)
def stable_ids(path):
 allrows=rows(path)
 indexed={}
 for r in allrows:indexed.setdefault((r['pid'],r['starttime']),[]).append(r)
 return [v[0] for v in indexed.values() if len(v)==3]
summary=[];mappings=[];meminfo=[];cohorts={}
paths=[
 '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so',
 '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so',
 '/usr/apps/org.tizen.homescreen/lib/libapp.so',
 '/usr/apps/org.tizen.homescreen/lib/libflutter_engine.so',
]
fields=['pss_kib','private_dirty_kib','shared_clean_kib','code_rss_kib','swap_pss_kib','mem_available_kib']
mem_keys=['MemTotal','MemFree','MemAvailable','Buffers','Cached','SwapCached','Active','Inactive','Active(anon)','Inactive(anon)','Active(file)','Inactive(file)','AnonPages','Mapped','Shmem','KReclaimable','Slab','SReclaimable','SUnreclaim','KernelStack','PageTables','CmaTotal','CmaFree','SwapFree']
for label,d in SETS.items():
 g=d/G0[label];agg=json.loads((g/'aggregate.json').read_text())
 ps=stable_ids(g/'process-snapshots.local.csv')
 cohorts[label]=Counter((x['exe'],x['name'],x['uid']) for x in ps)
 for snap in agg['snapshots']:
  r={'set':label,'snapshot':snap['snapshot'],'stable_processes':snap['stable_cohort_processes']}
  r.update(snap['stable_cohort_aggregate'])
  r['mem_available_kib']=snap['mem_available_kib']
  summary.append(r)
 mr=rows(g/'file-mapping-snapshots.local.csv')
 for path in paths:
  for i in range(1,4):
   selected=[x for x in mr if x['path']==path and int(x['snapshot'])==i]
   t={'set':label,'snapshot':i,'path':path,'mapped_processes':sum(int(x['mapped_processes']) for x in selected)}
   for key in ['rss_kib','pss_kib','private_dirty_kib','shared_clean_kib','code_rss_kib','swap_pss_kib']:
    t[key]=sum(int(x[key]) for x in selected)
   mappings.append(t)
 for i in range(1,4):
  _,blocks=g0.read_blocks(g/f'snapshot-{i}.txt.gz')
  text,rc=blocks[('system','meminfo')]
  if rc:raise ValueError('meminfo failed')
  values={k:int(v) for k,v in re.findall(r'^([^:\n]+):\s+(\d+) kB',text,re.M)}
  meminfo.append({'set':label,'snapshot':i,**{k:values.get(k,'') for k in mem_keys}})
write('idle-a1-relr-a2.csv',summary)
write('target-mappings-a1-relr-a2.csv',mappings)
write('meminfo-a1-relr-a2.csv',meminfo)
cohort=[]
for label in ('A1','RELR','A2'):
 for ref in ('A1',):
  if label==ref:continue
  c=cohorts[label];b=cohorts[ref]
  for category,diff in [('only_'+label,c-b),('only_'+ref,b-c)]:
   for (exe,name,uid),n in diff.items():cohort.append({'comparison':label+'_vs_'+ref,'category':category,'exe':exe,'name':name,'uid':uid,'count':n})
if cohort:write('cohort-differences.csv',cohort)
else:(OUT/'cohort-differences.csv').write_text('comparison,category,exe,name,uid,count\n')
print(json.dumps({
 'idle_medians':{label:{k:median([int(r[k]) for r in summary if r['set']==label]) for k in fields} for label in SETS},
 'target_pss':{label:{path:median([int(r['pss_kib']) for r in mappings if r['set']==label and r['path']==path]) for path in paths} for label in SETS},
 'meminfo_medians':{label:{k:median([int(r[k]) for r in meminfo if r['set']==label]) for k in mem_keys if all(r[k]!='' for r in meminfo if r['set']==label)} for label in SETS},
 'cohort_differences':cohort,
},indent=2))
