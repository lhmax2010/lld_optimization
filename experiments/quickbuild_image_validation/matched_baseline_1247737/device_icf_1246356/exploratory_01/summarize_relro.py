#!/usr/bin/env python3
"""Offline A2/ICF RELRO-overlapping VMA proxy comparison."""
from pathlib import Path
import csv,collections,statistics
OUT=Path(__file__).resolve().parent
BASE=OUT.parents[1]/'device_baseline_a2'
PATHS={
 '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so':'idle',
 '/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so':'idle',
 '/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so':'lwe_memory'
}
def read(path):
 with path.open() as f:return list(csv.DictReader(f))
sets={'baseline':read(BASE/'relro-overlap-vmas.csv'),'icf':read(OUT/'relro-overlap-vmas.csv')}
out=[]
for path,scenario in PATHS.items():
 med={}
 for label,allrows in sets.items():
  by=collections.defaultdict(list)
  for r in allrows:
   if r['path']==path and r['scenario']==scenario:by[int(r['snapshot'])].append(r)
  if len(by)!=3:raise ValueError('incomplete RELRO samples')
  med[label]={key:statistics.median(sum(int(r[key]) for r in v) for v in by.values())
              for key in ('rss_kib','pss_kib','private_dirty_kib')}
 for key in ('rss_kib','pss_kib','private_dirty_kib'):
  a=med['baseline'][key];b=med['icf'][key]
  out.append(dict(path=path,scenario=scenario,metric=key,unit='KiB',baseline=a,icf=b,
                  delta=b-a,change_pct=round((b-a)/a*100,3) if a else '',
                  proxy_only=True))
with (OUT/'relro-ab.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(out[0]),lineterminator='\n');w.writeheader();w.writerows(out)
print(len(out))
