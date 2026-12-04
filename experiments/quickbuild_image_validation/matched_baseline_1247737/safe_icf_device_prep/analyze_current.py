#!/usr/bin/env python3
"""Parse one bounded current-boot map/smaps observation; no device access."""
from pathlib import Path
import csv,importlib.util,json,re,statistics
OUT=Path(__file__).resolve().parent
BASE=OUT.parent
spec=importlib.util.spec_from_file_location('g0',BASE/'device_baseline_a2/g0/analyze.py')
g0=importlib.util.module_from_spec(spec);spec.loader.exec_module(g0)
spec2=importlib.util.spec_from_file_location('relro',BASE/'device_baseline_a2/relro_overlap.py')
relro=importlib.util.module_from_spec(spec2);spec2.loader.exec_module(relro)
TARGETS=[
 '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so',
 '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so',
 '/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so',
]
def section(s,a,b):
 m=re.search(r'^@@'+a+r'\n(.*?)^@@'+b+r'\n',s,re.M|re.S)
 if not m:raise ValueError('missing '+a+' / '+b)
 return m[1]
raws=sorted(OUT.glob('target-[0-9]*.local.txt'))
records=[]
for p in raws:
 s=p.read_text().replace('\r','')
 boot=section(s,'BOOT','STAT_BEFORE').strip()
 if boot!='9521563c-cf21-4874-b276-2ff91def5439':raise ValueError('boot changed')
 before=g0.starttime(section(s,'STAT_BEFORE','MAPS'))
 after=g0.starttime(s.split('@@STAT_AFTER\n',1)[1])
 if before!=after:raise ValueError('PID reuse')
 maps=g0.maps_headers(section(s,'MAPS','SMAPS'))
 smaps=g0.parse_smaps(section(s,'SMAPS','STAT_AFTER'))
 if maps!=[e['header'] for e in smaps]:raise ValueError('non-atomic maps/smaps')
 pid=int(p.name.split('-')[1].split('.')[0])
 for target in TARGETS:
  selected=[e for e in smaps if e['header'][6]==target]
  if not selected:continue
  overlap=[e for e in selected if relro.overlap_vma(target,e)]
  row={'boot_id':boot,'pid':pid,'starttime':before,'path':target,'vma_count':len(selected),
       'file_ids':';'.join(sorted({e['header'][4]+':'+e['header'][5] for e in selected}))}
  for key in g0.FIELDS:
   row[g0.KEY[key]]=sum(e['metrics'][key] for e in selected)
   row['relro_vma_'+g0.KEY[key]]=sum(e['metrics'][key] for e in overlap)
  row['code_rss_kib']=sum(e['metrics']['Rss'] for e in selected if 'x' in e['header'][2])
  row['relro_vma_count']=len(overlap)
  records.append(row)
with (OUT/'current-target-mappings.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n');w.writeheader();w.writerows(records)
summary=[]
for target in TARGETS:
 rs=[x for x in records if x['path']==target]
 row={'path':target,'mapped_processes':len(rs)}
 for key in ['rss_kib','pss_kib','private_dirty_kib','shared_clean_kib','swap_pss_kib','code_rss_kib','relro_vma_pss_kib','relro_vma_private_dirty_kib']:
  row[key]=sum(x[key] for x in rs)
 summary.append(row)
with (OUT/'current-target-summary.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(summary[0]),lineterminator='\n');w.writeheader();w.writerows(summary)
print(json.dumps(summary,indent=2))
